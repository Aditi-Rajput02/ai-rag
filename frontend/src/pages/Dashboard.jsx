import React, { useState, useRef, useEffect } from 'react';

const BACKEND = ('http://127.0.0.1:5000') || '/api';

// ─── Design Tokens ────────────────────────────────────────────────────────────
const T = {
  bg0: '#0a0a0b', bg1: '#111113', bg2: '#18181b', bg3: '#1f1f23',
  border: '#2a2a30', borderHi: '#3f3f48',
  accent: '#f5a623', accentDim: '#a36b12', accentBg: '#1a1208',
  blue: '#60a5fa', blueBg: '#0e1b2e',
  green: '#4ade80', greenBg: '#0a1f12',
  red: '#f87171', redBg: '#1f0e0e',
  textPri: '#f4f4f5', textSec: '#8b8b96', textTer: '#52525b',
  mono: "'DM Mono','Fira Code',monospace",
  sans: "'DM Sans','Segoe UI',sans-serif",
};

// ─── Inject global CSS once ───────────────────────────────────────────────────
function GlobalStyles() {
  useEffect(() => {
    const style = document.createElement('style');
    style.textContent = `
      @import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=DM+Sans:wght@300;400;500;600&display=swap');
      *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
      body { background: ${T.bg0}; font-family: ${T.sans}; }
      ::-webkit-scrollbar { width: 4px; }
      ::-webkit-scrollbar-track { background: ${T.bg1}; }
      ::-webkit-scrollbar-thumb { background: ${T.borderHi}; border-radius: 4px; }
      @keyframes spin { to { transform: rotate(360deg); } }
      @keyframes pulseDot { 0%,100%{opacity:1} 50%{opacity:0.25} }
      @keyframes fadeUp { from{opacity:0;transform:translateY(6px)} to{opacity:1;transform:translateY(0)} }
      .fade-up { animation: fadeUp 0.28s ease both; }
      input, textarea {
        background: ${T.bg0}; border: 1px solid ${T.border}; border-radius: 8px;
        color: ${T.textPri}; font-family: ${T.sans}; font-size: 14px;
        padding: 10px 14px; outline: none; transition: border-color 0.15s; width: 100%;
      }
      input:focus, textarea:focus { border-color: ${T.accentDim}; }
      input::placeholder, textarea::placeholder { color: ${T.textTer}; }
      input:disabled, textarea:disabled { opacity: 0.4; cursor: not-allowed; }
    `;
    document.head.appendChild(style);
    return () => document.head.removeChild(style);
  }, []);
  return null;
}

// ─── Primitives ───────────────────────────────────────────────────────────────
function Badge({ children, color = 'amber' }) {
  const colors = {
    amber: { bg: T.accentBg, fg: T.accent, border: '#f5a62322' },
    blue:  { bg: T.blueBg,   fg: T.blue,   border: '#60a5fa22' },
    green: { bg: T.greenBg,  fg: T.green,  border: '#4ade8022' },
    gray:  { bg: T.bg3,      fg: T.textSec,border: T.border    },
  };
  const c = colors[color] || colors.amber;
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center',
      background: c.bg, color: c.fg, border: `1px solid ${c.border}`,
      borderRadius: 6, padding: '3px 10px',
      fontSize: 11, fontFamily: T.mono, fontWeight: 500, letterSpacing: '0.02em',
    }}>
      {children}
    </span>
  );
}

function Btn({ children, onClick, disabled, variant = 'ghost', fullWidth, type = 'button', style: extStyle }) {
  const base = {
    display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 7,
    padding: '9px 20px', borderRadius: 8, fontSize: 14, fontFamily: T.sans,
    fontWeight: 500, cursor: disabled ? 'not-allowed' : 'pointer',
    transition: 'opacity 0.15s', border: 'none',
    width: fullWidth ? '100%' : undefined, opacity: disabled ? 0.4 : 1,
    whiteSpace: 'nowrap', ...extStyle,
  };
  const variants = {
    primary: { background: T.accent,   color: '#0a0a0b', fontWeight: 600 },
    ghost:   { background: T.bg3,      color: T.textSec, border: `1px solid ${T.border}` },
    danger:  { background: T.redBg,    color: T.red,     border: `1px solid ${T.red}33`  },
  };
  return (
    <button
      type={type}
      disabled={disabled}
      onClick={disabled ? undefined : onClick}
      style={{ ...base, ...variants[variant] }}
      onMouseEnter={e => { if (!disabled) e.currentTarget.style.opacity = '0.8'; }}
      onMouseLeave={e => { e.currentTarget.style.opacity = disabled ? '0.4' : '1'; }}
    >
      {children}
    </button>
  );
}

