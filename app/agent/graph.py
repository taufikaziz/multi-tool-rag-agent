"""LangGraph agent: planner + tools + human-in-the-loop (F5ÃƒÆ’Ã‚Â¢ÃƒÂ¢Ã¢â‚¬Å¡Ã‚Â¬ÃƒÂ¢Ã¢â€šÂ¬Ã…â€œF8).

Topology:
    START -> planner -(conditional)-> rag | calculate | guard | finish
    rag / calculate -> planner                 (multi-step chaining loop)
    guard -supproved-> web -> finish | declined-> finish
    finish -> END
"""
from __future__ import annotations

import re
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.agent.tools import CalculatorTool, RAGSearchTool, WebSearchTool

MAX_STEPS = 4

_MATH_RE = re.compile(r"^[\d+\-*/()%., ]+$")
_WEB_KEYWORDS = (
    "latest", "news", "realtime", "internet", "website", "google", "trending",
    "harga terbaru", "berita", "info terkini", "terbaru", "riset pasar",
)
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def _contains_number(q: str) -> bool:
    return bool(_NUM_RE.search(q))


def _work_number(q: str) -> float | None:
    m = _NUM_RE.search(q)
    return float(m.group().replace(",", ".")) if m else None


def _looks_like_math(q: str) -> bool:
    if _MATH_RE.match(q) is not None and len(_MATH_RE.match(q).group()) == len(q.strip()):
        return any(op in q for op in ("+", "-", "*", "/", "%"))
    return re.search(r"\d\s*[+*/\\-]\s*\d", q) is not None


def _is_web_query(q: str) -> bool:
    lower = q.lower()
    return any(k in lower for k in _WEB_KEYWORDS)


def classify_query(query: str) -> str:
    """Deterministic classifier; an LLM-based router lands in Phase 3 (F9)."""
    if _looks_like_math(query):
        return "calculator"
    if _is_web_query(query):
        return "web_search"
    return "rag_search"


class AgentState(TypedDict, total=False):
    query: str
    steps: list[dict]
    result: dict
    status: str
    approval: Annotated[dict, lambda a, b: b]


def _router(state: AgentState) -> str:
    query = state.get("query", "")
    steps = state.get("steps") or []
    if len(steps) >= MAX_STEPS:
        return "finish"
    if steps:
        last = steps[-1].get("tool")
        if last == "rag_search":
            if not steps[-1].get("ok"):
                # RAG tidak menemukan konteks -> tawarkan web (HITL).
                return "guard"
            if _contains_number(query):
                return "calculate"
        return "finish"
    tool = classify_query(query)
    return {"calculator": "calculate", "rag_search": "rag", "web_search": "guard"}[tool]


