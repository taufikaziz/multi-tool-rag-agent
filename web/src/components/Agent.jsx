import { useState } from "react";
import { approveAgent, runAgent } from "../api.js";
import { IconBot, IconCheck, IconSend, IconX } from "../icons.jsx";

const TOOL_LABEL = {
  rag_search: "RAG Search",
  calculator: "Calculator",
  web_search: "Web Search",
};

export default function Agent() {
  const [query, setQuery] = useState("");
  const [out, setOut] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async (text) => {
    const q = text || query;
    if (!q.trim() || busy) return;
    setQuery("");
    setBusy(true);
    setError("");
    setOut(null);
    try {
      setOut(await runAgent(q));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const decide = async (approve) => {
    setBusy(true);
    try {
      setOut(await approveAgent(out.thread_id, approve, null));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const tools = (out?.steps || []).map((s) => s.tool);

  return (
    <div className="card">
      <div className="card-title">
        <IconBot /> Agent dengan tool-calling (LangGraph)
      </div>

      <div className="composer" style={{ marginBottom: 16 }}>
        <input
          className="input"
          placeholder='Contoh: "apakah pembelian 15000 melebihi ambang?" atau "3 * (4 + 2)"'
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && run()}
        />
        <button className="btn btn-primary" disabled={busy || !query.trim()} onClick={() => run()}>
          <IconSend /> Jalankan
        </button>
      </div>

      {error && <div className="error">{error}</div>}

      {out && out.status === "needs_approval" && (
        <div className="approval-box">
          <div className="pill-row" style={{ marginBottom: 6 }}>
            <span className="dot warn" /> Human-in-the-loop
          </div>
          <div>
            Agent ingin memakai{" "}
            <b>{TOOL_LABEL[out.pending?.[0]?.tool] ?? out.pending?.[0]?.tool}</b> (tool eksternal).
          </div>
          <div className="step">{out.pending?.[0]?.reason}</div>
          <div className="buttons">
            <button className="btn btn-primary" disabled={busy} onClick={() => decide(true)}>
              <IconCheck /> Setujui
            </button>
            <button className="btn btn-danger" disabled={busy} onClick={() => decide(false)}>
              <IconX /> Tolak
            </button>
          </div>
        </div>
      )}

      {out && out.status === "done" && (
        <div>
          {tools.length > 0 && (
            <div className="toolchain">
              {tools.map((t, i) => (
                <span key={i} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  {i > 0 && <span className="tool-arrow">â†’</span>}
                  <span className="tool">{TOOL_LABEL[t] ?? t}</span>
                </span>
              ))}
            </div>
          )}
          <div className="output" style={{ whiteSpace: "pre-wrap" }}>
            {out.result?.answer}
          </div>
        </div>
      )}
    </div>
  );
}