function Card({ children, style }) {
  return (
    <div style={{
      background: T.bg2, border: `1px solid ${T.border}`,
      borderRadius: 14, overflow: 'hidden', ...style,
    }}>
      {children}
    </div>
  );
}

function CardHeader({ left, right }) {
  return (
    <div style={{
      padding: '16px 22px', borderBottom: `1px solid ${T.border}`,
      background: T.bg3, display: 'flex', alignItems: 'center',
      justifyContent: 'space-between', gap: 12, flexWrap: 'wrap',height: "100&"
    }}>
      <div>{left}</div>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>{right}</div>
    </div>
  );
}

function CardTitle({ title, sub }) {
  return (
    <>
      <div style={{ color: T.textPri, fontWeight: 600, fontSize: 14 }}>{title}</div>
      {sub && <div style={{ color: T.textTer, fontSize: 11, fontFamily: T.mono, marginTop: 2 }}>{sub}</div>}
    </>
  );
}

function FieldLabel({ children }) {
  return (
    <label style={{
      display: 'block', color: T.textTer, fontSize: 10,
      fontFamily: T.mono, letterSpacing: '0.1em',
      textTransform: 'uppercase', marginBottom: 6,
    }}>
      {children}
    </label>
  );
}

function Divider({ mx = 20 }) {
  return <div style={{ height: 1, background: T.border, margin: `0 ${mx}px` }} />;
}

function Spinner() {
  return (
    <div style={{
      width: 14, height: 14,
      border: `2px solid #0a0a0b44`,
      borderTopColor: '#0a0a0b',
      borderRadius: '50%',
      animation: 'spin 0.7s linear infinite',
    }} />
  );
}

// ─── Sidebar ──────────────────────────────────────────────────────────────────
const NAV_ITEMS = [
  { id: 'pipeline',   icon: '⬡', label: 'Pipeline'  },
  { id: 'chat',       icon: '◈', label: 'AI Chat'    },
  { id: 'transcript', icon: '≡', label: 'Transcript' },
];

function Sidebar({ activeTab, setActiveTab }) {
  return (
    <div style={{
      width: 196, minHeight: '100vh', background: T.bg1,
      borderRight: `1px solid ${T.border}`,
      display: 'flex', flexDirection: 'column', flexShrink: 0,
    }}>
      {/* Wordmark */}
      <div style={{ padding: '22px 18px 18px', borderBottom: `1px solid ${T.border}` }}>
        <div style={{ color: T.accent, fontFamily: T.mono, fontWeight: 500, fontSize: 13, letterSpacing: '0.12em' }}>
          RAG//SKOOL
        </div>
        <div style={{ color: T.textTer, fontSize: 10, fontFamily: T.mono, marginTop: 3 }}>
          v2 · transcript engine
        </div>
      </div>

      {/* Nav */}
      <nav style={{ padding: '14px 10px', flex: 1 }}>
        <div style={{ color: T.textTer, fontSize: 10, fontFamily: T.mono, letterSpacing: '0.1em', padding: '0 10px 8px' }}>
          WORKSPACE
        </div>
        {NAV_ITEMS.map(item => {
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              style={{
                display: 'flex', alignItems: 'center', gap: 10,
                width: '100%', padding: '8px 12px', marginBottom: 2,
                borderRadius: 8, border: 'none', cursor: 'pointer',
                background: active ? T.accentBg : 'transparent',
                color: active ? T.accent : T.textSec,
                fontFamily: T.sans, fontWeight: active ? 500 : 400,
                fontSize: 13, textAlign: 'left', transition: 'all 0.15s',
                borderLeft: active ? `2px solid ${T.accent}` : '2px solid transparent',
              }}
              onMouseEnter={e => { if (!active) e.currentTarget.style.color = T.textPri; }}
              onMouseLeave={e => { if (!active) e.currentTarget.style.color = T.textSec; }}
            >
              <span style={{ fontFamily: T.mono, fontSize: 14, opacity: active ? 1 : 0.45 }}>{item.icon}</span>
              {item.label}
            </button>
          );
        })}
      </nav>

      {/* Footer */}
      <div style={{ padding: '12px', borderTop: `1px solid ${T.border}` }}>
        <div style={{
          background: T.bg0, borderRadius: 8, padding: '9px 12px',
          border: `1px solid ${T.border}`,
        }}>
          <div style={{ color: T.textTer, fontSize: 10, fontFamily: T.mono, marginBottom: 2 }}>POWERED BY</div>
          <div style={{ color: T.accent, fontFamily: T.mono, fontSize: 12, fontWeight: 500 }}>Evolve Skool</div>
        </div>
      </div>
    </div>
  );
}

