import { useRef, useState } from "react";
import { chat, chatStream, clearDocuments, uploadDocument } from "../api.js";
import { IconBot, IconCheck, IconFile, IconSend, IconSparkles, IconUpload } from "../icons.jsx";

const SUGGESTIONS = [
  "Berapa hari cuti tahunan berbayar untuk karyawan?",
  "Berapa ambang pembelian yang memerlukan persetujuan manajer?",
  "Berapa hari kata sandi dirotasi?",
];

function Dropzone({ file, onFile }) {
  const inputRef = useRef(null);
  const [drag, setDrag] = useState(false);

  return (
    <div
      className={drag ? "dropzone over" : "dropzone"}
      onClick={() => inputRef.current?.click()}
      onDragOver={(e) => {
        e.preventDefault();
        setDrag(true);
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        onFile(e.dataTransfer.files?.[0] ?? null);
      }}
    >
      <div className="big">{file ? <IconFile /> : <IconUpload />}</div>
      {file ? (
        <b>{file.name}</b>
      ) : (
        <>
          <b>Seret &amp; letakkan dokumen di sini, atau klik untuk pilih</b>
          <div className="step">PDF Ã‚Â· TXT Ã‚Â· Markdown - satu dokumen selalu memberi konteks untuk Chat</div>
        </>
      )}
      <input
        ref={inputRef}
        type="file"
        accept=".pdf,.txt,.md,.markdown"
        hidden
        onChange={(e) => onFile(e.target.files?.[0] ?? null)}
      />
    </div>
  );
}

export default function Chat({ health, onUploadDone }) {
  const hasDocs = (health?.indexed_chunks ?? 0) > 0;

  const [messages, setMessages] = useState([]);
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [citations, setCitations] = useState([]);
  const [showCite, setShowCite] = useState(false);

  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);
  const [showAdd, setShowAdd] = useState(false);

  const doUpload = async () => {
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      const data = await uploadDocument(file.name, file);
      setUploadResult(data);
      setFile(null);
      setShowAdd(false);
      onUploadDone?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const doClear = async () => {
    if (!window.confirm("Hapus SEMUA dokumen dari indeks? Tindakan ini tidak bisa dibatalkan.")) return;
    setBusy(true);
    setError("");
    try {
      await clearDocuments();
      setMessages([]);
      setCitations([]);
      setShowCite(false);
      setUploadResult(null);
      setShowAdd(false);
      onUploadDone?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const pushUser = (text) => setMessages((m) => [...m, { role: "user", content: text }]);

  const pushBot = (text) => setMessages((m) => [...m, { role: "bot", content: text }]);

  const ask = async (text) => {
    const q = text || query;
    if (!q.trim() || busy) return;
    setQuery("");
    setCitations([]);
    setShowCite(false);
    setError("");
    pushUser(q);
    setBusy(true);
    try {
      setMessages((m) => [...m, { role: "bot", content: "", pending: true }]);
      let acc = "";
      await chatStream(q, {
        onToken: (t) => {
          acc += t;
          setMessages((m) => {
            const copy = [...m];
            copy[copy.length - 1] = { role: "bot", content: acc, pending: true };
            return copy;
          });
        },
        onDone: () => {
          setMessages((m) => {
            const copy = [...m];
            if (copy.length && copy[copy.length - 1].role === "bot") {
              copy[copy.length - 1].pending = false;
            }
            return copy;
          });
          setBusy(false);
        },
      });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  const answerWithCitations = async () => {
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    if (!lastUser || busy) return;
    setBusy(true);
    setError("");
    try {
      const data = await chat(lastUser.content);
      setCitations(data.citations || []);
      setShowCite(true);
      pushBot(data.answer);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const showUploader = !hasDocs || showAdd;

  return (
    <div className="card chat-card">
      {uploadResult && (
        <div className="success">
          <IconCheck /> {uploadResult.filename} {"->"} {uploadResult.num_chunks} chunk terindeks.
          Sekarang tanya apa saja dari dokumen itu.
        </div>
      )}

      {showUploader ? (
        <div>
          {!hasDocs && (
            <div className="card-title">
              <IconUpload /> Mulai: unggah dokumen dulu
            </div>
          )}
          <Dropzone file={file} onFile={setFile} />
          {error && <div className="error">{error}</div>}
          {file && (
            <div style={{ marginTop: 12 }}>
              <button className="btn btn-primary" disabled={uploading} onClick={doUpload}>
                {uploading ? "Memproses..." : "Upload & Index"}
              </button>
            </div>
          )}
          {!hasDocs && (
            <p className="step" style={{ marginTop: 14 }}>
              Setelah terindex, langsung tanya di kotak chat di bawah dengan konteks dokumen itu.
            </p>
          )}
        </div>
      ) : (
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 10 }}>
          <span className="step">
            Konteks: <b>{health?.indexed_chunks ?? 0} chunk</b> terindeks
          </span>
          <button className="btn btn-ghost" style={{ padding: "6px 12px" }} onClick={() => setShowAdd(true)}>
            <IconUpload /> Tambah dokumen
          </button>
          <button
            className="btn btn-ghost"
            style={{ padding: "6px 12px", color: "#f87171", marginLeft: "auto" }}
            onClick={doClear}
            title="Hapus semua dokumen dari indeks"
          >
            Hapus semua
          </button>
        </div>
      )}

      {messages.length === 0 && hasDocs && (
        <div>
          <div className="card-title">
            <IconSparkles /> Mulai bertanya
          </div>
          <div className="chips">
            {SUGGESTIONS.map((s) => (
              <button key={s} className="chip" onClick={() => ask(s)}>
                {s}
              </button>
            ))}
          </div>
        </div>
      )}

      {messages.length > 0 && (
        <div className="chat-list">
          {messages.map((m, i) => (
            <div key={i} className={m.role === "user" ? "msg user" : "msg bot"}>
              <div className="avatar">{m.role === "user" ? "Ã°Å¸â„¢â€š" : <IconBot />}</div>
              <div className="bubble">
                {m.content}
                {m.pending && <span className="cursor" />}
              </div>
            </div>
          ))}
        </div>
      )}

      {showCite && citations.length > 0 && (
        <div className="citations">
          {citations.map((c) => (
            <span key={c.number} className="cite">
              [{c.number}] {c.filename}
              {c.page ? ` Ã‚Â· hal. ${c.page}` : ""}
            </span>
          ))}
        </div>
      )}

      <div className="composer">
        <input
          className="input"
          type="text"
          placeholder={hasDocs ? "Tanya dokumen Anda..." : "Upload dokumen dulu untuk bertanya"}
          value={query}
          disabled={!hasDocs}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && ask()}
        />
        <button
          className="btn btn-primary"
          disabled={busy || !query.trim() || !hasDocs}
          onClick={() => ask()}
        >
          <IconSend /> Kirim
        </button>
        <button
          className="btn btn-ghost"
          disabled={busy || !hasDocs}
          onClick={answerWithCitations}
          title="Jawab + tampilkan sitasi sumber"
        >
          + Sitasi
        </button>
      </div>
    </div>
  );
}
