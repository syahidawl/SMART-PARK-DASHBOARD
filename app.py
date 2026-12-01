"""SMART-PARK V2 — Dashboard Monitoring Kebersihan RTH Wilayah Perkotaan Soreang."""
from __future__ import annotations

import base64
import hashlib
import html
import io
import json
import zipfile
from datetime import date, datetime
from pathlib import Path

import folium
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from PIL import Image
from streamlit_folium import st_folium

from smartpark_core import SmartParkModel, render_attention

st.set_page_config(page_title="SMART-PARK | RTH Soreang",
                   page_icon=str(Path(__file__).resolve().parent / "assets" / "logo.png"),
                   layout="wide", initial_sidebar_state="expanded")

ROOT = Path(__file__).resolve().parent
MODEL_JSON = ROOT / "model" / "smartpark_v2.json"
LOG_CSV = ROOT / "data" / "predictions_log.csv"
MAPS_DIR = ROOT / "data" / "maps"
ZONES = ROOT / "data" / "zones.geojson"

STATUS_ORDER = ["Kotor", "Perlu Dicek", "Bersih"]
SCOL = {"Kotor": "#D2553F", "Perlu Dicek": "#E3A33B", "Bersih": "#3E9E7A", "Belum ada data": "#CBBFA9"}
INK, PINE, MUSTARD, PLUM, LINE = "#1F3B33", "#2F6F62", "#D9A441", "#7A5C8E", "#E6DAC4"
ICON = {"Kotor": "🔴", "Perlu Dicek": "🟡", "Bersih": "🟢"}
COLUMNS = ["SHA256", "File", "RTH_ID", "Tanggal", "Skor_Kotor", "Status", "Tile_Maks", "Map_File",
           "Sumber", "Petugas", "Label_Pengawas", "Konfirmasi_Pengawas", "Waktu_Analisis"]


def md(s: str):
    st.markdown(" ".join(line.strip() for line in s.splitlines()), unsafe_allow_html=True)


