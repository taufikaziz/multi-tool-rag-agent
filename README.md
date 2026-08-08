# Multi-Tool RAG Agent

Portfolio project -- **Multi-Tool RAG Agent** (AI Product Engineer).
Lihat latar belakang & target di [PRD](PRD_Multi_Tool_RAG_Agent.md).

> Status: **Fase 1-7 selesai** - RAG, agent, LLM, production API, MLOps, evaluasi (non-RAGAS), UI React (upload + chat dalam satu menu), + Dockerized full-stack (F19-F21, lihat DEPLOYMENT.md).

## Fitur
- **F1-F4 (RAG)** upload PDF/teks -> parse -> chunk -> embedding -> Qdrant -> retrieval top-k -> jawaban grounded + sitasi.
- **F5-F6 (Agent)** LangGraph agent; tool-set: `rag_search`, `calculator`, `web_search`.
- **F7 (Multi-step)** rag -> calculator, contoh "pembelian 15000?" bandingkan dengan ambang dokumen.
- **F8 (Human-in-the-loop)** `web_search` dipause lewat `interrupt` sampai approve/decline.
- **Fallback RAG -> Web** kalau `rag_search` tidak menemukan konteks relevan, agent otomatis menawarkan `web_search` (tetap butuh persetujuan manusia).
- **F9 (LLM API)** Groq **Llama 3.3 70B Versatile** (`llama-3.3-70b-versatile`), OpenAI-compatible REST.
- **Jawaban akhir natural** jawaban agent dipoles ulang oleh LLM sungguhan (Groq) jadi kalimat yang wajar, bukan dump mentah langkah tool.
- **F10 (Fallback)** rantai: groq -> ollama (Llama lokal) -> simulated. Graceful degradation.
- **F11 (Streaming)** `POST /api/chat/stream` -> SSE `text/event-stream`.
- **F14 (Rate limit)** sliding-window per IP / `X-Session-Id`, header `X-RateLimit-*`, 429 + `Retry-After`.
- **F15 (Cache)** TTL in-memory untuk hasil retrieval & jawaban LLM; hit/miss/eviction bisa dilihat di `/api/health`.
- **F16 (Eksperimen)** tracker run ke `data/experiments/` (JSON); otomatis pakai MLflow bila terpasang (`MLFLOW_ENABLED=true`).
- **F17 (Eval non-RAGAS)** metrik lokal reference-free (context precision/recall, faithfulness, relevance, overall) + optional LLM-judge dari provider aktif (Groq/Ollama).
- Embedding dense default (sentence-transformers); fallback offline `hashing-bow` (ringan, dipakai di Docker). Threshold retrieval otomatis menyesuaikan embedder (hashing = 0.10). Storage `auto`: Qdrant bila reachable.

## Arsitektur singkat

```
[Client] -> FastAPI (app/)
  Ingestion: parse -> chunk -> embed -> Qdrant (Docker :6333, REST/httpx)
  Retriever: top-k + threshold
  Agent (LangGraph): planner -> rag|calculate|guard(web HITL) -> finish
  Generator:
    extractive (offline, kutipan+sitasi)
    |-- LLM chain: Groq(Llama 3.3 70B) -> Ollama(Llama) -> Simulated
    |-- streaming via /api/chat/stream (SSE)
```

## Quickstart

```powershell
docker compose up -d qdrant
Copy-Item .env.example .env   # isi OPENAI_API_KEY bila mau pakai OpenAI
uvicorn app.main:app --reload
```

