import React, { useEffect, useMemo, useRef, useState } from 'react';

const BASE = (import.meta?.env?.VITE_CHAT_API_BASE || 'http://127.0.0.1:8000/api').replace(/\/+$/, '');

function nowTime() {
  try {
    return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

export default function ChatbotWidget() {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [messages, setMessages] = useState(() => ([
    {
      role: 'assistant',
      text: "Hi — I can answer questions about this project and show quick forecasts. Try: 'overview forecast' or 'list departments'.",
      ts: nowTime(),
    },
  ]));

  const listRef = useRef(null);
  const canSend = useMemo(() => input.trim().length > 0 && !sending, [input, sending]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const el = listRef.current;
    if (!el) return;
    el.scrollTop = el.scrollHeight;
  }, [open, messages.length]);

  async function send(text) {
    const msg = (text ?? input).trim();
    if (!msg || sending) return;

    setSending(true);
    setInput('');
    setMessages((m) => m.concat([{ role: 'user', text: msg, ts: nowTime() }]));

    try {
      const res = await fetch(`${BASE}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: msg }),
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || 'Chat failed');
      setMessages((m) => m.concat([{ role: 'assistant', text: json.reply || '…', ts: nowTime() }]));
    } catch (e) {
      setMessages((m) => m.concat([{ role: 'assistant', text: `Error: ${e.message}`, ts: nowTime() }]));
    } finally {
      setSending(false);
    }
  }

  return (
    <>
      <button className="chat-fab" onClick={() => setOpen(true)} aria-label="Open chatbot">
        Chat
      </button>

      {open && (
        <div className="chat-modal-overlay" onMouseDown={() => setOpen(false)}>
          <div className="chat-modal" onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
            <div className="chat-modal-header">
              <div className="chat-title">
                <div className="chat-title-main">✨ AntiGravity AI</div>
                <div className="chat-title-sub">Fiscal Intelligence • Grounded Search</div>
              </div>
              <button className="chat-close" onClick={() => setOpen(false)} aria-label="Close chatbot">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>

            <div className="chat-quick">
              <button className="chat-quick-btn" onClick={() => send('overview forecast')}>📈 Forecasts</button>
              <button className="chat-quick-btn" onClick={() => send('list departments')}>🏢 Departments</button>
              <button className="chat-quick-btn" onClick={() => send('what are the project endpoints?')}>🔗 API Docs</button>
              <button className="chat-quick-btn" onClick={() => send('what is GDP?')}>📖 GDP Info</button>
            </div>

            <div className="chat-list" ref={listRef}>
              {messages.map((m, i) => {
                const isTable = m.text.includes('|') && m.text.includes('---');
                return (
                  <div key={i} className={`chat-row ${m.role === 'user' ? 'user' : 'assistant'}`}>
                    <div className={`chat-bubble ${isTable ? 'monospace' : ''}`} style={isTable ? { maxWidth: '95%' } : {}}>
                      <div className="chat-text" style={{ whiteSpace: 'pre-wrap' }}>
                        {m.text.split('\n').map((line, idx) => {
                          // Very basic bold support: **text** -> <strong>text</strong>
                          const parts = line.split(/(\*\*.*?\*\*)/g);
                          return (
                            <div key={idx}>
                              {parts.map((p, pIdx) =>
                                p.startsWith('**') && p.endsWith('**')
                                  ? <strong key={pIdx}>{p.slice(2, -2)}</strong>
                                  : p
                              )}
                            </div>
                          );
                        })}
                      </div>
                      {m.ts && <div className="chat-ts">{m.ts}</div>}
                    </div>
                  </div>
                );
              })}
              {sending && (
                <div className="chat-row assistant">
                  <div className="chat-bubble" style={{ opacity: 0.7, padding: '0.5rem 1rem' }}>
                    <div className="btn-loader" style={{ borderColor: 'var(--accent-muted)', borderTopColor: 'var(--accent)' }}></div>
                  </div>
                </div>
              )}
            </div>

            <div className="chat-inputbar">
              <input
                className="chat-input"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask anything about the fiscal data..."
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) send();
                }}
              />
              <button className="chat-send" disabled={!canSend} onClick={() => send()}>
                {sending ? (
                  <div className="btn-loader" style={{ width: 14, height: 14 }}></div>
                ) : (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><line x1="22" y1="2" x2="11" y2="13"></line><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
