import { useEffect, useState } from "react";
import { api } from "./api.js";
import { IconBot, IconChat, IconGauge } from "./icons.jsx";
import Chat from "./components/Chat.jsx";
import Agent from "./components/Agent.jsx";
import Eval from "./components/Eval.jsx";

const NAV = [
  { id: "chat", label: "Chat & Dokumen", icon: IconChat },
  { id: "agent", label: "Agent", icon: IconBot },
  { id: "eval", label: "Evaluasi", icon: IconGauge },
];

export default function App() {
  const [tab, setTab] = useState("chat");
  const [health, setHealth] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const ping = async () => {
      try {
        const h = await api("/api/health");
        if (!cancelled) setHealth(h);
      } catch {
        // backend belum siap; polling ulang
      }
    };
    ping();
    const timer = setInterval(ping, 5000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const refreshHealth = async () => {
    try {
      const h = await api("/api/health");
      setHealth(h);
    } catch {
      // abaikan
    }
  };

  const chunks = health?.indexed_chunks ?? 0;
  const llmActive = Boolean(health?.llm_key_configured);
  const activeNav = NAV.find((n) => n.id === tab) ?? NAV[0];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo">MT</div>
          <div className="brand-title">Multi-Tool RAG Agent</div>
        </div>

        {NAV.map((n) => (
          <button
            key={n.id}
            className={tab === n.id ? "nav-item active" : "nav-item"}
            onClick={() => setTab(n.id)}
          >
            <n.icon />
            <span>{n.label}</span>
            {n.id === "chat" && chunks > 0 && <span className="nav-badge">{chunks}</span>}
          </button>
        ))}

        <div className="sidebar-footer">
          <div className="pill-row">
            <span className={health ? "dot ok" : "dot warn"} />
            Backend {health ? "terhubung" : "menunggu..."}
          </div>
          <div className="pill-row">
            <span className={llmActive ? "dot ok" : "dot warn"} />
            LLM {health?.llm_provider ?? "-"} {llmActive ? "aktif" : "(key kosong)"}
          </div>
          <div className="pill-row">
            <span className="dot" style={{ background: "var(--accent-2)" }} />
            {chunks} chunk terindeks
          </div>
        </div>
      </aside>

      <main className="main">
        <div className="topbar">
          <h1 className="page-title">{activeNav.label}</h1>
          <div className="status-pills">
            <div className="pill">
              <span className={health ? "dot ok" : "dot warn"} />
              storage <b>{health?.storage_backend ?? "?"}</b>
            </div>
            <div className="pill">
              <span className={llmActive ? "dot ok" : "dot warn"} />
              LLM <b>{health?.llm_provider ?? "-"}</b>
            </div>
          </div>
        </div>

        {health && chunks === 0 && tab !== "chat" && (
          <div className="hint">
            Belum ada dokumen terindeks - upload dulu di menu Chat & Dokumen.
            <button
              className="btn btn-ghost"
              style={{ marginLeft: 8, padding: "6px 12px" }}
              onClick={() => setTab("chat")}
            >
              Ke Chat & Dokumen
            </button>
          </div>
        )}

        {tab === "chat" && <Chat health={health} onUploadDone={refreshHealth} />}
        {tab === "agent" && <Agent />}
        {tab === "eval" && <Eval />}
      </main>
    </div>
  );
}