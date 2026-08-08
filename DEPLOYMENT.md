# Deployment

## 1. Docker Compose (full-stack lokal - sudah berjalan di mesin kamu)

```powershell
cd D:\Taufik\multi-tool-agent
docker compose up -d --build
# UI  : http://localhost:8080   (React via nginx, proxy /api -> app:8000)
# API : http://localhost:8000/docs
# Qdrant: http://localhost:6333
```

Env penting (file `.env` di root):
- `GROQ_API_KEY=...` - wajib agar LLM (llama-3.3-70b-versatile) jalan.
- `TAVILY_API_KEY=...` - opsional, mengaktifkan web search sungguhan.
- `EMBEDDINGS_PROVIDER=hashing` (default offline) | `auto`/`st` bila model dense tersedia.
- `QDRANT_API_KEY=...` - wajib hanya jika memakai Qdrant Cloud.

## 2. Single container (API + UI) - untuk platform cloud

Image `Dockerfile.spaces` menggabungkan backend FastAPI + build React (dist) dalam satu container satu port.

```powershell
docker build -f Dockerfile.spaces -t multi-tool-rag .
docker run -p 8000:8000 -e PORT=8000 -e GROQ_API_KEY=... multi-tool-rag
```

FastAPI akan serve UI di `/` dan API di `/api/*`.

## 3. Hugging Face Spaces

Catatan: **Docker Space di HF butuh keanggotaan berbayar**; tier gratis hanya untuk Space Gradio/statis.
Kalau tetap mau dipakai (berbayar): buat Space SDK Docker, push repo, rename `Dockerfile.spaces` -> `Dockerfile`, atur secrets (`GROQ_API_KEY`, `QDRANT_URL`, `QDRANT_API_KEY`).

## 4. Railway / Cloud Run

- **Railway**: trial $5 (tidak permanen gratis). Bisa deploy 2 service (`Dockerfile` + `web/Dockerfile`) atau single `Dockerfile.spaces` + Qdrant Cloud.
- **Cloud Run**: butuh akun billing (kartu). Deploy image single container dengan env `QDRANT_URL`, `GROQ_API_KEY`, dst.

## 5. Deploy GRATIS: Render + Qdrant Cloud (rekomendasi)

Kombinasi paling pas untuk demo portfolio - dua-duanya gratis.

### 5a. Buat vector DB gratis di Qdrant Cloud
1. Buka https://cloud.qdrant.io -> daftar (free).
2. Buat cluster (paket Free, 1 cluster / 1 GB).
3. Salin dua hal dari dashboard:
   - **Cluster URL**, contoh: `https://xxxx.eu-central.aws.cloud.qdrant.io`
   - **API key** (klik kanan bawah dashboard).

### 5b. Push project ke GitHub
Repo harus berisi: `Dockerfile.spaces`, `render.yaml`, `app/`, `web/`, `requirements.txt`, dll.

### 5c. Deploy ke Render
Cara A - otomatis dengan Blueprint (`render.yaml`):
1. Edit `render.yaml` -> ganti `repo:` dengan URL GitHub kamu.
2. https://render.com -> **New -> Blueprint** -> pilih repo -> **Apply**.
3. Render akan membuat service; isi env var yang `sync: false` di dashboard.

Cara B - manual (paling jelas untuk pemula):
1. https://render.com -> daftar -> **New -> Web Service**.
2. Connect ke repo GitHub kamu.
3. Nama: `multi-tool-rag` -> **Runtime: Docker**.
4. **Root Directory:** `./` -> **Dockerfile Path:** `./Dockerfile.spaces`.
5. **Instance Type:** Free.
6. Tambahkan env vars (lihat tabel di bawah) -> **Deploy Web Service**.

### 5d. Env vars yang diisi
| Key | Contoh / nilai |
|---|---|
| `STORAGE_BACKEND` | `qdrant` |
| `QDRANT_URL` | `https://xxxx.cloud.qdrant.io` |
| `QDRANT_API_KEY` | kunci dari Qdrant Cloud |
| `QDRANT_COLLECTION` | `documents` |
| `GROQ_API_KEY` | kunci dari console.groq.com |
| `LLM_PROVIDER` | `groq` |
| `EMBEDDINGS_PROVIDER` | `hashing` |
| `TAVILY_API_KEY` | opsional (web search sungguhan) |

`PORT` diatur otomatis oleh Render; container mendengarkan `$PORT` (default 7860).

### 5e. Verifikasi
Buka `https://<nama-app>.onrender.com/api/health` - harus keluar:
```json
{"status":"ok","storage_backend":"qdrant", ...}
```
UI ada di `https://<nama-app>.onrender.com/`.

### Catatan jujur tentang tier gratis Render
- Web service **tidur** setelah idle ±15 menit; kunjungan pertama butuh 30-60 detik (proses wake).
- Kuota **750 jam/bulan** - cukup untuk demo, tidak untuk online 24/7.
- Disk tidak persisten; semua data ada di Qdrant Cloud (di luar Render), jadi aman.
- Ingin selalu online tanpa sleep? Upgrade Render (~$7/bulan) atau pindah ke Railway berbayar.

## 6. Verifikasi umum

```
GET https://<host>/api/health
```

Response `{"status":"ok","storage_backend":"qdrant","llm_key_configured":true,...}` berarti
backend, vector DB, dan LLM siap dipakai.
