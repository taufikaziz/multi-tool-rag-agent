"""AgentService: high-level API over the LangGraph agent."""
from __future__ import annotations

import uuid

from app.agent.graph import AgentGraph
from app.agent.tools import RAGSearchTool
from app.config import settings
from app.retrieval.retriever import Retriever


def _steps_to_text(steps: list[dict]) -> str:
    lines = []
    for s in steps:
        tool = s.get("tool")
        if tool == "rag_search":
            entries = s.get("entries") or []
            if s.get("ok") and entries:
                top = entries[0]
                lines.append(
                    "- rag_search: menemukan konteks dari {} halaman {}".format(
                        top.get("filename") or "?", top.get("page") or "?"
                    )
                )
            else:
                lines.append("- rag_search: tidak ada konteks relevan di dokumen")
        elif tool == "calculator":
            lines.append(
                "- calculator: {} -> {}".format(
                    s.get("label") or s.get("expr") or s.get("output", ""), s.get("result")
                )
            )
        elif tool == "web_search":
            lines.append("- web_search: {}".format((s.get("output") or "")[:120]))
        else:
            lines.append("- {}".format(tool))
    return "\n".join(lines) or "- (agent tidak menjalankan tool apa pun)"


def _summarize_prompt(query: str, steps: list[dict], composed: str) -> str:
    steps_text = _steps_to_text(steps)
    return (
        "Kamu adalah juru bicara jawaban akhir dari sebuah agent AI (RAG + tools).\n\n"
        "Pertanyaan user: \"{}\".\n\n"
        "Langkah yang sudah dieksekusi agent:\n{}\n\n"
        "Draft jawaban mentah:\n{}\n\n"
        "Tulis ulang menjadi jawaban akhir yang natural, ramah, dan singkat "
        "(maksimal 3-4 kalimat) dalam Bahasa Indonesia, dengan aturan:\n"
        "- Rangkum hasil langkah; jangan menyalin format mentah langkah tool.\n"
        "- Jika langkah memakai web_search, ingat: di project ini web_search masih "
        "simulasi (bukan pencarian internet asli). Sampaikan dengan jujur.\n"
        "- Jika agent tidak menemukan konteks di dokumen, katakan itu dan beri saran: "
        "upload dokumen yang relevan atau pakai kata kunci yang ada di dokumen.\n"
        "- Jika ada hasil kalkulasi/angka, sertakan angkanya.\n"
        "Langsung tulis jawabannya saja, tanpa label.\n".format(
            query, steps_text, composed
        )
    )


class AgentService:
    def __init__(self, retriever: Retriever, top_k: int = 3) -> None:
        rag = RAGSearchTool(retriever, top_k=top_k)
        self._graph = AgentGraph(rag)
        self._summarizer = None

    async def run(self, query: str, thread_id: str | None = None) -> dict:
        thread_id = thread_id or uuid.uuid4().hex
        outcome = await self._graph.run(query, thread_id)
        outcome["thread_id"] = thread_id
        await self._polish(query, outcome)
        return outcome

    async def resume(self, thread_id: str, approve: bool, comment: str | None = None) -> dict:
        decision = {"approve": bool(approve), "comment": comment}
        outcome = await self._graph.resume(thread_id, decision)
        outcome["thread_id"] = thread_id
        query = (self._graph.state(thread_id) or {}).get("query") or ""
        await self._polish(query, outcome)
        return outcome

    def get_state(self, thread_id: str) -> dict | None:
        return self._graph.state(thread_id)

    # -- polish jawaban akhir dengan LLM sungguhan -----------------------
    def _llm_ok(self) -> bool:
        """Jangan pakai provider simulasi/extractive saat offline/test."""
        return settings.llm_provider in ("groq", "openai", "auto") and bool(
            settings.groq_api_key or settings.openai_api_key
        )

    async def _polish(self, query: str, outcome: dict) -> None:
        if outcome.get("status") != "done" or not query:
            return
        result = outcome.get("result") or {}
        composed = result.get("answer") or ""
        steps = outcome.get("steps") or []
        if not composed or not self._llm_ok():
            return
        try:
            from app.llm.router import build_llm_router

            if self._summarizer is None:
                self._summarizer = build_llm_router(settings.llm_provider)
            text, provider = await self._summarizer.generate(_summarize_prompt(query, steps, composed))
            if provider == "simulated" or not (text or "").strip():
                return
            result["answer"] = text.strip()
        except Exception:
            # polish gagal -> pertahankan jawaban bawaan graph
            return
