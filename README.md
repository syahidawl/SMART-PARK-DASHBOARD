# SMART-PARK V2 — Dashboard Monitoring Kebersihan RTH Soreang

Aplikasi web Streamlit untuk SMART-PARK V2: unggah foto taman, analisis kebersihan otomatis
(Bersih / Perlu Dicek / Kotor), peta area yang memerlukan perhatian, peta status per zona RTH,
monitoring, galeri, dan ringkasan metodologi.

## Struktur repositori

```
app.py                  # aplikasi Streamlit
smartpark_core.py       # preprocessing + inferensi (identik dengan notebook)
requirements.txt
.streamlit/config.toml  # tema
assets/logo.gif, logo.png
data/zones.geojson      # 30 zona RTH (dikonversi dari EPSG:32748 ke WGS84)
data/predictions_log.csv   ← dari ekspor notebook (Bab 13.3)
data/maps/*.jpg            ← dari ekspor notebook (Bab 13.3)
model/smartpark_v2.json    ← dari ekspor notebook (Bab 13.3)
```

## Langkah pemasangan

1. Jalankan sel **13.3 Ekspor Aplikasi Web** di notebook Colab. File `smartpark_streamlit_export.zip` akan terunduh.
2. Ekstrak ZIP tersebut ke folder repositori ini. Folder `model/` dan `data/` akan terisi.
3. Unggah seluruh isi folder ke repositori GitHub. **Gunakan repositori privat**, karena foto dokumentasi dapat memuat orang.
4. Di [share.streamlit.io](https://share.streamlit.io) pilih *Create app*, lalu pilih repositori, branch `main`, dan file `app.py`.
   Pada *Advanced settings* pilih Python 3.12.
5. Pemuatan pertama memerlukan beberapa menit (instalasi PyTorch CPU). Analisis foto pertama memuat model DINOv2 (±30–60 detik), dan foto berikutnya beberapa detik.

## Menjalankan lokal

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Alur operasional

- Foto yang diunggah di aplikasi web tersimpan **selama sesi**. Gunakan tombol **Unduh paket foto untuk folder incoming (ZIP)**,
  lalu ekstrak ke `SMART_PARK_V2/01_images/incoming/` di Google Drive. Nama file sudah memuat kode lokasi dan tanggal.
- Jalankan Bab 11–12 notebook: foto masuk log permanen dan dapat dikonfirmasi pengawas. Konfirmasi digunakan untuk pelatihan ulang terkendali.
- Jalankan ulang sel 13.3 dan perbarui `data/` di GitHub agar dashboard web menampilkan data terbaru.

## Catatan

- Status dari model bersifat **pendukung keputusan**. Foto berstatus *Perlu Dicek* memerlukan verifikasi pengawas.
- Prediksi *Demo-internal* adalah data pengembangan (in-sample), hanya untuk ilustrasi.
- Kepala klasifikasi disimpan sebagai parameter numerik (JSON), sehingga aplikasi tidak bergantung pada versi scikit-learn.