// ─── Header ───────────────────────────────────────────────────────────────────
function Header({ loading }) {
  return (
    <div style={{
      background: T.bg1, borderBottom: `1px solid ${T.border}`,
      padding: '13px 26px', display: 'flex', alignItems: 'center',
      justifyContent: 'space-between', flexShrink: 0,
    }}>
      <div>
        <div style={{ color: T.textPri, fontSize: 16, fontWeight: 600 }}>Evolve Skool RAG</div>
        <div style={{ color: T.textTer, fontSize: 11, fontFamily: T.mono, marginTop: 2 }}>
          semantic search · video intelligence
        </div>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        {loading && (
          <div style={{
            display: 'flex', alignItems: 'center', gap: 8,
            background: T.accentBg, border: `1px solid ${T.accentDim}`,
            borderRadius: 20, padding: '5px 14px',
          }}>
            <div style={{
              width: 7, height: 7, borderRadius: '50%',
              background: T.accent, animation: 'pulseDot 1.4s ease infinite',
            }} />
            <span style={{ color: T.accent, fontSize: 11, fontFamily: T.mono }}>processing</span>
          </div>
        )}
        <div style={{
          width: 32, height: 32, borderRadius: 8,
          background: T.accentBg, border: `1px solid ${T.accentDim}`,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          color: T.accent, fontFamily: T.mono, fontSize: 11, fontWeight: 500,
        }}>AI</div>
      </div>
    </div>
  );
}

// ─── Pipeline Panel ───────────────────────────────────────────────────────────
const PIPELINE_STEPS = [
  { icon: '🔐', label: 'Auth',       desc: 'Login to Skool'   },
  { icon: '📥', label: 'Extract',    desc: 'Pull page content' },
  { icon: '🎙',  label: 'Transcribe', desc: 'Audio → text'     },
  { icon: '🗄',  label: 'Index',      desc: 'Store in RAG'     },
];

