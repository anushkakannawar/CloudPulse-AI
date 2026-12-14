"use client";
import { useEffect, useRef, useState } from "react";
import { useSources } from "../../hooks/useMetrics";
import { api } from "../../lib/api";

type Turn = {
  id: string;
  question: string;
  answer: string;
  sources: { source: string; text: string; offset: number }[];
  confidence: number;
  generator: string;
  feedback: "positive" | "negative" | null;
};

const starterQuestions = [
  "What caused the spike?",
  "Why did the site crash?",
  "How do I fix high CPU?",
  "Why did my cloud bill jump?",
];

export default function Assistant() {
  const sources = useSources();
  const serviceOptions = Array.from(new Set(sources.map((s) => s.service)));

  const [session, setSession] = useState(""),
    [turns, setTurns] = useState<Turn[]>([]),
    [question, setQuestion] = useState(""),
    [service, setService] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const pending = useRef({ query: "", id: "" });

  useEffect(() => {
    let id = localStorage.getItem("cloudpulse-chat");
    if (!id) {
      id = crypto.randomUUID();
      localStorage.setItem("cloudpulse-chat", id);
    }
    let active = true;
    const current = id;
    api<Turn[]>("/rag/chat/" + current + "/history")
      .then((rows) => {
        if (active) setTurns(rows);
      })
      .catch((e) => {
        if (active) setError(String(e));
      })
      .finally(() => {
        if (active) setSession(current);
      });
    return () => {
      active = false;
    };
  }, []);

  function newChat() {
    const fresh = crypto.randomUUID();
    localStorage.setItem("cloudpulse-chat", fresh);
    setSession(fresh);
    setTurns([]);
    setError("");
  }

  async function askText(text: string) {
    if (!text.trim() || busy || !session) return;
    setBusy(true);
    setError("");
    try {
      const query = JSON.stringify([text.trim(), service.trim()]);
      if (query !== pending.current.query)
        pending.current = { query, id: crypto.randomUUID() };
      const t = await api<Turn>("/rag/chat", {
        session_id: session,
        request_id: pending.current.id,
        service: service.trim() || undefined,
        question: text.trim(),
      });
      pending.current = { query: "", id: "" };
      setTurns((prev) => [...prev.filter((row) => row.id !== t.id), t]);
      setQuestion("");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function ask(e: React.FormEvent) {
    e.preventDefault();
    await askText(question);
  }

  async function rate(turn: Turn, rating: "positive" | "negative") {
    try {
      await api("/rag/messages/" + turn.id + "/feedback", { rating });
      setTurns((prev) =>
        prev.map((row) =>
          row.id === turn.id ? { ...row, feedback: rating } : row,
        ),
      );
    } catch (e) {
      setError(String(e));
    }
  }

  return (
    <main>
      <div className="page-head">
        <div>
          <h1>AI Assistant</h1>
          <p className="page-sub">
            Ask plain questions about crashes, CPU spikes, or cloud bills.
          </p>
        </div>
        {turns.length > 0 && (
          <button type="button" className="btn-secondary" onClick={newChat}>
            New Chat
          </button>
        )}
      </div>

      <section className="details" style={{ marginTop: 0 }}>
        <div className="starter-prompts" style={{ marginTop: 0 }}>
          {starterQuestions.map((q) => (
            <button
              key={q}
              type="button"
              disabled={busy || !session}
              onClick={() => askText(q)}
            >
              {q}
            </button>
          ))}
        </div>
      </section>

      {turns.map((t) => (
        <article className="details" key={t.id}>
          <div className="chat-user">{t.question}</div>
          <div className="chat-bot">
            <p style={{ whiteSpace: "pre-line", margin: 0 }}>{t.answer}</p>
          </div>
          <div className="actions" style={{ justifyContent: "space-between" }}>
            <details>
              <summary>Sources ({t.sources.length})</summary>
              {t.sources.map((s, i) => (
                <p key={i} className="card-explain" style={{ marginTop: 8 }}>
                  <strong>
                    [{i + 1}] {s.source}
                  </strong>
                  <br />
                  {s.text}
                </p>
              ))}
            </details>
            <div className="actions" aria-label="Answer feedback" style={{ margin: 0 }}>
              <small>Helpful?</small>
              {(["positive", "negative"] as const).map((r) => (
                <button
                  key={r}
                  className={t.feedback === r ? undefined : "secondary-btn"}
                  aria-pressed={t.feedback === r}
                  disabled={t.feedback === r}
                  onClick={() => rate(t, r)}
                >
                  {r === "positive" ? "Yes" : "No"}
                </button>
              ))}
            </div>
          </div>
        </article>
      ))}

      <form className="details" onSubmit={ask}>
        <div className="controls" style={{ paddingBottom: 10 }}>
          <label>
            Focus service
            <select
              value={service}
              onChange={(e) => setService(e.target.value)}
            >
              <option value="">Auto-detect latest alert</option>
              {serviceOptions.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <textarea
          id="question"
          required
          maxLength={2000}
          placeholder="Ask anything, e.g. Why did the site crash?"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <div className="actions">
          <button disabled={busy || !session}>
            {busy ? "Thinking…" : "Ask Assistant"}
          </button>
        </div>
      </form>
      {error && (
        <p className="notice" role="alert" style={{ marginTop: 12 }}>
          {error}
        </p>
      )}
    </main>
  );
}
