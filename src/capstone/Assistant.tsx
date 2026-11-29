import { useEffect, useRef, useState } from "react";
import { Bot, Send, X } from "lucide-react";
import { capApi } from "./api";
import type { AssistantCard } from "./api";

interface ChatMsg {
  role: "user" | "bot";
  text: string;
  cards?: AssistantCard[];
  suggestions?: string[];
  time: string;
}

const INTRO =
  "Hi! I'm the AI energy assistant for HOME-001.\n" +
  "I answer from your live meter data - usage, costs, appliances, " +
  "anomalies, forecast and grid. Try a suggestion below, or ask me anything.";

function clock(): string {
  return new Date().toLocaleTimeString([], {
    hour: "2-digit", minute: "2-digit",
  });
}

/**
 * Floating AI chatbot available on every capstone page. The brain lives in
 * backend/assistant.py - every reply is composed from real meter data, and
 * the safe actions (run detection, run forecast, generate recommendations)
 * call the exact same engine functions as the buttons on the AI pages.
 */
export default function Assistant() {
  const [open, setOpen] = useState(false);
  const [seen, setSeen] = useState(false);
  const [msgs, setMsgs] = useState<ChatMsg[]>([
    {
      role: "bot",
      text: INTRO,
      time: clock(),
      suggestions: [
        "What's my current usage?",
        "Any anomalies?",
        "Bill this month?",
        "How can I save energy?",
      ],
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [msgs, busy, open]);

  function toggle() {
    setOpen((o) => {
      if (!o) setSeen(true);
      return !o;
    });
  }

  async function send(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    setInput("");
    setMsgs((m) => [...m, { role: "user", text: q, time: clock() }]);
    setBusy(true);
    const started = Date.now();
    try {
      const r = await capApi.assistant(q);
      // Keep the typing indicator visible for a natural feel.
      await new Promise((res) =>
        setTimeout(res, Math.max(0, 550 - (Date.now() - started))));
      setMsgs((m) => [...m, {
        role: "bot",
        text: r.reply,
        cards: r.cards,
        suggestions: r.suggestions,
        time: clock(),
      }]);
    } catch (e) {
      setMsgs((m) => [...m, {
        role: "bot",
        text: "I couldn't reach the backend - "
          + (e instanceof Error ? e.message : String(e)),
        time: clock(),
      }]);
    } finally {
      setBusy(false);
    }
  }

  const lastBot = [...msgs].reverse().find((m) => m.role === "bot");

  return (
    <>
      {open && (
        <div className="asst-panel">
          <div className="asst-head">
            <span className="asst-avatar"><Bot size={18} /></span>
            <div className="asst-title">
              <strong>AI Energy Assistant</strong>
              <span>grounded in HOME-001 live data</span>
            </div>
            <button className="asst-close" aria-label="Close assistant"
                    onClick={() => setOpen(false)}>
              <X size={16} />
            </button>
          </div>

          <div className="asst-msgs" ref={scrollRef}>
            {msgs.map((m, i) => (
              <div key={i} className={`asst-row ${m.role}`}>
                {m.role === "bot" && (
                  <span className="asst-avatar sm"><Bot size={13} /></span>
                )}
                <div className="asst-bubble">
                  <p>{m.text}</p>
                  {m.cards && m.cards.length > 0 && (
                    <div className="asst-cards">
                      {m.cards.map((c, j) => (
                        <div key={j} className="asst-card">
                          <span>{c.label}</span>
                          <strong>{c.value}</strong>
                          {c.hint && <em>{c.hint}</em>}
                        </div>
                      ))}
                    </div>
                  )}
                  <time>{m.time}</time>
                </div>
              </div>
            ))}
            {busy && (
              <div className="asst-row bot">
                <span className="asst-avatar sm"><Bot size={13} /></span>
                <div className="asst-bubble typing">
                  <span /><span /><span />
                </div>
              </div>
            )}
          </div>

          <div className="asst-chips">
            {(lastBot?.suggestions ?? []).slice(0, 4).map((s) => (
              <button key={s} className="asst-chip" disabled={busy}
                      onClick={() => void send(s)}>
                {s}
              </button>
            ))}
          </div>

          <form className="asst-input"
                onSubmit={(e) => { e.preventDefault(); void send(input); }}>
            <input
              value={input}
              placeholder="Ask about usage, bill, anomalies..."
              onChange={(e) => setInput(e.target.value)}
              disabled={busy}
            />
            <button type="submit" aria-label="Send"
                    disabled={busy || !input.trim()}>
              <Send size={15} />
            </button>
          </form>
        </div>
      )}

      <button className="asst-fab" aria-label="Open AI assistant"
              onClick={toggle}>
        {open ? <X size={22} /> : <Bot size={22} />}
        {!seen && !open && <span className="asst-dot" />}
      </button>
    </>
  );
}
