# Ringkasan Proyek — Multi-Tool RAG Agent

Ringkasan ini dibuat untuk keperluan portfolio AI Product Engineer dan interview.
Detail lengkap: [PRD](PRD_Multi_Tool_RAG_Agent.md) · [README](README.md) · [DEPLOYMENT](DEPLOYMENT.md)

## Apa Ini?
Aplikasi **RAG + Agent** full-stack: user upload dokumen (PDF/TXT/MD), sistem mengindeks ke
vector database (Qdrant), lalu pengguna bertanya dalam bahasa alami — jawaban diambil dari
dokumen dengan sitasi, atau ditangani agent multi-tool bila perlu hitungan / pencarian web.

## Status
- **Fase 1–7 selesai.** 21 requirement (F1–F21) terpenuhi.
- Berjalan di **Docker Desktop** (3 container: `qdrant`, `app` FastAPI, `web` React/nginx).
- UI: `http://localhost:8080` · API docs: `http://localhost:8000/docs`.

## Fitur per Fase
### Fase 1 — RAG core (F1–F4)
- Upload & parsing PDF / TXT / MD (pypdf + parser teks).
- Chunking pemisah-berulang (recursive boundary, `CHUNK_SIZE=800`, `CHUNK_OVERLAP=120`) + pelacakan halaman.
- Embedding dense `all-MiniLM-L6-v2` (opsional) + fallback offline `hashing-bow` (dipakai di Docker).
- Vector store **Qdrant** (REST) + fallback in-memory untuk test.
- Retrieval top-k, **threshold adaptif** (hashing=0.10, dense=0.30), dedupe chunk kembar, cache.
- Generator grounded: jawaban + **sitasi [1], [2]**; mode offline (extractive) & mode LLM.

### Fase 2 — Agent multi-tool (F5–F8)
- **LangGraph** plan-route: `rag_search`, `calculator`, `web_search`.
- Multi-step: baca dokumen → hitung (mis. "pembelian 15000 melebihi ambang?").
- **Human-in-the-loop**: tool web butuh tombol Setujui/Tolak.
- Fallback pintar: RAG tidak menemukan konteks relevan → otomatis menawarkan web (HITL).
- Jawaban akhir dipoles jadi kalimat natural oleh LLM (bukan log mentah tool).

### Fase 3 — LLM generator (F9–F11)
- Provider: **Groq Llama 3.3 70B Versatile** (default) → OpenAI → Ollama → simulated (offline).
- Streaming jawaban via SSE: `POST /api/chat/stream`.

### Fase 4 — Kualitas produksi (F12–F15)
- Rate limit sliding-window per IP/session (30 req/menit, header `X-RateLimit-*`, HTTP 429).
- TTL cache retrieval + jawaban LLM (terlihat di `/api/health`).
- OpenAPI docs otomatis (Swagger).

### Fase 5 — Evaluasi tanpa RAGAS (F16–F18)
- Metrik lokal deterministik: `context_precision`, `context_recall`, `faithfulness`, `relevance`, `overall`.
- **LLM-judge opsional** (Llama 3.3 menilai 1–5) — `EVAL_USE_LLM_JUDGE=true`.
- Experiment tracker ke `data/experiments/` (JSON) + MLflow opsional.
- CLI: `python scripts/eval.py` · API: `/api/eval`, `/api/experiments`.

### Fase 6 — Docker (F19–F20)
- `docker-compose.yml`: qdrant + app + web, healthcheck, restart.
- `Dockerfile`: image backend ringan (tanpa torch). `requirements-ml.txt` untuk embedding dense (opsional).
- `web/Dockerfile`: multi-stage (Vite → nginx), proxy `/api`, SSE tanpa buffering.
- `Dockerfile.spaces`: single-container untuk HF Spaces / Render.
- Nginx: `client_max_body_size 50m` (perbaikan error 413 upload besar).

### Fase 7 — UI React & polish (F21)
- UI modern dark glassmorphism; sidebar hanya logo + nama aplikasi.
- Menu **Chat & Dokumen**: upload drag-drop → otomatis chat aktif; tombol **Hapus semua** (reset indeks).
- Menu **Agent**: toolchain terlihat, tombol Setujui/Tolak untuk web search.
- Menu **Tampilan**: progress bar metrik evaluasi.
- Pertanyaan saran & dokumen contoh Bahasa Indonesia.

## Web search (web_search)
- Terintegrasi **Tavily API** (gratis 1.000 kredit/bulan) — aktif bila `TAVILY_API_KEY` diisi.
- Tanpa key: tetap aman (simulasi) + jawaban jujur "web search belum sungguhan".

## Kualitas
- Backend: **44 test lulus** (`pytest`) — cakupan unit + integration (memory & qdrant).
- Frontend: lint + production build lewat Docker (Vite/Rolldown).
- Evaluasi offline berjalan: overall ≈0.73 pada dataset contoh (≈ 5 query).

## Yang belum / catatan jujur
- Embedder default di Docker = `hashing-bow` (ringan, tapi tidak memahami arti kata — bahasa campuran perlu model dense `EMBEDDINGS_PROVIDER=st`).
- Dataset evaluasi kecil (5 query) & masih lexikal — LLM-judge menyediakan skor yang lebih bermakna.
- `web_search` hanya sungguhan setelah Tavily key diisi.

## Cara menjalankan
```powershell
cd D:\Taufik\multi-tool-agent
# isi .env (GROQ_API_KEY, opsional TAVILY_API_KEY)
docker compose up -d --build
```
