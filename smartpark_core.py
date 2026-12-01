"""SMART-PARK V2 — inference core.

Preprocessing is identical to the Colab notebook (Bab 5.1 & 6.1):
EXIF correction → RGB → longest side ≤ 1280 px → multiscale views
(1×1, 2×2, 3×4 orientation-aware, 10% overlap) → letterbox 224 px →
DINOv2 ViT-S/14 (CLS ⊕ mean patch tokens).

Classifier heads (StandardScaler + LogisticRegression) are exported from
the notebook as plain numbers (model/smartpark_v2.json), so the app does
not depend on scikit-learn or pickle versions.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps


class SmartParkModel:
    def __init__(self, model_json: str | Path):
        with open(model_json, encoding="utf-8") as f:
            self.cfg = json.load(f)
        img = self.cfg["image"]
        self.max_side = int(img["max_side"])
        self.grids = [tuple(g) for g in img["tile_grids"]]
        self.tile = int(img["tile_size"])
        self.overlap = float(img["tile_overlap"])
        self.pad = tuple(img["padding_color"])
        self.low = float(self.cfg["thresholds"]["low"])
        self.high = float(self.cfg["thresholds"]["high"])
        self.primary = self._head(self.cfg["primary"])
        self.tile_head = self._head(self.cfg["tile_head"])
        self._backbone = None

    # ------------------------------------------------------------------ heads
    @staticmethod
    def _head(h):
        return {k: (np.asarray(v, dtype=np.float64) if isinstance(v, list) else v)
                for k, v in h.items()}

    @staticmethod
    def _proba(head, X):
        X = np.atleast_2d(np.asarray(X, dtype=np.float64))
        z = ((X - head["scaler_mean"]) / head["scaler_scale"]) @ head["coef"] + float(head["intercept"])
        return 1.0 / (1.0 + np.exp(-z))

    # ------------------------------------------------------------ backbone
    def backbone(self):
        if self._backbone is None:
            import torch
            from transformers import AutoModel
            torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
            self._backbone = AutoModel.from_pretrained(self.cfg["backbone"]["hub"]).eval()
        return self._backbone

    def embed(self, images):
        import torch
        mean = torch.tensor(self.cfg["backbone"]["mean"]).view(1, 3, 1, 1)
        std = torch.tensor(self.cfg["backbone"]["std"]).view(1, 3, 1, 1)
        x = torch.from_numpy(np.stack([np.asarray(im, dtype=np.float32) / 255.0 for im in images]))
        x = (x.permute(0, 3, 1, 2) - mean) / std
        with torch.inference_mode():
            h = self.backbone()(pixel_values=x).last_hidden_state
            out = torch.cat([h[:, 0], h[:, 1:].mean(dim=1)], dim=1)
        return out.float().numpy()

    # ------------------------------------------------------- preprocessing
    def load_image(self, source):
        with Image.open(source) as im:
            img = ImageOps.exif_transpose(im).convert("RGB")
        if max(img.size) > self.max_side:
            img.thumbnail((self.max_side, self.max_side), Image.Resampling.LANCZOS)
        return img

    def letterbox(self, img):
        w, h = img.size
        s = self.tile / max(w, h)
        r = img.resize((max(1, round(w * s)), max(1, round(h * s))), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (self.tile, self.tile), self.pad)
        canvas.paste(r, ((self.tile - r.width) // 2, (self.tile - r.height) // 2))
        return canvas

    def tile_boxes(self, w, h, rows, cols):
        if h > w:
            rows, cols = cols, rows
        tw, th = w / cols, h / rows
        pw, ph = (tw * self.overlap / 2, th * self.overlap / 2) if rows * cols > 1 else (0, 0)
        return [(round(max(0, c * tw - pw)), round(max(0, r * th - ph)),
                 round(min(w, (c + 1) * tw + pw)), round(min(h, (r + 1) * th + ph)))
                for r in range(rows) for c in range(cols)]

    def make_views(self, img):
        views = []
        for level, (rows, cols) in enumerate(self.grids):
            for box in self.tile_boxes(*img.size, rows, cols):
                views.append((level, box, self.letterbox(img.crop(box))))
        return views

    # ----------------------------------------------------------- inference
    def status(self, score):
        if score >= self.high:
            return "Kotor"
        if score <= self.low:
            return "Bersih"
        return "Perlu Dicek"

    def analyze(self, source):
        img = self.load_image(source)
        views = self.make_views(img)
        levels = np.array([v[0] for v in views])
        F = self.embed([v[2] for v in views])

        spec = self.cfg["primary"]
        parts = []
        for lv in spec["levels"]:
            block = F[levels == lv]
            parts.append(block.mean(0))
            if spec.get("pooling") == "meanmax" and len(block) > 1:
                parts.append(block.max(0))
        score = float(self._proba(self.primary, np.concatenate(parts))[0])

        tl = int(self.cfg["tile_head"]["level"])
        local = levels == tl
        tile_p = self._proba(self.tile_head, F[local])
        boxes = [v[1] for v, keep in zip(views, local) if keep]
        return {"image": img, "score": score, "status": self.status(score),
                "tile_p": tile_p, "boxes": boxes}


def render_attention(img, tile_p, boxes, status=None, top_k=3, min_p=0.5, max_alpha=0.5):
    """Highlight at most `top_k` tiles with a high Kotor probability (visual aid only).

    Photos judged Bersih are returned without overlay, so the map never contradicts the status.
    """
    img = img.convert("RGB")
    if status == "Bersih":
        return img.copy()
    p = np.asarray(tile_p, dtype=float)
    picked = [i for i in np.argsort(p)[::-1][:top_k] if p[i] >= min_p]
    if not picked:
        return img.copy()
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    width = max(3, img.width // 260)
    for rank, i in enumerate(picked):
        alpha = int(255 * max_alpha * (1 - 0.25 * rank))
        draw.rectangle(boxes[i], fill=(210, 85, 63, alpha), outline=(210, 85, 63, 255), width=width)
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
