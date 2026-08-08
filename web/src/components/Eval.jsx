import { useState } from "react";
import { runEval } from "../api.js";
import { IconGauge } from "../icons.jsx";

const METRICS = [
  ["overall", "Overall"],
  ["context_precision", "Context Precision"],
  ["context_recall", "Context Recall"],
  ["faithfulness", "Faithfulness"],
  ["relevance", "Relevance"],
];

export default function Eval() {
  const [query, setQuery] = useState("what is the annual leave policy?");
  const [gt, setGt] = useState("Employees get 20 days of paid annual leave per year.");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async () => {
    if (!query.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      setResult(await runEval(query, gt));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <div className="card-title">
        <IconGauge /> Evaluasi kualitas (non-RAGAS)
      </div>

      <label className="step" htmlFor="eval-q">Pertanyaan</label>
      <input id="eval-q" className="input" value={query} onChange={(e) => setQuery(e.target.value)} />
      <label className="step" htmlFor="eval-gt" style={{ marginTop: 10 }}>Ground truth (opsional)</label>
      <input id="eval-gt" className="input" value={gt} onChange={(e) => setGt(e.target.value)} />

      <div style={{ marginTop: 14 }}>
        <button className="btn btn-primary" disabled={busy || !query.trim()} onClick={run}>
          {busy ? "MenilaiÃ¢â‚¬Â¦" : "Evaluasi"}
        </button>
      </div>

      {error && <div className="error">{error}</div>}

      {result && (
        <div style={{ marginTop: 18 }}>
          {METRICS.map(([key, label]) => {
            const v = result.metrics[key];
            const pct = typeof v === "number" ? Math.round(v * 100) : 0;
            return (
              <div className="metric" key={key}>
                <div className="metric-top">
                  <span>{label}</span>
                  <b>{typeof v === "number" ? v.toFixed(2) : "Ã¢â‚¬â€œ"}</b>
                </div>
                <div className="bar">
                  <div className="bar-fill" style={{ width: `${pct}%` }} />
                </div>
              </div>
            );
          })}
          <div className="step">Skor &gt; 0.85 umumnya baik. Jawaban yang dinilai:</div>
          <div className="output" style={{ marginTop: 8, maxHeight: 160, overflow: "auto", fontSize: 12.5 }}>
            {result.answer}
          </div>
        </div>
      )}
    </div>
  );
}