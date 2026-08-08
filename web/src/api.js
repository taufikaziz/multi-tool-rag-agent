// Thin API client for the FastAPI backend (dev: Vite proxy /api -> :8000).
export async function api(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export const uploadDocument = (filename, data) =>
  api(`/api/upload?filename=${encodeURIComponent(filename)}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: data,
  });

export const chat = (query) =>
  api("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });

export async function chatStream(query, { onToken, onDone, onError }) {
  const res = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const parts = buf.split("\n\n");
      buf = parts.pop();
      for (const part of parts) {
        const line = part.split("\n").find((l) => l.startsWith("data: "));
        if (!line) continue;
        const payload = line.slice(6);
        if (payload === "[DONE]") {
          onDone?.();
          continue;
        }
        try {
          onToken?.(JSON.parse(payload).token);
        } catch {
          /* ignore partial frame */
        }
      }
    }
  } catch (err) {
    onError?.(err.message);
  }
}

export const runAgent = (query, threadId) =>
  api("/api/agent", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, thread_id: threadId || null }),
  });

export const approveAgent = (threadId, approve, comment) =>
  api("/api/agent/approve", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ thread_id: threadId, approve, comment }),
  });

export const runEval = (query, groundTruth) =>
  api("/api/eval", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, ground_truth: groundTruth || null }),
  });

export const clearDocuments = () =>
  api("/api/clear", { method: "POST" });