- Tanpa API key: `LLM_PROVIDER=groq` (atau `auto`) otomatis fallback ke Ollama lalu simulated (offline).
- Butuh model lokal: install [Ollama](https://ollama.com) lalu `ollama pull llama3.2`.
- Swagger docs: `http://localhost:8000/docs`.
- **Deploy gratis?** Lihat [DEPLOYMENT.md](DEPLOYMENT.md) bagian 5 (Render + Qdrant Cloud).

## Endpoints

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/health` | status, storage, jumlah chunk |
| POST | `/api/upload?filename=x.pdf` | body = bytes dokumen |
| POST | `/api/clear` | hapus semua dokumen dari indeks (reset) |
| POST | `/api/retrieve` | `{query, top_k?, threshold?}` -> chunk+skor |
| POST | `/api/chat` | `{query}` -> jawaban LLM + citations |
| POST | `/api/chat/stream` | SSE chunks (`data: {token}` ... `data: [DONE]`) |
| POST | `/api/agent` | `{query, thread_id?}` -> agent |
| POST | `/api/agent/approve` | `{thread_id, approve, comment?}` -> resume HITL |
| POST | `/api/eval` | `{query, ground_truth?}` -> metrik kualitas (F17) |
| GET | `/api/experiments` | daftar run eksperimen terakhir (F16) |
| GET | `/api/agent/{thread_id}` | status/state thread |

## Test

```powershell
$env:STORAGE_BACKEND='memory'
$env:EMBEDDINGS_PROVIDER='hashing'
python -m pytest -q
```

`STORAGE_BACKEND=qdrant` untuk integration ke Qdrant (Docker). `LLM_PROVIDER=simulated` (default di conftest) agar test offline deterministik.

## Env vars penting

| Variabel | Default | Keterangan |
|---|---|---|
| `STORAGE_BACKEND` | `auto` | `auto` \| `qdrant` \| `memory` |
| `QDRANT_URL` | `http://localhost:6333` | REST Qdrant |
| `EMBEDDINGS_PROVIDER` | `auto` | `auto` \| `st` \| `hashing` |
| `LLM_PROVIDER` | `groq` | `groq` \| `auto` \| `openai` \| `ollama` \| `simulated` \| `extractive` |
| `GROQ_API_KEY` / `GROQ_MODEL` | - / `llama-3.3-70b-versatile` | provider komersial (Llama 3.3 70B) |
| `OLLAMA_URL` / `OLLAMA_MODEL` | `:11434` / `llama3.2` | fallback lokal |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `800` / `120` | chunking |
---
| `TOP_K` / `SCORE_THRESHOLD` | `4` / `0.30` | retrieval |
| `RATE_LIMIT_MAX_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | `30` / `60` | sliding window per IP/session |
| `EVAL_USE_LLM_JUDGE` | `false` | evaluator LLM-judge 1-5 via provider aktif |
| `EXPERIMENT_DIR` / `MLFLOW_ENABLED` | `data/experiments` / `false` | experiment tracker |
| `CACHE_TTL_SECONDS` / `CACHE_MAX_SIZE` | `300` / `1024` | TTL cache retrieval & LLM |

## Roadmap (PRD)

- [x] **Fase 1** - RAG dasar (Qdrant + embedding + retrieval)
- [x] **Fase 2** - LangGraph agent + tool-calling (F5-F8)
- [x] **Fase 3** - LLM multi-provider (Groq Llama 3.3 70B) + streaming (F9-F11)
- [x] **Fase 4** - FastAPI production: cache + rate limit (F12-F15)
- [x] **Fase 5** - MLOps: experiment tracking + evaluasi non-RAGAS (F16-F18)
- [x] **Fase 6** - Dockerize full stack (F19); deploy guide F20 di `DEPLOYMENT.md`
- [ ] Fase 7 - README & polish (F21)

## Docker & Deployment (F19-F20)

```powershell
# full stack: qdrant + api + web (nginx)
docker compose up -d --build
# UI: http://localhost:8080 · API: http://localhost:8000/docs
```

Single container untuk HF Spaces / Railway / Cloud Run:

```powershell
docker build -f Dockerfile.spaces -t multi-tool-rag .
```

Detail platform (secrets, port 7860, Qdrant Cloud) ada di [DEPLOYMENT.md](DEPLOYMENT.md).

## Evaluasi (F17) - bukan RAGAS

`scripts/eval.py` menjalankan dataset kecil terhadap sample document dan menghitung metrik offline:

```powershell
$env:STORAGE_BACKEND='memory'
$env:EMBEDDINGS_PROVIDER='hashing'
python scripts/eval.py --top-k 3
```

Metrik: `context_precision`, `context_recall`, `faithfulness`, `relevance`, `overall`. Hasil di-log ke `data/experiments/<run>/` (params + metrics + artifacts).
## FAQ / Troubleshooting

### Kenapa chat bilang "tidak ada konteks relevan" padahal dokumen sudah terindeks?

Penyebab paling umum (dan sudah diperbaiki di sisi backend):

1. **Embedder kata-sama (hash)** - di dalam Docker, aplikasi memakai embedder
   `hashing-bow` karena ringan (tanpa model AI). Embedder ini hanya mencocokkan
   kata yang persis sama, tidak memahami arti. Akibatnya skor kemiripan jadi
   rendah (0.10-0.30) padahal chunk-nya sebenarnya relevan.
2. **Ambang relevansi terlalu tinggi** - konfigurasi `SCORE_THRESHOLD=0.30`
   dirancang untuk embedding semantik (dense). Untuk embedder hash, backend
   sekarang otomatis memakai ambang 0.10 supaya chunk relevan tidak dibuang.
3. **Bahasa tidak sama** - file dokumen dan pertanyaan harus sebahasa. Pertanyaan
   bahasa Indonesia akan gagal menemukan jawaban di dokumen bahasa Inggris
   (dan sebaliknya) selama embedder masih mode hash.
4. **PDF hasil scan / tanpa OCR** - PDF "non OCR" tidak punya lapisan teks.
   `pypdf` hanya mengambil potongan acak, jadi chunk-nya tidak bermakna.
   Gunakan PDF berbasis teks, atau file `.txt` / `.md`.

### Cara pakai yang benar untuk demo

1. Klik **"Hapus semua"** di menu Chat & Dokumen untuk mengosongkan indeks yang
   terisi dokumen lama / file scan.
2. Upload dokumen berbasis teks (misal `sample_data/sample_guide_id.md`).
3. Tanyakan hal yang memang ada di dalam dokumen itu, dalam bahasa yang sama.
4. Jawaban akan menampilkan sitasi `[1]`, `[2]` berikut sumbernya.

### Mau mengembalikan perbaikan backend & UI ke container

Setelah pull perubahan, rebuild dua service:

```powershell
docker compose up -d --build app
docker compose up -d --build web
```

Buka `http://localhost:8080` lalu tekan `Ctrl+F5`.

### Ingin embedding yang mengerti makna kata (opsional, berat ~2 GB)

Pakai `sentence-transformers` agar retrieval paham arti (termasuk campuran
bahasa), dengan mengorbankan ukuran image Docker:

```powershell
pip install -r requirements-ml.txt
# set di .env / docker-compose:
# EMBEDDINGS_PROVIDER=st
docker compose up -d --build app
```

Model `all-MiniLM-L6-v2` akan diunduh saat pertama kali (~90 MB).
