# Product Requirements Document (PRD)
## Multi-Tool RAG Agent — Portofolio Proyek AI Product Engineer

**Author:** Taufik Abdul Aziz
**Versi:** 1.0
**Tanggal:** Agustus 2026
**Status:** Draft — Siap Dieksekusi

---

## 1. Latar Belakang & Problem Statement

Berdasarkan analisis terhadap 17 lowongan AI Engineer di Glints yang sudah dilamar dan belum lolos, ditemukan pola gap yang konsisten antara kualifikasi yang diminta market dengan portofolio yang dimiliki saat ini:

| Kualifikasi yang sering diminta | Status saat ini |
|---|---|
| Agent dengan tool-calling (LangGraph) | Belum ada |
| Vector database modern (Qdrant/pgvector/Pinecone) | Hanya FAISS |
| Integrasi LLM API komersial (OpenAI/Gemini/Claude) | Hanya Llama lokal |
| Production concerns (caching, rate limit, fallback, streaming) | Belum ada |
| FastAPI | Hanya Flask |
| Model evaluation & versioning (MLflow) | Belum ada |
| Containerization (Docker) | Belum ada |

Proyek RAG yang sudah dimiliki (AI Learning Assistant Chatbot) baru menutup kualifikasi paling dasar. Proyek ini dirancang untuk secara spesifik menutup **seluruh gap di atas dalam satu portofolio yang koheren**, sehingga bisa langsung dipakai sebagai bukti kerja di CV, wawancara, dan lamaran kerja untuk role **AI Product Engineer**.

## 2. Tujuan (Goals)

1. Membangun 1 proyek portofolio yang menjawab 80%+ kualifikasi teknis "Must-Have" dari lowongan AI Engineer/AI Product Engineer yang sudah dianalisis.
2. Menghasilkan aplikasi yang benar-benar bisa di-demo secara live (bukan cuma notebook), sesuai ekspektasi recruiter ("GitHub repositories, deployed demos... matters more than years of experience").
3. Menyediakan bahan cerita konkret untuk dijawab saat wawancara teknis (arsitektur, trade-off, debugging).

## 3. Non-Goals (Di Luar Cakupan)

- Bukan riset model baru / training LLM dari nol.
- Bukan sistem multi-user dengan autentikasi kompleks (cukup single-user demo).
- Bukan fokus ke Computer Vision (dipisah jadi proyek lain jika diperlukan).
- Bukan produk komersial — murni portofolio teknis.

## 4. Target "User"

- **Primer:** Recruiter/Hiring Manager AI Engineer yang mengevaluasi portofolio dalam 5–10 menit.
- **Sekunder:** Interviewer teknis yang akan menanyakan detail arsitektur & keputusan desain saat technical interview.

## 5. Ringkasan Fitur (Functional Requirements)

### 5.1 Core: RAG Pipeline
| ID | Requirement | Prioritas |
|---|---|---|
| F1 | Upload dokumen (PDF/teks) dan lakukan chunking + embedding | Must |
| F2 | Simpan embedding di **Qdrant** (vector DB, ganti dari FAISS) | Must |
| F3 | Retrieval berbasis similarity search dengan konfigurasi top-k | Must |
| F4 | Generate jawaban dengan sitasi sumber dokumen (grounding + citation) | Must |

### 5.2 Core: Agent & Tool-Calling
| ID | Requirement | Prioritas |
|---|---|---|
| F5 | Bangun agent menggunakan **LangGraph** (bukan chain linear) | Must |
| F6 | Agent bisa memilih tool: RAG search, web search, atau kalkulator | Must |
| F7 | Agent mendukung multi-step reasoning (bukan single-turn) | Should |
| F8 | Human-in-the-loop checkpoint untuk aksi sensitif (opsional) | Could |

### 5.3 Core: LLM Integration
| ID | Requirement | Prioritas |
|---|---|---|
| F9 | Integrasi minimal 1 LLM API komersial (OpenAI atau Gemini) | Must |
| F10 | Fallback otomatis ke model lokal (Llama) jika API komersial gagal/limit | Should |
| F11 | Streaming response ke client | Should |

### 5.4 Backend & API
| ID | Requirement | Prioritas |
|---|---|---|
| F12 | Bangun REST API dengan **FastAPI** (async native) | Must |
| F13 | Endpoint terdokumentasi (OpenAPI/Swagger otomatis dari FastAPI) | Must |
| F14 | Rate limiting sederhana per user/session | Should |
| F15 | Caching hasil retrieval untuk query berulang (Redis atau in-memory) | Should |

### 5.5 MLOps & Observability
| ID | Requirement | Prioritas |
|---|---|---|
| F16 | Logging eksperimen/versi prompt & konfigurasi dengan **MLflow** | Should |
| F17 | Evaluasi kualitas jawaban dengan metrik lokal (pengganti RAGAS agar tidak bergantung LLM model tertentu) + opsional LLM-judge dari provider aktif | Should |
| F18 | Basic error handling & logging terstruktur | Must |

### 5.6 Deployment
| ID | Requirement | Prioritas |
|---|---|---|
| F19 | Containerize seluruh stack dengan **Docker** + docker-compose | Must |
| F20 | Deploy demo live (Hugging Face Spaces / Railway / GCP Cloud Run) | Must |
| F21 | README lengkap: arsitektur, cara install, cara jalankan, demo link | Must |

## 6. Arsitektur Teknis (High-Level)

