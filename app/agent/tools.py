"""Tools the agent can call: RAG search, calculator, web search."""
from __future__ import annotations

import ast
import logging
import operator
import re
from abc import ABC, abstractmethod

from app.retrieval.retriever import Retriever

logger = logging.getLogger(__name__)

_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS = frozenset(
    """
    the a an and or but not is are was were be been being do does did have
    has had will would can could should may might must with what which who
    whom whose how why where when of in on at to for from by about into
    than as if then so it its this that these those i you he she we they
    them me my your our their also only just per yang dan di ke dari untuk
    dengan pada adalah itu ini saja sudah tidak apa berapa bagaimana yang
    dalam oleh apakah kapan siapa mana juga akan harus sedang bisa dapat
    sana sini naik turun pak bu anda kamu saya ada sendiri
    """.split()
)


def _content_tokens(text: str) -> set[str]:
    """Token kata penting (tanpa stopword) untuk cek relevansi RAG."""
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 1}


_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.USub: operator.neg, ast.UAdd: operator.pos}


class Tool(ABC):
    name: str = "tool"

    @abstractmethod
    def describe(self) -> str: ...

    @abstractmethod
    async def run(self, arg: str, **kwargs) -> dict: ...


class RAGSearchTool(Tool):
    """Search the document collection (Qdrant) for relevant chunks."""

    name = "rag_search"

    def __init__(
        self, retriever: Retriever, top_k: int = 3, min_score: float | None = None
    ) -> None:
        self._retriever = retriever
        self._top_k = top_k
        self._min_score = min_score if min_score is not None else retriever.default_threshold()

    def describe(self) -> str:
        return "retrieve relevant context from the uploaded knowledge base."

    async def run(self, arg: str, **kwargs) -> dict:
        hits = await self._retriever.search(arg, self._top_k, 0.0)
        entries = [
            {
                "chunk_id": h.id,
                "score": round(h.score, 4),
                "snippet": h.content[:400],
                "filename": h.metadata.get("filename"),
                "page": h.metadata.get("page"),
            }
            for h in hits
        ]
        query_tokens = _content_tokens(arg)
        relevant = any(
            h.score >= self._min_score and bool(_content_tokens(h.content) & query_tokens)
            for h in hits
        )
        if not relevant:
            return {"ok": False, "tool": self.name, "output": "No relevant context found.", "entries": entries}
        return {"ok": True, "tool": self.name, "output": "Found relevant context.", "entries": entries}

    @staticmethod
    def numbers_in(entries) -> list[float]:
        vals: list[float] = []
        for e in entries:
            snippet = e.get("snippet", "")
            vals += [float(m.replace(",", ".")) for m in _NUMBER_RE.findall(snippet)]
        return vals


class CalculatorTool(Tool):
    """Safely evaluate simple arithmetic expressions."""

    name = "calculator"

    def describe(self) -> str:
        return "evaluate an arithmetic expression such as 15000 - 2500."

    def run(self, arg: str, **kwargs) -> dict:
        expr = arg.strip().replace(",", "")
        expr = re.sub(r"\s+", "", expr)
        if expr == "":
            return {"ok": False, "tool": self.name, "output": "empty expression"}
        try:
            result = self._eval(expr)
        except Exception as exc:
            return {"ok": False, "tool": self.name, "expr": arg, "output": f"cannot evaluate: {exc}"}
        return {"ok": True, "tool": self.name, "expr": arg, "output": f"{expr} = {result}", "result": result}

    def _eval(self, expr: str):
        tree = ast.parse(expr, mode="eval")
        return self._eval_node(tree.body)

    def _eval_node(self, node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            return _BIN_OPS[type(node.op)](self._eval_node(node.left), self._eval_node(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](self._eval_node(node.operand))
        raise ValueError(f"unsupported syntax: {type(node).__name__}")


class WebSearchTool(Tool):
    """Web search: Tavily bila API key tersedia, selain itu simulasi (offline)."""

    name = "web_search"
    sensitive = True

    def __init__(self, engine=None) -> None:
        from app.agent.websearch import TavilyWebSearch

        self._engine = engine if engine is not None else TavilyWebSearch()

    def describe(self) -> str:
        return "search the internet for fresh, external information."

    async def run(self, arg: str, **kwargs) -> dict:
        if self._engine.enabled:
            try:
                output = await self._engine.search(arg)
                return {"ok": True, "tool": self.name, "output": output}
            except Exception as exc:
                logger.warning("web search sungguhan gagal (%s); fallback simulasi", exc)
        return {
            "ok": True,
            "tool": self.name,
            "output": (
                "Web search masih simulasi (TAVILY_API_KEY belum diaktifkan). "
                f"Query yang diajukan: {arg[:120]}"
            ),
        }


def safe_eval_expression(expr: str):
    """Public wrapper used by tests."""
    return CalculatorTool()._eval(expr)