class AgentGraph:
    """Compiled LangGraph with run / resume / state helpers."""

    def __init__(self, rag: RAGSearchTool, web: WebSearchTool | None = None) -> None:
        self._rag = rag
        self._calc = CalculatorTool()
        self._web = web if web is not None else WebSearchTool()
        self._graph = self._build()

    def _build(self):
        async def _planner(_state: AgentState) -> AgentState:
            return {}

        async def _rag_node(state: AgentState) -> AgentState:
            result = await self._rag.run(state["query"])
            return {"steps": (state.get("steps") or []) + [result]}

        async def _calc_node(state: AgentState) -> AgentState:
            query = state["query"]
            steps = list(state.get("steps") or [])
            rag_step = next((s for s in reversed(steps) if s.get("tool") == "rag_search"), None)
            entries = (rag_step or {}).get("entries") or []
            num = _work_number(query)
            if entries and num is not None:
                thresholds = RAGSearchTool.numbers_in(entries)
                if thresholds:
                    near = min(thresholds, key=lambda t: abs(t - num))
                    result = self._calc.run(f"{num} - {near}")
                    result["label"] = f"bandingkan {num} vs ambang {near} dari dokumen"
                else:
                    result = self._calc.run(query)
            else:
                result = self._calc.run(query)
            return {"steps": steps + [result]}

        async def _web_node(state: AgentState) -> AgentState:
            result = await self._web.run(state["query"])
            return {"steps": (state.get("steps") or []) + [result]}

        async def _guard_node(state: AgentState) -> AgentState:
            rag_step = next(
                (s for s in reversed(state.get("steps") or []) if s.get("tool") == "rag_search"), None
            )
            reason = (
                "RAG tidak menemukan konteks relevan di dokumen; agent ingin mencoba web (eksternal)."
                if rag_step and not rag_step.get("ok")
                else "Tool eksternal memerlukan persetujuan human (human-in-the-loop)."
            )
            question = {
                "tool": "web_search",
                "query": state.get("query", ""),
                "reason": reason,
            }
            decision = interrupt(question)
            p = dict(decision) if isinstance(decision, dict) else {"approve": bool(decision)}
            return {"approval": p, "status": "approved" if p.get("approve") else "declined"}

        def _guard_route(state: AgentState) -> str:
            return "web" if (state.get("approval") or {}).get("approve") else "finish"

        async def _finish_node(state: AgentState) -> AgentState:
            steps = list(state.get("steps") or [])
            answer = AgentGraph._compose_answer(steps, state.get("approval"))
            return {"result": {"answer": answer, "steps": steps}, "status": "done"}

        g = StateGraph(AgentState)
        guide = {
            "planner": _planner,
            "rag": _rag_node,
            "calculate": _calc_node,
            "web": _web_node,
            "guard": _guard_node,
            "finish": _finish_node,
        }
        for name, fn in guide.items():
            g.add_node(name, fn)
        g.add_edge(START, "planner")
        g.add_conditional_edges(
            "planner",
            _router,
            {"rag": "rag", "calculate": "calculate", "guard": "guard", "finish": "finish"},
        )
        g.add_edge("rag", "planner")
        g.add_edge("calculate", "planner")
        g.add_conditional_edges(
            "guard",
            _guard_route,
            {"web": "web", "finish": "finish"},
        )
        g.add_edge("web", "finish")
        g.add_edge("finish", END)
        return g.compile(checkpointer=MemorySaver())

    # -- public helpers -----------------------------------------------------
    async def run(self, query: str, thread_id: str) -> dict:
        cfg = {"configurable": {"thread_id": thread_id}}
        out = await self._graph.ainvoke({"query": query, "steps": [], "status": "running"}, cfg)
        return self._outcome(out, cfg)

    async def resume(self, thread_id: str, decision: dict) -> dict:
        cfg = {"configurable": {"thread_id": thread_id}}
        out = await self._graph.ainvoke(Command(resume=decision), cfg)
        return self._outcome(out, cfg)

    def state(self, thread_id: str) -> dict | None:
        try:
            snap = self._graph.get_state({"configurable": {"thread_id": thread_id}})
        except Exception:
            return None
        vals = dict(snap.values) if snap.values else {}
        return {
            "thread_id": thread_id,
            "next": list(snap.next) if snap.next else [],
            "status": vals.get("status"),
            "query": vals.get("query"),
            "steps": vals.get("steps"),
            "result": vals.get("result"),
        }

    def _outcome(self, out, cfg) -> dict:
        st = self._graph.get_state(cfg)
        vals = dict(st.values) if st.values else {}
        if "__interrupt__" in out:
            return {
                "status": "needs_approval",
                "pending": [i.value for i in out["__interrupt__"]],
                "result": None,
                "steps": vals.get("steps"),
            }
        return {
            "status": vals.get("status", "done"),
            "result": vals.get("result"),
            "steps": vals.get("steps"),
        }

    @staticmethod
    def _compose_answer(steps, approval) -> str:
        lines = []
        for s in steps:
            tool = s.get("tool")
            if tool == "calculator":
                label = s.get("label") or s.get("expr") or s.get("output", "")
                lines.append(f"Kalkulasi: {label} -> {s.get('result')}")
            elif tool == "rag_search":
                entries = s.get("entries") or []
                if s.get("ok", bool(entries)):
                    top = entries[0]
                    src = f"{top.get('filename') or '?'} halaman {top.get('page') or '?'}"
                    lines.append(f"[RAG] ({src}) {top.get('snippet', '')[:160]}")
                else:
                    lines.append("[RAG] tidak ada konteks relevan ditemukan di dokumen.")
            elif tool == "web_search":
                lines.append(f"[WEB] {s.get('output', '')}")
        if not lines:
            lines.append("Agent tidak menjalankan tool apa pun.")
        if isinstance(approval, dict) and approval.get("approve") is False:
            lines.append("Catatan: akses web ditolak oleh human (human-in-the-loop).")
        return "\n".join(lines)