```
[User / Frontend sederhana (Streamlit atau React minimal)]
                    |
              [FastAPI Backend]
                    |
        +-----------+-----------+
        |                       |
  [LangGraph Agent]      [Rate Limit + Cache]
        |
  +-----+------+-------------+
  |            |              |
[RAG Tool]  [Web Search   [Calculator/
  |           Tool]        Custom Tool]
  |
[Qdrant Vector DB]
  |
[Embedding Model]
  |
[LLM: OpenAI/Gemini API] --fallback--> [Llama Lokal]

[MLflow: log run & eval] <-- terhubung ke semua komponen di atas
[Docker Compose: orkestrasi seluruh service]
```

## 7. Tech Stack

| Layer | Teknologi |
|---|---|
| Bahasa | Python |
| Agent Framework | LangGraph, LangChain |
| Vector DB | Qdrant (self-host via Docker) |
| LLM | OpenAI/Gemini API + Llama (fallback lokal) |
| Backend | FastAPI |
| Cache | Redis (opsional) atau in-memory |
| MLOps | MLflow (opsional) / tracker lokal JSON, evaluator lokal |
| Deployment | Docker, docker-compose, Hugging Face Spaces/Railway |
| Frontend Demo | Streamlit (cepat) |

## 8. Non-Functional Requirements

- **Reliability:** Sistem tidak crash total jika 1 tool/API gagal (graceful degradation).
- **Observability:** Setiap request bisa ditelusuri — dari prompt masuk sampai jawaban keluar (untuk debug saat interview ditanya).
- **Reproducibility:** README memungkinkan orang lain menjalankan proyek dari nol dalam <15 menit.
- **Cost:** Prioritaskan tier gratis (Qdrant Cloud free tier, Hugging Face Spaces gratis, API dengan quota gratis) — total budget ideal Rp0.

## 9. Metrik Keberhasilan (Success Metrics)

1. Demo bisa diakses live via 1 link, berjalan tanpa perlu setup manual dari sisi viewer.
2. Skor evaluasi rata-rata (overall) ≥ 0.85 - dievaluasi dengan metrik lokal non-RAGAS + optional LLM-judge provider aktif.
3. README & repo GitHub cukup jelas untuk dipahami recruiter non-teknis dalam <5 menit membaca.
4. Semua 21 requirement fungsional (F1–F21) minimal level "Must" selesai diimplementasikan.
5. Bisa menjawab minimal 5 pertanyaan teknis umum interview (lihat Lampiran B) dengan lancar berdasarkan proyek ini.

## 10. Milestone & Timeline (Estimasi 7–10 Hari Kerja)

| Fase | Hari | Deliverable |
|---|---|---|
| 1. Setup & RAG Dasar | 1–2 | Qdrant + embedding + retrieval jalan lokal (F1–F4) |
| 2. Agent & Tool-Calling | 3–4 | LangGraph agent dengan minimal 2 tools (F5–F8) |
| 3. LLM Multi-Provider | 5 | OpenAI/Gemini + fallback Llama (F9–F11) |
| 4. Backend API | 6 | FastAPI + caching + rate limit (F12–F15) |
| 5. MLOps & Eval | 7 | Experiment tracking + evaluator lokal (pengganti RAGAS) (F16–F18) |
| 6. Deployment | 8 | Dockerize + deploy live (F19–F20) |
| 7. Dokumentasi & Polish | 9–10 | README, demo video singkat, update CV/LinkedIn (F21) |

## 11. Risiko & Mitigasi

| Risiko | Mitigasi |
|---|---|
| API LLM komersial kena rate limit saat demo | Fallback ke model lokal + tampilkan pesan jelas di UI |
| Scope terlalu besar, tidak selesai tepat waktu | Prioritaskan requirement "Must" dulu, "Should"/"Could" boleh menyusul |
| Biaya hosting membengkak | Gunakan tier gratis semua service, monitor usage |
| Demo down saat dilihat recruiter | Deploy di platform stabil (HF Spaces/Railway), tambahkan health-check endpoint |

## Lampiran A — Pemetaan Requirement ke Lowongan (Bukti Relevansi)

| Requirement | Muncul di lowongan |
|---|---|
| LangGraph, Agentic AI | Nusa Citra Kelola, Pitjarus Teknologi |
| Vector DB modern | Shell Infotek, Ratu Pertiwi, Prima Data Semesta, All Data International |
| FastAPI | Kualitas Teknologi Asia, Pitjarus, Prima Data Semesta |
| LLM API komersial | Kualitas Teknologi Asia, Shell Infotek |
| Production serving (cache/rate limit/fallback) | All Data International, Pitjarus |
| MLflow/model versioning | Prima Data Semesta |
| Docker | All Data International, Pitjarus, Putra Boga Gemilang |

## Lampiran B — Pertanyaan Interview yang Bisa Dijawab dari Proyek Ini

1. "Kenapa pilih LangGraph dibanding LangChain biasa?"
2. "Bagaimana cara handle kalau LLM API-nya down atau kena rate limit?"
3. "Bagaimana strategi chunking dan kenapa pilih ukuran chunk tersebut?"
4. "Bagaimana kamu evaluasi kualitas jawaban RAG-nya?"
5. "Trade-off apa antara pakai vector DB self-hosted vs managed (Pinecone)?"

---

*Dokumen ini adalah living document — update sesuai perkembangan implementasi.*