function PipelinePanel({ loading, onRun }) {
  const [pageUrl,   setPageUrl]   = useState('');
  const [username,  setUsername]  = useState(process.env.REACT_APP_EMAIL || '');
  const [password,  setPassword]  = useState(process.env.REACT_APP_PASSWORD || '');
  const [loginUrl,  setLoginUrl]  = useState(process.env.REACT_APP_LOGIN_URL || 'https://www.skool.com/login');
  const [chunkSize, setChunkSize] = useState(1000);
  const [showAdv,   setShowAdv]   = useState(false);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!pageUrl.trim()) return;
    onRun({ page_url: pageUrl, username, password, login_url: loginUrl, chunk_size: chunkSize });
  };

  return (
    <div className="fade-up">
      <Card>
        <CardHeader
          left={<CardTitle title="Agent Pipeline" sub="extract · transcribe · embed" />}
          right={<Badge color="amber">skool.com</Badge>}
        />

        <form onSubmit={handleSubmit} style={{ padding: 22 }}>
          <FieldLabel>Page URL *</FieldLabel>
          <div style={{ display: 'flex', gap: 10 }}>
            <input
              value={pageUrl}
              onChange={e => setPageUrl(e.target.value)}
              placeholder="https://www.skool.com/ai-automation-society/classroom/..."
              disabled={loading}
              style={{ flex: 1 }}
            />
            <Btn type="submit" variant="primary" disabled={loading || !pageUrl.trim()}>
              {loading ? <><Spinner /> Running</> : '▶ Run'}
            </Btn>
          </div>

          {/* Advanced toggle */}
          <button
            type="button"
            onClick={() => setShowAdv(v => !v)}
            style={{
              marginTop: 13, background: 'none', border: 'none', cursor: 'pointer',
              color: T.textTer, fontSize: 11, fontFamily: T.mono,
              display: 'flex', alignItems: 'center', gap: 5,
            }}
          >
            <span style={{ display: 'inline-block', transform: showAdv ? 'rotate(90deg)' : 'none', transition: 'transform 0.15s' }}>›</span>
            advanced options
          </button>

          {showAdv && (
            <div style={{ marginTop: 14, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
              <div>
                <FieldLabel>Username</FieldLabel>
                <input value={username} onChange={e => setUsername(e.target.value)} placeholder="your@email.com" disabled={loading} />
              </div>
              <div>
                <FieldLabel>Password</FieldLabel>
                <input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="••••••••" disabled={loading} />
              </div>
              <div>
                <FieldLabel>Login URL</FieldLabel>
                <input value={loginUrl} onChange={e => setLoginUrl(e.target.value)} disabled={loading} />
              </div>
              <div>
                <FieldLabel>Chunk Size</FieldLabel>
                <input type="number" value={chunkSize} onChange={e => setChunkSize(Number(e.target.value))} disabled={loading} />
              </div>
            </div>
          )}
        </form>

        <Divider />

        {/* Steps */}
        <div style={{ padding: '16px 22px 22px', display: 'grid', gridTemplateColumns: 'repeat(4,1fr)', gap: 10 }}>
          {PIPELINE_STEPS.map((step, i) => (
            <div key={i} style={{
              background: T.bg0, border: `1px solid ${T.border}`,
              borderRadius: 8, padding: '11px 13px',
            }}>
              <div style={{ fontSize: 18, marginBottom: 5 }}>{step.icon}</div>
              <div style={{ color: T.textPri, fontSize: 12, fontWeight: 500 }}>{step.label}</div>
              <div style={{ color: T.textTer, fontSize: 10, fontFamily: T.mono, marginTop: 2 }}>{step.desc}</div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

// ─── Chat Panel ───────────────────────────────────────────────────────────────
const SUGGESTIONS = [
  'What topics are covered?',
  'Summarise the key points',
  'What are the action items?',
];

function ChatPanel({ loading, onQuery, chatHistory, question, setQuestion }) {
  const endRef = useRef(null);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [chatHistory, loading]);

  const send = () => { if (question.trim()) { onQuery(question.trim()); setQuestion(''); } };
  const onKey = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } };

  return (
    <Card style={{ display: 'flex', flexDirection: 'column', height: '100%'}}>
      <CardHeader
        left={<CardTitle title="AI Chat" sub="ask questions · semantic search" />}
        right={<Badge color="blue">RAG-powered</Badge>}
      />

      {/* Messages */}
      <div style={{ flex: 1, overflowY: 'auto', padding: 18, display: 'flex', flexDirection: 'column', gap: 12 }}>
        {chatHistory.length === 0 ? (
          <div style={{ margin: 'auto', textAlign: 'center', paddingTop: 32 }}>
            <div style={{ color: T.textTer, fontSize: 12, fontFamily: T.mono, marginBottom: 16 }}>
              — no messages yet —
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7, justifyContent: 'center' }}>
              {SUGGESTIONS.map((s, i) => (
                <button key={i} onClick={() => setQuestion(s)} style={{
                  background: T.bg3, border: `1px solid ${T.border}`,
                  borderRadius: 20, padding: '6px 14px', color: T.textSec,
                  fontSize: 12, cursor: 'pointer', fontFamily: T.sans,
                  transition: 'border-color 0.15s',
                }}
                  onMouseEnter={e => e.currentTarget.style.borderColor = T.accentDim}
                  onMouseLeave={e => e.currentTarget.style.borderColor = T.border}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          chatHistory.map((msg, i) => (
            <div key={i} className="fade-up" style={{
              display: 'flex', gap: 9, alignItems: 'flex-end',
              justifyContent: msg.role === 'user' ? 'flex-end' : 'flex-start',
            }}>
              {msg.role === 'bot' && (
                <div style={{
                  width: 26, height: 26, borderRadius: 6, flexShrink: 0,
                  background: T.bg3, border: `1px solid ${T.border}`,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  color: T.accent, fontFamily: T.mono, fontSize: 11,
                }}>◈</div>
              )}
              <div style={{
                maxWidth: '72%', padding: '10px 14px',
                borderRadius: msg.role === 'user' ? '11px 11px 3px 11px' : '11px 11px 11px 3px',
                background: msg.role === 'user' ? T.accentBg : T.bg3,
                border: `1px solid ${msg.role === 'user' ? T.accentDim : T.border}`,
                color: T.textPri, fontSize: 13, lineHeight: 1.65,
              }}>
                {msg.text}
              </div>
              {msg.role === 'user' && (
                <div style={{
                  width: 26, height: 26, borderRadius: 6, flexShrink: 0,
                  background: T.accentBg, border: `1px solid ${T.accentDim}`,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  color: T.accent, fontSize: 12,
                }}>↑</div>
              )}
            </div>
          ))
        )}

        {/* Typing indicator */}
        {loading && (
          <div className="fade-up" style={{ display: 'flex', gap: 9, alignItems: 'flex-end' }}>
            <div style={{
              width: 26, height: 26, borderRadius: 6,
              background: T.bg3, border: `1px solid ${T.border}`,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              color: T.accent, fontFamily: T.mono, fontSize: 11,
            }}>◈</div>
            <div style={{
              background: T.bg3, border: `1px solid ${T.border}`,
              borderRadius: '11px 11px 11px 3px', padding: '12px 16px',
              display: 'flex', gap: 5, alignItems: 'center',
            }}>
              {[0, 1, 2].map(d => (
                <div key={d} style={{
                  width: 6, height: 6, borderRadius: '50%', background: T.accent,
                  animation: `pulseDot 1.2s ease ${d * 0.2}s infinite`,
                }} />
              ))}
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {/* Input row */}
      <div style={{
        padding: '13px 16px', borderTop: `1px solid ${T.border}`,
        display: 'flex', gap: 10, alignItems: 'flex-end',
      }}>
        <textarea
          rows={2}
          value={question}
          onChange={e => setQuestion(e.target.value)}
          onKeyDown={onKey}
          placeholder="Ask a question… (Enter to send)"
          disabled={loading}
          style={{ flex: 1, resize: 'none' }}
        />
        <Btn
          onClick={send}
          disabled={loading || !question.trim()}
          variant={question.trim() ? 'primary' : 'ghost'}
        >
          Send ↗
        </Btn>
      </div>
    </Card>
  );
}

// ─── Transcript Panel ─────────────────────────────────────────────────────────
function TranscriptPanel({ transcript, chunks, docIds }) {
  const [copied, setCopied] = useState(false);

  const copy = () => {
    if (!transcript) return;
    navigator.clipboard.writeText(transcript);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const download = () => {
    if (!transcript) return;
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([transcript], { type: 'text/plain' }));
    a.download = 'transcript.txt';
    a.click();
  };

  return (
    <Card>
      <CardHeader
        left={<CardTitle title="Transcript Viewer" sub="extracted pipeline output" />}
        right={
          <div style={{ display: 'flex', gap: 7, alignItems: 'center', flexWrap: 'wrap' }}>
            {transcript && <Badge color="amber">{transcript.length.toLocaleString()} chars</Badge>}
            {chunks != null && <Badge color="blue">{chunks} chunks</Badge>}
            {docIds?.length > 0 && <Badge color="green">{docIds.length} doc IDs</Badge>}
            <Btn onClick={copy} disabled={!transcript} variant="ghost">{copied ? '✓ Copied' : '⎘ Copy'}</Btn>
            <Btn onClick={download} disabled={!transcript} variant="ghost">↓ Download</Btn>
          </div>
        }
      />

      {transcript ? (
        <>
          <textarea
            readOnly
            value={transcript}
            style={{
              width: '100%', minHeight: 460, padding: 22, resize: 'vertical',
              border: 'none', borderRadius: 0,
              fontFamily: T.mono, fontSize: 13, lineHeight: 1.8,
              color: '#c9d1d9', background: T.bg0,
            }}
          />
          <div style={{
            background: T.greenBg, borderTop: `1px solid ${T.green}22`,
            padding: '9px 20px', display: 'flex', alignItems: 'center', gap: 8,
          }}>
            <span style={{ color: T.green, fontFamily: T.mono, fontSize: 11 }}>✓ stored in ChromaDB</span>
            <span style={{ color: T.textTer, fontSize: 11, fontFamily: T.mono }}>· switch to AI Chat to query</span>
          </div>
        </>
      ) : (
        <div style={{ padding: '72px 24px', textAlign: 'center' }}>
          <div style={{ color: T.border, fontFamily: T.mono, fontSize: 42, marginBottom: 14 }}>∅</div>
          <div style={{ color: T.textSec, fontSize: 14, fontWeight: 500, marginBottom: 6 }}>No transcript yet</div>
          <div style={{ color: T.textTer, fontSize: 12, fontFamily: T.mono }}>run the pipeline first</div>
        </div>
      )}
    </Card>
  );
}

// ─── Dashboard Root ───────────────────────────────────────────────────────────
export default function Dashboard() {
  const [activeTab, setActiveTab]                 = useState('chat');
  const [loading, setLoading]                     = useState(false);
  const [question, setQuestion]                   = useState('');
  const [chatHistory, setChatHistory]             = useState([]);
  const [pipelineTranscript, setPipelineTranscript] = useState('');
  const [pipelineChunks, setPipelineChunks]       = useState(null);
  const [pipelineDocIds, setPipelineDocIds]       = useState([]);
  const [stats, setStats]                         = useState({ docs: 0, chunks: 0, queries: 0 });

  const handleRunPipeline = async ({ page_url, username, password, login_url, chunk_size }) => {
    setLoading(true);
    try {
      const startResp = await fetch(`${BACKEND}/run-agent-pipeline`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ page_url, username, password, login_url, chunk_size }),
      });
      const { job_id } = await startResp.json();

      const result = await new Promise((resolve, reject) => {
        const interval = setInterval(async () => {
          try {
            const res = await fetch(`${BACKEND}/pipeline-status/${job_id}`);
            const data = await res.json();
            if (data.status === 'done') { clearInterval(interval); resolve(data); }
            else if (data.status === 'error') { clearInterval(interval); reject(new Error(data.error)); }
          } catch (e) { clearInterval(interval); reject(e); }
        }, 3000);
      });

      const data = result.result || result;
      if (data.full_text)  setPipelineTranscript(data.full_text);
      if (data.chunks != null) setPipelineChunks(data.chunks);
      if (data.doc_ids)    setPipelineDocIds(data.doc_ids);
      setStats(prev => ({ ...prev, docs: prev.docs + 1, chunks: prev.chunks + (data.chunks || 0) }));
    } catch (e) {
      alert('Pipeline failed: ' + (e.message || 'Unknown error'));
    }
    setLoading(false);
  };

  const handleQuery = async (q) => {
    if (!q) return;
    setLoading(true);
    setChatHistory(prev => [...prev, { role: 'user', text: q }]);
    try {
      const res  = await fetch(`${BACKEND}/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q }),
      });
      const data = await res.json();
      setChatHistory(prev => [...prev, { role: 'bot', text: data.answer }]);
      setStats(prev => ({ ...prev, queries: prev.queries + 1 }));
    } catch {
      setChatHistory(prev => [...prev, { role: 'bot', text: 'Error retrieving answer.' }]);
    }
    setLoading(false);
  };

  return (
    <>
      <GlobalStyles />
      <div style={{ display: 'flex', minHeight: '100vh', background: T.bg1, fontFamily: T.sans }}>
        <Sidebar activeTab={activeTab} setActiveTab={setActiveTab} />
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: '100vh', overflow: 'hidden' }}>
          <Header loading={loading} />
          <div style={{ flex: 1, padding: 22, overflowY: 'auto', background: T.bg0 }}>
            {activeTab === 'pipeline'   && <PipelinePanel   loading={loading} onRun={handleRunPipeline} />}
            {activeTab === 'chat'       && <ChatPanel        loading={loading} onQuery={handleQuery} chatHistory={chatHistory} question={question} setQuestion={setQuestion} />}
            {activeTab === 'transcript' && <TranscriptPanel  transcript={pipelineTranscript} chunks={pipelineChunks} docIds={pipelineDocIds} />}
          </div>
        </div>
      </div>
    </>
  );
}