def b64_file(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def jpeg_b64(img: Image.Image, size=560, quality=80) -> str:
    im = img.convert("RGB").copy()
    im.thumbnail((size, size))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode()


@st.cache_data(show_spinner=False)
def thumb_from_disk(path: str, size=560) -> str | None:
    p = Path(path)
    if not p.exists():
        return None
    with Image.open(p) as im:
        return jpeg_b64(im, size)


# =============================================================== styling
LOGO_GIF = b64_file(ROOT / "assets" / "logo.gif")
md("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,800&family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap');
:root{--paper:#F5F0E6;--card:#FFFDF8;--line:#E6DAC4;--ink:#1F3B33;--muted:#6B7C74;--pine:#2F6F62;--mustard:#D9A441;--plum:#7A5C8E;--terra:#D2553F;--jade:#3E9E7A;--saffron:#E3A33B}
html, body, [class*="css"], .stMarkdown, p, label, li {font-family:'Plus Jakarta Sans',sans-serif}
h1,h2,h3,h4{font-family:'Fraunces',serif !important;color:var(--ink) !important;letter-spacing:-.01em}
[data-testid="stAppViewContainer"]{background:
 radial-gradient(900px 520px at 105% -12%,rgba(217,164,65,.20),transparent 60%),
 radial-gradient(800px 520px at -12% 8%,rgba(47,111,98,.16),transparent 60%),
 radial-gradient(760px 620px at 60% 125%,rgba(122,92,142,.14),transparent 60%),#F5F0E6 fixed}
[data-testid="stHeader"]{background:transparent}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#FCF8F0,#F1E7D6);border-right:1px solid var(--line)}
.block-container{padding-top:1rem;max-width:1480px}
@keyframes floaty{0%,100%{transform:translateY(0)}50%{transform:translateY(-8px)}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes pulse{0%{transform:scale(.94);opacity:.8}100%{transform:scale(1.32);opacity:0}}
@keyframes blob{0%,100%{transform:translate(0,0) scale(1)}33%{transform:translate(40px,25px) scale(1.12)}66%{transform:translate(-30px,15px) scale(.92)}}
@keyframes fall{0%{transform:translate(0,-40px) rotate(0);opacity:0}10%{opacity:.85}
 30%{transform:translate(28px,70px) rotate(110deg)}55%{transform:translate(-18px,150px) rotate(200deg)}
 80%{transform:translate(22px,235px) rotate(300deg);opacity:.7}100%{transform:translate(-8px,330px) rotate(380deg);opacity:0}}
@keyframes fadeUp{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:none}}
@keyframes rise{from{opacity:0;transform:translateY(60%)}to{opacity:1;transform:none}}
@keyframes grow{from{width:0}}
@keyframes shimmer{0%{background-position:0% 50%}100%{background-position:300% 50%}}
@keyframes scan{0%{top:-18%}100%{top:118%}}
.hero{position:relative;overflow:hidden;border-radius:32px;padding:30px 38px;margin-bottom:20px;
 background:linear-gradient(120deg,#FFFDF8 0%,#FBF3E3 55%,#F4ECF6 100%);border:1px solid var(--line);
 box-shadow:0 34px 70px -36px rgba(31,59,51,.45)}
.blob{position:absolute;border-radius:50%;filter:blur(42px);opacity:.6;animation:blob 15s ease-in-out infinite;pointer-events:none}
.b1{width:330px;height:330px;background:#BFE3D3;top:-140px;right:6%}
.b2{width:270px;height:270px;background:#F6D58E;bottom:-140px;right:34%;animation-delay:-5s}
.b3{width:230px;height:230px;background:#DCCBEC;top:-80px;left:34%;animation-delay:-10s}
.leaf{position:absolute;top:-40px;animation:fall linear infinite;pointer-events:none;filter:saturate(.85);z-index:0;opacity:.8}
.hero-grid{position:relative;z-index:1;display:flex;gap:34px;align-items:center;flex-wrap:wrap}
.logo-wrap{position:relative;width:200px;height:200px;flex:0 0 200px;animation:floaty 5s ease-in-out infinite}
.logo-wrap .disc{position:absolute;inset:4px;border-radius:50%;background:radial-gradient(circle,#fff 0%,#FFFDF8 62%,#F1E9DA 100%);
 box-shadow:inset 0 0 0 1px var(--line),0 22px 40px -20px rgba(31,59,51,.55)}
.logo-wrap .orbit{position:absolute;inset:-8px;border-radius:50%;border:2px dashed rgba(47,111,98,.45);animation:spin 18s linear infinite}
.logo-wrap .orbit:after{content:"";position:absolute;top:-7px;left:calc(50% - 7px);width:14px;height:14px;border-radius:50%;
 background:var(--mustard);box-shadow:0 0 14px var(--mustard)}
.logo-wrap .orbit.o2{inset:-20px;border:1.5px dotted rgba(122,92,142,.45);animation-duration:28s;animation-direction:reverse}
.logo-wrap .orbit.o2:after{background:var(--plum);box-shadow:0 0 12px var(--plum);width:10px;height:10px;top:-5px}
.logo-wrap .ring{position:absolute;inset:10px;border-radius:50%;border:2px solid rgba(62,158,122,.55);animation:pulse 3.2s ease-out infinite}
.logo-wrap img{position:absolute;inset:12px;width:176px;height:176px;object-fit:contain}
.eyebrow{color:var(--plum);font-size:.72rem;font-weight:800;letter-spacing:.22em;text-transform:uppercase}
.hero h1{font-family:'Fraunces',serif !important;font-size:3.1rem;margin:6px 0 8px;font-weight:800}
.hero h1 span{background:linear-gradient(90deg,var(--pine),var(--mustard),var(--plum),var(--pine));background-size:300% 100%;
 -webkit-background-clip:text;background-clip:text;color:transparent;animation:shimmer 7s linear infinite}
.hero p{color:#4E5F58;margin:0;max-width:780px;line-height:1.6;font-size:1rem}
.chips{display:flex;gap:9px;flex-wrap:wrap;margin-top:16px}
.chip{background:rgba(255,255,255,.85);border:1px solid var(--line);color:var(--ink);padding:6px 13px;border-radius:999px;
 font-size:.8rem;font-weight:600;box-shadow:0 6px 16px -12px rgba(31,59,51,.6);animation:fadeUp .6s both}
.sec{margin:6px 0 10px}.sec .eyebrow{font-size:.68rem}.sec h3{margin:2px 0 2px;font-size:1.45rem}
.sec p{color:var(--muted);margin:0;font-size:.88rem}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:4px 0 20px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:22px;padding:16px 18px 14px;overflow:hidden;
 box-shadow:0 16px 34px -26px rgba(31,59,51,.55);animation:fadeUp .7s both;transition:transform .25s,box-shadow .25s}
.kpi:hover{transform:translateY(-5px);box-shadow:0 24px 40px -24px rgba(31,59,51,.55)}
.kpi .top{display:flex;justify-content:space-between;align-items:center}
.kpi .ic{width:34px;height:34px;border-radius:11px;display:grid;place-items:center;background:var(--soft);font-size:1rem}
.kpi .v{font-family:'Fraunces',serif;font-size:2.05rem;font-weight:800;color:var(--ink);margin-top:6px;display:inline-block;animation:rise .9s both}
.kpi .v small{font-family:'Plus Jakarta Sans',sans-serif;font-size:.8rem;color:var(--muted);font-weight:700;margin-left:6px}
.kpi .l{font-size:.78rem;color:var(--muted);font-weight:600}
.kpi .track{height:6px;border-radius:6px;background:#F0E8DA;margin-top:10px;overflow:hidden}
.kpi .bar{height:100%;border-radius:6px;background:var(--c);animation:grow 1.4s cubic-bezier(.2,.8,.2,1) both}
.panel{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:15px 18px;margin:6px 0 12px;
 box-shadow:0 14px 30px -26px rgba(31,59,51,.5);animation:fadeUp .5s both;transition:transform .2s}
.panel:hover{transform:translateX(4px)}
.panel h4{margin:2px 0 6px;font-size:1.1rem}.panel p{margin:4px 0;color:#53645D;font-size:.9rem}
.badge{display:inline-block;padding:4px 12px;border-radius:999px;font-weight:800;font-size:.74rem;letter-spacing:.07em}
.small{font-size:.82rem;color:var(--muted)}
.imgcard{position:relative;border-radius:18px;overflow:hidden;border:1px solid var(--line);background:var(--card);
 box-shadow:0 18px 36px -28px rgba(31,59,51,.6)}
.imgcard img{width:100%;display:block}.imgcard .cap{padding:9px 12px;font-size:.8rem;color:#44554E}
.imgcard.scan:after{content:"";position:absolute;left:0;right:0;height:16%;pointer-events:none;
 background:linear-gradient(180deg,rgba(217,164,65,0),rgba(217,164,65,.35),rgba(217,164,65,0));animation:scan 3.2s ease-in-out infinite}
.gal{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px;align-items:start}
.gal .imgcard img{aspect-ratio:4/3;object-fit:cover}
.gal .imgcard{animation:fadeUp .55s both;transition:transform .25s}
.gal .imgcard:hover{transform:translateY(-6px) rotate(-.4deg)}
.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.step{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:14px;font-size:.85rem;color:#44554E;
 animation:fadeUp .6s both;position:relative}
.step b{font-family:'Fraunces',serif;color:var(--pine);display:block;margin-bottom:4px;font-size:1rem}
.stTabs [data-baseweb="tab-list"]{gap:8px;background:rgba(255,253,248,.7);padding:6px;border-radius:16px;border:1px solid var(--line)}
.stTabs [data-baseweb="tab"]{border-radius:12px;padding:9px 16px;font-weight:700;color:var(--muted)}
.stTabs [aria-selected="true"]{background:var(--ink) !important;color:#FFFDF8 !important}
.stTabs [data-baseweb="tab-highlight"],.stTabs [data-baseweb="tab-border"]{display:none}
[data-testid="stFileUploaderDropzone"]{background:var(--card);border:2px dashed #CDBB98;border-radius:18px}
.stButton>button[kind="primary"]{background:linear-gradient(90deg,var(--pine),#3C8A72);border:0;border-radius:12px;font-weight:800;
 box-shadow:0 12px 24px -14px rgba(47,111,98,.9)}
.footer{margin-top:30px;padding:18px;text-align:center;color:var(--muted);font-size:.8rem;border-top:1px solid var(--line)}
</style>
""")


def badge(status):
    fg = INK if status in ("Perlu Dicek", "Belum ada data") else "#FFFDF8"
    return (f"<span class='badge' style='background:{SCOL.get(status, '#CBBFA9')};color:{fg}'>"
            f"{html.escape(status.upper())}</span>")


def section(eyebrow, title, sub=""):
    md(f"<div class='sec'><div class='eyebrow'>{eyebrow}</div><h3>{title}</h3>"
       + (f"<p>{sub}</p>" if sub else "") + "</div>")


def style_fig(fig, height=380):
    fig.update_layout(template="plotly_white", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Plus Jakarta Sans, sans-serif", color=INK), height=height,
                      title_font=dict(family="Fraunces, serif", size=17, color=INK),
                      hoverlabel=dict(bgcolor="#FFFDF8", font_color=INK, bordercolor=LINE),
                      margin=dict(l=10, r=10, t=50, b=10),
                      legend=dict(orientation="h", y=-0.15, x=0))
    fig.update_xaxes(gridcolor="#EDE3D2", zerolinecolor="#E6DAC4")
    fig.update_yaxes(gridcolor="#EDE3D2", zerolinecolor="#E6DAC4")
    return fig


def show_chart(fig):
    cfg = {"displayModeBar": False}
    try:
        st.plotly_chart(fig, width="stretch", config=cfg)
    except Exception:
        st.plotly_chart(fig, use_container_width=True, config=cfg)


def show_table(df, **kw):
    try:
        st.dataframe(df, width="stretch", hide_index=True, **kw)
    except Exception:
        st.dataframe(df, use_container_width=True, hide_index=True, **kw)


# ================================================================== data
@st.cache_resource(show_spinner=False)
def get_model():
    return SmartParkModel(MODEL_JSON) if MODEL_JSON.exists() else None


@st.cache_data(show_spinner=False)
def load_zones():
    with open(ZONES, encoding="utf-8") as f:
        gj = json.load(f)
    z = pd.DataFrame([f["properties"] for f in gj["features"]])
    return gj, z


@st.cache_data(show_spinner=False)
def load_base_log():
    if not LOG_CSV.exists():
        return pd.DataFrame(columns=COLUMNS)
    df = pd.read_csv(LOG_CSV)
    for c in COLUMNS:
        if c not in df:
            df[c] = ""
    return df[COLUMNS]


model = get_model()
zones_gj, zones = load_zones()
ZNAME = dict(zip(zones["ID_Zona"], zones["Nama_RTH"]))
CAP = zones.set_index("ID_Zona")

if "rows" not in st.session_state:
    st.session_state.rows, st.session_state.imgs = [], {}


def zone_label(z):
    return f"{z} · {ZNAME[z]}" if z in ZNAME else z


def all_data():
    df = pd.concat([load_base_log(), pd.DataFrame(st.session_state.rows, columns=COLUMNS)],
                   ignore_index=True)
    df["Tanggal"] = pd.to_datetime(df["Tanggal"], errors="coerce")
    df["Skor_Kotor"] = pd.to_numeric(df["Skor_Kotor"], errors="coerce")
    for c in ["Sumber", "Label_Pengawas", "Konfirmasi_Pengawas", "Petugas", "RTH_ID", "Map_File"]:
        df[c] = df[c].astype(object).where(df[c].notna(), "").astype(str).replace({"nan": ""})
    df["Sumber"] = df["Sumber"].replace("", "Operasional")
    df["RTH_ID"] = df["RTH_ID"].replace("", "Belum ditentukan")
    df["Lokasi"] = df["RTH_ID"].map(zone_label)
    return df


def map_b64(row, size=560):
    sha = row["SHA256"]
    if sha in st.session_state.imgs:
        return st.session_state.imgs[sha]["map_b64"]
    return thumb_from_disk(str(MAPS_DIR / str(row["Map_File"])), size) if row["Map_File"] else None


# ================================================================== hero
metrics = model.cfg.get("metrics", {}) if model else {}
auc_chip = (f"<span class='chip' style='animation-delay:.5s'>📈 AUC uji eksternal {metrics['ext_auc']:.2f}</span>"
            if "ext_auc" in metrics else "")
_rng = np.random.default_rng(7)
LEAVES = "".join(
    f"<span class='leaf' style='left:{_rng.uniform(2, 98):.1f}%;font-size:{_rng.uniform(14, 26):.0f}px;"
    f"animation-duration:{_rng.uniform(9, 17):.1f}s;animation-delay:-{_rng.uniform(0, 17):.1f}s'>{lf}</span>"
    for lf in ["🍃", "🍂", "🌿", "🍃", "🍂", "🍃", "🌿", "🍂", "🍃", "🍂", "🌿", "🍃"])
md(f"""
<div class="hero"><div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div>{LEAVES}
<div class="hero-grid">
<div class="logo-wrap"><div class="orbit o2"></div><div class="orbit"></div><div class="disc"></div><div class="ring"></div>
<img src="data:image/gif;base64,{LOGO_GIF}" alt="SMART-PARK"></div>
<div style="flex:1;min-width:300px">
<div class="eyebrow">Image Analysis · Decision Support · Soreang</div>
<h1>SMART-PARK <span>V2</span></h1>
<p>Monitoring kebersihan ruang terbuka hijau Wilayah Perkotaan Soreang langsung dari foto dokumentasi petugas.
Unggah foto taman <i>wide-angle</i> — sistem menilai kondisi kebersihan dan menandai area yang memerlukan perhatian.</p>
<div class="chips"><span class="chip">🧠 DINOv2 multiskala</span><span class="chip" style="animation-delay:.1s">🧩 17 tampilan per foto</span>
<span class="chip" style="animation-delay:.2s">📍 30 zona RTH</span><span class="chip" style="animation-delay:.3s">✅ Konfirmasi pengawas</span>
{auc_chip}</div>
</div></div></div>
""")

# =============================================================== sidebar
data_all = all_data()
with st.sidebar:
    st.image(str(ROOT / "assets" / "logo.png"), width=150)
    st.caption("PANEL MONITORING")
    sources = sorted(data_all["Sumber"].unique())
    sel_src = st.multiselect("Sumber data", sources, default=sources,
                             help="Data demo = foto penelitian (Bab 12). Demo-internal adalah prediksi in-sample.")
    sel_status = st.multiselect("Status", STATUS_ORDER, default=STATUS_ORDER)
    loc_opts = sorted(data_all["Lokasi"].unique())
    sel_loc = st.multiselect("Lokasi", loc_opts, placeholder="Semua lokasi")
    dates = data_all["Tanggal"].dropna()
    if len(dates):
        d0, d1 = dates.min().date(), max(dates.max().date(), date.today())
        rng = st.date_input("Rentang tanggal", (d0, d1), min_value=d0, max_value=d1)
    else:
        rng = None
    st.divider()
    st.info("Status dari model bersifat **pendukung keputusan**. Foto *Perlu Dicek* "
            "memerlukan verifikasi pengawas.")

data = data_all[data_all["Sumber"].isin(sel_src) & data_all["Status"].isin(sel_status)]
if sel_loc:
    data = data[data["Lokasi"].isin(sel_loc)]
if rng and isinstance(rng, (tuple, list)) and len(rng) == 2:
    keep = data["Tanggal"].isna() | data["Tanggal"].between(pd.Timestamp(rng[0]), pd.Timestamp(rng[1]) + pd.Timedelta(days=1))
    data = data[keep]

# ================================================================== KPIs
n = len(data)
cnt = data["Status"].value_counts().reindex(STATUS_ORDER, fill_value=0)
conf = data[data["Konfirmasi_Pengawas"].isin(["Sesuai", "Koreksi"])]
agree = f"{(conf['Konfirmasi_Pengawas'] == 'Sesuai').mean():.0%}" if len(conf) else "–"
pct = (lambda k: f"{cnt[k] / n:.0%}" if n else "–")
n_loc = data.loc[data["RTH_ID"] != "Belum ditentukan", "RTH_ID"].nunique()
share = (lambda k: cnt[k] / n if n else 0)
agree_v = (conf["Konfirmasi_Pengawas"] == "Sesuai").mean() if len(conf) else 0
kpis = [("📸", "Foto dianalisis", f"{n}", "", PINE, "#E3EFEA", 1.0 if n else 0),
        ("📍", "Lokasi terpantau", f"{n_loc}", "dari 30 zona", PINE, "#E3EFEA", n_loc / 30),
        ("🍂", "Kotor", f"{cnt['Kotor']}", pct("Kotor"), SCOL["Kotor"], "#F8E3DE", share("Kotor")),
        ("🔎", "Perlu dicek", f"{cnt['Perlu Dicek']}", pct("Perlu Dicek"), SCOL["Perlu Dicek"], "#FAEED6", share("Perlu Dicek")),
        ("🌿", "Bersih", f"{cnt['Bersih']}", pct("Bersih"), SCOL["Bersih"], "#E0F1E9", share("Bersih")),
        ("🤝", "Kesesuaian dgn pengawas", agree, f"n={len(conf)}" if len(conf) else "", PLUM, "#EEE6F3", agree_v)]
md("<div class='kpis'>" + "".join(
    f"<div class='kpi' style='--c:{c};--soft:{soft};animation-delay:{i * 0.08:.2f}s'>"
    f"<div class='top'><div class='l'>{l}</div><div class='ic'>{ic}</div></div>"
    f"<div class='v' style='animation-delay:{0.15 + i * 0.08:.2f}s'>{v}<small>{sub}</small></div>"
    f"<div class='track'><div class='bar' style='width:{max(0, min(1, w)) * 100:.0f}%;animation-delay:{0.3 + i * 0.08:.2f}s'></div></div></div>"
    for i, (ic, l, v, sub, c, soft, w) in enumerate(kpis)) + "</div>")
if any(s.startswith("Demo") for s in sel_src):
    st.caption("ℹ️ Tampilan mencakup data demo. Prediksi *Demo-internal* adalah data pengembangan (in-sample), "
               "hanya untuk ilustrasi dan bukan ukuran performa model.")

tab_up, tab_map, tab_mon, tab_gal, tab_data, tab_met = st.tabs(
    ["📸 Analisis Foto", "🗺️ Peta Kebersihan", "📊 Monitoring", "🖼️ Galeri", "📋 Data", "📖 Metodologi"])

# ======================================================== tab: upload
with tab_up:
    section("Analisis foto", "Unggah dokumentasi taman", "Satu atau beberapa foto sekaligus — format JPG/PNG seperti yang dikirim petugas.")
    if model is None:
        st.error("File model `model/smartpark_v2.json` belum ada. Jalankan sel ekspor (Bab 13.3) di notebook "
                 "dan salin isinya ke repositori.")
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        files = st.file_uploader("Unggah foto dokumentasi taman", type=["jpg", "jpeg", "png"],
                                 accept_multiple_files=True,
                                 help="Foto wide-angle seperti yang biasa dikirim petugas ke grup WhatsApp.")
    with right:
        z_opts = ["Belum ditentukan"] + list(zones["ID_Zona"])
        zsel = st.selectbox("Lokasi RTH", z_opts, format_func=zone_label)
        c1, c2 = st.columns(2)
        dsel = c1.date_input("Tanggal foto", date.today())
        psel = c2.text_input("Petugas (opsional)", "")
        go_btn = st.button("🔍 Analisis foto", type="primary", disabled=(not files or model is None))

    if go_btn and files:
        new = 0
        prog = st.progress(0.0, text="Menyiapkan model…")
        for i, f in enumerate(files, start=1):
            raw = f.getvalue()
            sha = hashlib.sha256(raw).hexdigest()
            if sha in st.session_state.imgs:
                continue
            prog.progress((i - 1) / len(files), text=f"Menganalisis {f.name} ({i}/{len(files)}) — "
                          "pemuatan pertama model memerlukan ±30–60 detik")
            res = model.analyze(io.BytesIO(raw))
            att = render_attention(res["image"], res["tile_p"], res["boxes"], status=res["status"])
            st.session_state.imgs[sha] = {"orig_b64": jpeg_b64(res["image"], 900),
                                          "map_b64": jpeg_b64(att, 900), "raw": raw, "name": f.name}
            st.session_state.rows.append({
                "SHA256": sha, "File": f.name, "RTH_ID": zsel, "Tanggal": dsel.isoformat(),
                "Skor_Kotor": round(res["score"], 4), "Status": res["status"],
                "Tile_Maks": round(float(np.max(res["tile_p"])), 4), "Map_File": "",
                "Sumber": "Unggahan sesi", "Petugas": psel, "Label_Pengawas": "",
                "Konfirmasi_Pengawas": "", "Waktu_Analisis": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
            new += 1
        prog.progress(1.0, text="Selesai")
        st.toast(f"{new} foto baru dianalisis" if new else "Foto sudah pernah dianalisis", icon="✅")
        st.rerun()

    rows = st.session_state.rows
    if not rows:
        md("""<div class="panel"><h4>Cara memakai</h4>
        <p>1. Unggah satu atau beberapa foto taman · 2. Pilih lokasi RTH dan tanggal · 3. Tekan <b>Analisis foto</b>.</p>
        <p class="small">Model menilai 17 tampilan per foto (global, 2×2, 3×4). Hasil: status Bersih / Perlu Dicek / Kotor,
        skor peluang Kotor, dan peta area merah yang menandai bagian foto yang paling memerlukan perhatian.</p></div>""")
    else:
        section("Hasil analisis", f"Sesi ini · {len(rows)} foto", "Foto terbaru ditampilkan paling atas.")
        for idx in range(len(rows) - 1, -1, -1):
            r = rows[idx]
            im = st.session_state.imgs[r["SHA256"]]
            with st.container(border=True):
                a, b, c = st.columns([1, 1, 0.85], gap="medium")
                a.markdown(f"<div class='imgcard'><img src='data:image/jpeg;base64,{im['orig_b64']}'>"
                           f"<div class='cap'>Foto asli · {html.escape(r['File'])}</div></div>", unsafe_allow_html=True)
                b.markdown(f"<div class='imgcard scan'><img src='data:image/jpeg;base64,{im['map_b64']}'>"
                           f"<div class='cap'>{'Tidak ada area yang ditandai — foto dinilai bersih' if r['Status'] == 'Bersih' else 'Peta area yang memerlukan perhatian (maks. 3 bagian)'}</div></div>", unsafe_allow_html=True)
                with c:
                    md(f"{badge(r['Status'])} <span class='small'>&nbsp;{html.escape(zone_label(r['RTH_ID']))} · {r['Tanggal']}</span>")
                    g = go.Figure(go.Indicator(
                        mode="gauge+number", value=r["Skor_Kotor"] * 100,
                        number={"suffix": "%", "font": {"size": 34}},
                        title={"text": "Skor peluang Kotor", "font": {"size": 13}},
                        gauge={"axis": {"range": [0, 100]}, "bar": {"color": SCOL[r["Status"]]},
                               "steps": [{"range": [0, model.low * 100], "color": "rgba(62,158,122,.22)"},
                                         {"range": [model.low * 100, model.high * 100], "color": "rgba(227,163,59,.25)"},
                                         {"range": [model.high * 100, 100], "color": "rgba(210,85,63,.22)"}]}))
                    show_chart(style_fig(g, 210))
                    msg = {"Kotor": "Terdeteksi indikasi sampah/serasah. Prioritaskan penanganan lokasi ini.",
                           "Perlu Dicek": "Model ragu. Mohon pengawas memeriksa foto secara visual.",
                           "Bersih": "Tidak terdeteksi indikasi sampah/serasah yang signifikan."}[r["Status"]]
                    st.caption(msg)
                    choice = st.radio("Penilaian pengawas", ["Belum", "Kotor", "Bersih", "Ragu"],
                                      key=f"conf_{r['SHA256']}", horizontal=True)
                    if choice != "Belum":
                        r["Label_Pengawas"] = choice
                        r["Konfirmasi_Pengawas"] = ("Ragu" if choice == "Ragu"
                                                    else "Sesuai" if choice == r["Status"] else "Koreksi")
                    else:
                        r["Label_Pengawas"], r["Konfirmasi_Pengawas"] = "", ""

        sess = pd.DataFrame(rows, columns=COLUMNS)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for r in rows:
                im = st.session_state.imgs[r["SHA256"]]
                stem = Path(im["name"]).stem
                zf.writestr(f"{r['RTH_ID']}/{r['RTH_ID']}_{r['Tanggal'].replace('-', '')}_{stem}.jpg", im["raw"])
            zf.writestr("hasil_analisis_sesi.csv", sess.to_csv(index=False))
        d1c, d2c = st.columns(2)
        d1c.download_button("⬇️ Unduh hasil sesi (CSV)", sess.to_csv(index=False).encode("utf-8-sig"),
                            "smartpark_hasil_sesi.csv", "text/csv")
        d2c.download_button("📦 Unduh paket foto untuk folder incoming (ZIP)", buf.getvalue(),
                            "smartpark_incoming.zip", "application/zip",
                            help="Ekstrak ke SMART_PARK_V2/01_images/incoming/ di Google Drive, lalu jalankan "
                                 "Bab 11–12 notebook agar foto masuk log permanen dan dapat dikonfirmasi.")

# =========================================================== tab: map
with tab_map:
    known = data[data["RTH_ID"].isin(list(ZNAME))]
    latest = (known.sort_values(["Tanggal", "Waktu_Analisis"]).groupby("RTH_ID").tail(1).set_index("RTH_ID"))
    counts = known.groupby("RTH_ID").size()
    feats = []
    for f in zones_gj["features"]:
        p = dict(f["properties"])
        zid = p["ID_Zona"]
        if zid in latest.index:
            lr = latest.loc[zid]
            p.update(Status=lr["Status"], Skor=f"{lr['Skor_Kotor']:.2f}",
                     Tanggal_Terakhir=lr["Tanggal"].strftime("%d-%m-%Y") if pd.notna(lr["Tanggal"]) else "-",
                     Jumlah_Foto=int(counts.get(zid, 0)))
            tb = map_b64(lr, 300)
            p["popup"] = (f"<b>{html.escape(p['Nama_RTH'])}</b><br>Status: <b>{p['Status']}</b> (skor {p['Skor']})"
                          f"<br>Foto terakhir: {p['Tanggal_Terakhir']}"
                          + (f"<br><img src='data:image/jpeg;base64,{tb}' width='260'>" if tb else ""))
        else:
            p.update(Status="Belum ada data", Skor="-", Tanggal_Terakhir="-", Jumlah_Foto=0,
                     popup=f"<b>{html.escape(p['Nama_RTH'])}</b><br>Belum ada foto pada filter ini.")
        feats.append({"type": "Feature", "properties": p, "geometry": f["geometry"]})

    left, right = st.columns([2.3, 1], gap="large")
    with left:
        section("Peta kebersihan", "Status terakhir per zona RTH",
                "Warna mengikuti status foto terakhir. Klik zona untuk melihat foto dan peta areanya.")
        m = folium.Map(location=[-7.027, 107.519], zoom_start=15, tiles=None, control_scale=True)
        folium.TileLayer("CartoDB positron", name="Peta terang").add_to(m)
        folium.TileLayer(tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                         attr="Esri World Imagery", name="Citra satelit").add_to(m)
        gj = folium.GeoJson(
            {"type": "FeatureCollection", "features": feats}, name="Zona RTH",
            style_function=lambda f: {"fillColor": SCOL.get(f["properties"]["Status"], "#5B6B66"),
                                      "color": "#1F3B33", "weight": 1.3, "fillOpacity": .68},
            highlight_function=lambda f: {"weight": 3.5, "color": "#7A5C8E", "fillOpacity": .88},
            tooltip=folium.GeoJsonTooltip(fields=["ID_Zona", "Nama_RTH", "Status", "Skor", "Tanggal_Terakhir",
                                                  "Jumlah_Foto", "Prioritas_Capstone"],
                                          aliases=["ID", "Zona", "Status", "Skor", "Foto terakhir",
                                                   "Jumlah foto", "Prioritas capstone"], sticky=True),
            popup=folium.GeoJsonPopup(fields=["popup"], labels=False, max_width=300))
        gj.add_to(m)
        m.fit_bounds(gj.get_bounds(), padding=(20, 20))
        folium.LayerControl(collapsed=True).add_to(m)
        st_folium(m, height=590, use_container_width=True, returned_objects=[])
        md(" ".join(f"<span class='badge' style='background:{SCOL[s]}'>{s.upper()}</span>"
                    for s in [*STATUS_ORDER, "Belum ada data"]))
    with right:
        section("Tindak lanjut", "Zona prioritas penanganan", "Foto terakhir berstatus Kotor / Perlu Dicek, urut dari skor tertinggi.")
        pr = latest[latest["Status"] != "Bersih"].sort_values("Skor_Kotor", ascending=False).head(8)
        if pr.empty:
            st.success("Tidak ada zona berstatus Kotor atau Perlu Dicek pada filter ini.")
        for zid, r in pr.iterrows():
            tind = CAP.loc[zid, "Tindakan_Capstone"] if zid in CAP.index else "-"
            md(f"""<div class="panel"><div class="eyebrow">{zid} · prioritas capstone {html.escape(str(CAP.loc[zid, 'Prioritas_Capstone']))}</div>
            <h4>{html.escape(ZNAME[zid])}</h4><p>{badge(r['Status'])} &nbsp;skor <b>{r['Skor_Kotor']:.2f}</b>
            · {r['Tanggal'].strftime('%d-%m-%Y') if pd.notna(r['Tanggal']) else '-'}</p>
            <p class="small">Tindakan capstone: {html.escape(str(tind))}</p></div>""")

# ====================================================== tab: monitoring
with tab_mon:
    section("Monitoring", "Ringkasan kondisi kebersihan", "Mengikuti filter pada panel samping.")
    if data.empty:
        st.info("Belum ada data pada filter ini.")
    else:
        a, b = st.columns([1, 1.6], gap="large")
        with a:
            pie = go.Figure(go.Pie(labels=STATUS_ORDER, values=[cnt[s] for s in STATUS_ORDER], hole=.62,
                                   marker=dict(colors=[SCOL[s] for s in STATUS_ORDER]), sort=False,
                                   textinfo="percent"))
            pie.update_layout(title="Komposisi status",
                              annotations=[dict(text=f"<b>{n}</b><br>foto", showarrow=False, font_size=20, font_family="Fraunces, serif", font_color=INK)])
            show_chart(style_fig(pie, 380))
        with b:
            loc = data[data["RTH_ID"] != "Belum ditentukan"]
            lt = pd.crosstab(loc["Lokasi"], loc["Status"]).reindex(columns=STATUS_ORDER, fill_value=0)
            if len(lt):
                lt = lt.assign(_s=(lt["Kotor"] + lt["Perlu Dicek"]) / lt.sum(axis=1)).sort_values("_s", ascending=False)
                bar = go.Figure([go.Bar(y=lt.index, x=lt[s], name=s, orientation="h", marker_color=SCOL[s])
                                 for s in STATUS_ORDER])
                bar.update_layout(barmode="stack", title="Status per lokasi (urut proporsi Kotor + Perlu Dicek)",
                                  yaxis=dict(autorange="reversed"), xaxis_title="Jumlah foto")
                show_chart(style_fig(bar, max(380, 24 * len(lt) + 120)))
        c, d = st.columns(2, gap="large")
        with c:
            dated = data.dropna(subset=["Tanggal"])
            if dated.empty:
                st.info("Belum ada foto bertanggal untuk tren mingguan.")
            else:
                tr = (dated.groupby([pd.Grouper(key="Tanggal", freq="W-MON", label="left", closed="left"), "Status"])
                      .size().unstack(fill_value=0).reindex(columns=STATUS_ORDER, fill_value=0))
                trend = go.Figure([go.Bar(x=tr.index, y=tr[s], name=s, marker_color=SCOL[s]) for s in STATUS_ORDER])
                trend.update_layout(barmode="stack", title="Tren mingguan", yaxis_title="Jumlah foto")
                show_chart(style_fig(trend, 360))
        with d:
            hist = go.Figure([go.Histogram(x=data.loc[data["Status"] == s, "Skor_Kotor"], name=s,
                                           marker_color=SCOL[s], xbins=dict(start=0, end=1, size=0.05))
                              for s in STATUS_ORDER])
            if model:
                for t in (model.low, model.high):
                    hist.add_vline(x=t, line_dash="dash", line_color=PLUM)
            hist.update_layout(barmode="stack", title="Distribusi skor peluang Kotor & ambang keputusan",
                               xaxis_title="Skor", yaxis_title="Jumlah foto")
            show_chart(style_fig(hist, 360))

# ========================================================= tab: gallery
with tab_gal:
    section("Galeri", "Foto dengan peta area perhatian", "Area merah menandai bagian foto yang paling memerlukan penanganan.")
    g1, g2 = st.columns([1, 1])
    gstat = g1.selectbox("Tampilkan status", ["Kotor & Perlu Dicek", "Semua", *STATUS_ORDER])
    gmax = g2.slider("Jumlah foto", 4, 40, 16, step=4)
    gd = data if gstat == "Semua" else (data[data["Status"] != "Bersih"] if gstat == "Kotor & Perlu Dicek"
                                        else data[data["Status"] == gstat])
    gd = gd.sort_values("Skor_Kotor", ascending=(gstat == "Bersih")).head(gmax)
    cards = []
    for i, (_, r) in enumerate(gd.iterrows()):
        b64 = map_b64(r)
        if not b64:
            continue
        tgl = r["Tanggal"].strftime("%d-%m-%Y") if pd.notna(r["Tanggal"]) else "-"
        cards.append(f"<div class='imgcard' style='animation-delay:{min(i, 12) * 0.04:.2f}s'>"
                     f"<img src='data:image/jpeg;base64,{b64}'><div class='cap'>{badge(r['Status'])} "
                     f"&nbsp;skor <b>{r['Skor_Kotor']:.2f}</b><br>{html.escape(r['Lokasi'])} · {tgl}</div></div>")
    if cards:
        md("<div class='gal'>" + "".join(cards) + "</div>")
    else:
        st.info("Tidak ada foto pada filter ini.")

# ============================================================ tab: data
with tab_data:
    section("Data", "Log prediksi", "Unduh data terfilter untuk pelaporan.")
    view = data[["Lokasi", "Tanggal", "File", "Status", "Skor_Kotor", "Sumber", "Petugas",
                 "Label_Pengawas", "Konfirmasi_Pengawas", "Waktu_Analisis"]].sort_values("Tanggal", ascending=False)
    show_table(view, height=520)
    st.download_button("⬇️ Unduh data terfilter (CSV)", view.to_csv(index=False).encode("utf-8-sig"),
                       "smartpark_data_terfilter.csv", "text/csv")

# ===================================================== tab: methodology
with tab_met:
    section("Metodologi", "Bagaimana SMART-PARK V2 menilai foto")
    md("""<div class="steps">
    <div class="step"><b>1 · Standardisasi</b>Koreksi orientasi, RGB, sisi terpanjang 1.280 px. Fungsi identik untuk pelatihan & inferensi.</div>
    <div class="step"><b>2 · Tiling multiskala</b>1 global + 4 menengah (2×2) + 12 lokal (3×4), tumpang-tindih 10%, rasio aspek dijaga.</div>
    <div class="step"><b>3 · Visual embedding</b>DINOv2 ViT-S/14 pralatih (dibekukan), 768 dimensi per tampilan.</div>
    <div class="step"><b>4 · Klasifikasi</b>Regresi logistik teregularisasi pada fitur global + 2×2 → skor peluang Kotor.</div>
    <div class="step"><b>5 · Tiga status</b>Bersih / Perlu Dicek / Kotor berdasarkan ambang dari validasi silang.</div>
    <div class="step"><b>6 · Peta area</b>Classifier tingkat tile menandai bagian foto yang paling memerlukan perhatian.</div>
    </div>""")
    if metrics:
        section("Evaluasi", "Hasil pengujian model", "Angka dari notebook penelitian, bukan dihitung ulang oleh aplikasi.")
        res = pd.DataFrame([
            {"Model": "SMART-PARK V1 (MobileNetV2 + PCA + SVM)", "F1-macro pengembangan (LOLO)": metrics.get("v1_dev_f1"),
             "F1-macro uji eksternal": metrics.get("v1_ext_f1"), "ROC-AUC uji eksternal": metrics.get("v1_ext_auc")},
            {"Model": "SMART-PARK V2 (DINOv2 multiskala)", "F1-macro pengembangan (LOLO)": metrics.get("dev_f1"),
             "F1-macro uji eksternal": metrics.get("ext_f1"), "ROC-AUC uji eksternal": metrics.get("ext_auc")}])
        show_table(res.round(3))
        st.caption(f"Validasi pengembangan: Leave-One-Location-Out pada {metrics.get('n_dev', '–')} foto dari "
                   f"{metrics.get('n_loc', '–')} lokasi. Uji eksternal: {metrics.get('n_ext', '–')} foto berlabel buta, "
                   "dijalankan satu kali.")
    section("Kejujuran ilmiah", "Keterbatasan")
    st.markdown(f"""
- Pada uji eksternal model mengenali kondisi bersih dengan baik (recall Bersih {metrics.get('ext_recall_bersih', float('nan')):.2f}),
  tetapi baru mendeteksi sebagian foto kotor (recall Kotor {metrics.get('ext_recall_kotor', float('nan')):.2f}); kesalahan utama pada **serasah daun tipis** dan jalur teduh.
- Jumlah data uji eksternal kecil sehingga interval kepercayaan lebar.
- Peta area adalah alat bantu visual, bukan deteksi objek tervalidasi.
- Sistem adalah **pendukung keputusan**: status *Perlu Dicek* dan foto penting tetap diverifikasi pengawas;
  konfirmasi pengawas digunakan untuk pelatihan ulang terkendali di notebook.
- Unggahan di aplikasi web tersimpan selama sesi; unduh paket ZIP untuk memasukkannya ke log permanen.
""")
md("<div class='footer'>🌿 <b>SMART-PARK V2</b> · Tugas Akhir Image Analysis · Magister Inovasi Regional Universitas Padjadjaran<br>"
   "UPTD Pemeliharaan Pertamanan Wilayah Perkotaan Soreang · Kabupaten Bandung</div>")
