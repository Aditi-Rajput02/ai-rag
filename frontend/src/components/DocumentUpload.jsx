import React from 'react';

function DocumentUpload({ onUpload, onTranscribeSkoolPage, onRunAgentPipeline, loading, transcript, pipelineTranscript, pipelineSources, pipelinePageHtml }) {
  const [activeTab, setActiveTab] = React.useState('public');
  const [url, setUrl] = React.useState('');
  const [file, setFile] = React.useState(null);
  const [skoolPageUrl, setSkoolPageUrl] = React.useState('');
  const [skoolUsername, setSkoolUsername] = React.useState('');
  const [skoolPassword, setSkoolPassword] = React.useState('');
  const [showSkoolPwd, setShowSkoolPwd] = React.useState(false);
  const [agentPageUrl, setAgentPageUrl] = React.useState('');
  const [agentUsername, setAgentUsername] = React.useState('');
  const [agentPassword, setAgentPassword] = React.useState('');
  const [agentLoginUrl, setAgentLoginUrl] = React.useState('https://www.skool.com/login');
  const [showAgentPwd, setShowAgentPwd] = React.useState(false);
  const [agentChunkSize, setAgentChunkSize] = React.useState(1000);

  const handlePublicSubmit = (e) => {
    e.preventDefault();
    if (!url) { alert('Please enter a URL'); return; }
    onUpload({ url, file: null });
  };

  const handleFileSubmit = (e) => {
    e.preventDefault();
    if (!file) { alert('Please choose a file'); return; }
    onUpload({ url: '', file });
  };

  const handleSkoolPageSubmit = (e) => {
    e.preventDefault();
    if (!skoolPageUrl || !skoolUsername || !skoolPassword) {
      alert('Please fill in the Skool page URL, email, and password');
      return;
    }
    onTranscribeSkoolPage({ page_url: skoolPageUrl, username: skoolUsername, password: skoolPassword });
  };

  const handleAgentPipelineSubmit = (e) => {
    e.preventDefault();
    if (!agentPageUrl) { alert('Please enter the page URL'); return; }
    onRunAgentPipeline({
      page_url: agentPageUrl,
      username: agentUsername,
      password: agentPassword,
      login_url: agentLoginUrl,
      chunk_size: agentChunkSize,
    });
  };

  const tabBar = { display: 'flex', gap: '8px', marginBottom: '16px', flexWrap: 'wrap' };
  const tabBtn = (active) => ({
    padding: '6px 14px', borderRadius: '6px',
    border: active ? '2px solid #4f46e5' : '2px solid #d1d5db',
    background: active ? '#4f46e5' : '#fff',
    color: active ? '#fff' : '#374151',
    cursor: 'pointer', fontWeight: active ? 600 : 400, fontSize: '13px',
  });
  const fieldStyle = { display: 'flex', flexDirection: 'column', gap: '4px', marginBottom: '12px' };
  const inputStyle = { padding: '8px 10px', borderRadius: '6px', border: '1px solid #d1d5db', fontSize: '14px', width: '100%', boxSizing: 'border-box' };
  const labelStyle = { fontSize: '13px', fontWeight: 600, color: '#374151' };
  const hintStyle = { fontSize: '11px', color: '#6b7280', marginTop: '2px' };
  const submitBtn = { padding: '9px 20px', background: loading ? '#9ca3af' : '#4f46e5', color: '#fff', border: 'none', borderRadius: '6px', cursor: loading ? 'not-allowed' : 'pointer', fontWeight: 600, fontSize: '14px', marginTop: '4px' };

  return (
    <div style={{ fontFamily: 'sans-serif' }}>
      <div style={tabBar}>
        <button style={tabBtn(activeTab === 'public')} onClick={() => setActiveTab('public')}>🌐 Public URL</button>
        <button style={tabBtn(activeTab === 'file')} onClick={() => setActiveTab('file')}>📄 Upload File</button>
        <button style={tabBtn(activeTab === 'skool')} onClick={() => setActiveTab('skool')}>🎓 Skool Video</button>
        <button style={tabBtn(activeTab === 'agent')} onClick={() => setActiveTab('agent')}>🤖 Agent Pipeline</button>
      </div>

      {activeTab === 'public' && (
        <form onSubmit={handlePublicSubmit}>
          <div style={fieldStyle}>
            <label style={labelStyle}>Website URL</label>
            <input style={inputStyle} type="text" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com/public-page" disabled={loading} />
          </div>
          <button style={submitBtn} type="submit" disabled={loading}>{loading ? 'Scraping…' : 'Scrape & Add to RAG'}</button>
        </form>
      )}

      {activeTab === 'file' && (
        <div>
          <form onSubmit={handleFileSubmit}>
            <div style={fieldStyle}>
              <label style={labelStyle}>Select Document or Video</label>
              <input style={{ ...inputStyle, padding: '6px' }} type="file" accept=".pdf,.docx,.mp4,.mov,.avi,.mkv" onChange={(e) => setFile(e.target.files[0])} disabled={loading} />
              <span style={hintStyle}>Supported: PDF, DOCX, MP4, MOV, AVI, MKV — Videos will be transcribed to text via Whisper</span>
            </div>
            <button style={submitBtn} type="submit" disabled={loading}>{loading ? '🎙️ Transcribing video…' : 'Upload & Add to RAG'}</button>
          </form>

          {transcript && (
            <div style={{ marginTop: '16px', border: '1px solid #d1d5db', borderRadius: '8px', overflow: 'hidden' }}>
              <div style={{ background: '#f0fdf4', borderBottom: '1px solid #bbf7d0', padding: '8px 14px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontWeight: 600, fontSize: '13px', color: '#166534' }}>✅ Video Transcript ({transcript.length.toLocaleString()} characters)</span>
                <button
                  onClick={() => { navigator.clipboard.writeText(transcript); }}
                  style={{ background: 'none', border: '1px solid #16a34a', borderRadius: '4px', padding: '3px 10px', fontSize: '12px', color: '#16a34a', cursor: 'pointer' }}
                >
                  Copy
                </button>
              </div>
              <textarea
                readOnly
                value={transcript}
                style={{
                  width: '100%', boxSizing: 'border-box',
                  height: '220px', padding: '12px',
                  fontSize: '13px', lineHeight: '1.6',
                  border: 'none', resize: 'vertical',
                  fontFamily: 'inherit', color: '#1f2937',
                  background: '#fff',
                }}
              />
            </div>
          )}
        </div>
      )}

      {activeTab === 'skool' && (
        <form onSubmit={handleSkoolPageSubmit}>
          <div style={{ background: '#f0fdf4', border: '1px solid #bbf7d0', borderRadius: '6px', padding: '10px 14px', fontSize: '12px', color: '#166534', marginBottom: '12px' }}>
            <strong>🎓 Skool Video Transcription</strong><br /><br />
            A headless Chrome browser will log in, navigate to the classroom page, intercept the real Mux stream URL, and transcribe the video + any Loom embeds.<br /><br />
            <strong>⏱️ Note:</strong> Takes 30–120 seconds. Credentials are never stored.
          </div>
          <div style={fieldStyle}>
            <label style={labelStyle}>Skool Classroom Page URL <span style={{ color: 'red' }}>*</span></label>
            <input style={inputStyle} type="text" value={skoolPageUrl} onChange={(e) => setSkoolPageUrl(e.target.value)} placeholder="https://www.skool.com/ai-automation-society/classroom/3d31807e?md=..." disabled={loading} />
            <span style={hintStyle}>The full URL of the Skool classroom lesson page.</span>
          </div>
          <div style={fieldStyle}>
            <label style={labelStyle}>Skool Email <span style={{ color: 'red' }}>*</span></label>
            <input style={inputStyle} type="email" value={skoolUsername} onChange={(e) => setSkoolUsername(e.target.value)} placeholder="you@example.com" disabled={loading} autoComplete="username" />
          </div>
          <div style={fieldStyle}>
            <label style={labelStyle}>Skool Password <span style={{ color: 'red' }}>*</span></label>
            <div style={{ position: 'relative' }}>
              <input style={{ ...inputStyle, paddingRight: '70px' }} type={showSkoolPwd ? 'text' : 'password'} value={skoolPassword} onChange={(e) => setSkoolPassword(e.target.value)} placeholder="••••••••" disabled={loading} autoComplete="current-password" />
              <button type="button" onClick={() => setShowSkoolPwd(!showSkoolPwd)} style={{ position: 'absolute', right: '8px', top: '50%', transform: 'translateY(-50%)', background: 'none', border: 'none', cursor: 'pointer', fontSize: '12px', color: '#6b7280' }}>{showSkoolPwd ? 'Hide' : 'Show'}</button>
            </div>
          </div>
          <button style={{ ...submitBtn, background: loading ? '#9ca3af' : '#059669' }} type="submit" disabled={loading}>{loading ? '🎓 Logging in & Transcribing…' : '🎓 Login to Skool & Transcribe Video'}</button>
        </form>
      )}

      {activeTab === 'agent' && (
        <div>
          <form onSubmit={handleAgentPipelineSubmit}>
            <div style={{ background: '#faf5ff', border: '1px solid #d8b4fe', borderRadius: '6px', padding: '10px 14px', fontSize: '12px', color: '#6b21a8', marginBottom: '12px' }}>
              <strong>🤖 Full Agentic AI Pipeline</strong><br /><br />
              Complete end-to-end pipeline:
              <ol style={{ margin: '6px 0 0 16px', padding: 0 }}>
                <li><strong>Playwright</strong> → renders the JS-heavy page in a real browser</li>
                <li><strong>Network interception</strong> → captures the real Mux/HLS stream URL</li>
                <li><strong>yt-dlp</strong> → downloads the audio track</li>
                <li><strong>OpenAI Whisper</strong> → transcribes audio to text</li>
                <li><strong>LangChain</strong> → splits transcript into overlapping chunks</li>
                <li><strong>ChromaDB</strong> → stores chunks with embeddings for RAG</li>
              </ol>
              <br />
              <strong>✅ Best for:</strong> Skool, Loom, YouTube, Vimeo, any JS-rendered video page<br />
              <strong>⏱️ Time:</strong> 1–5 minutes depending on video length<br />
              <strong>🔒 Privacy:</strong> Credentials used only for this request, never stored
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>Page URL <span style={{ color: 'red' }}>*</span></label>
              <input style={inputStyle} type="text" value={agentPageUrl} onChange={(e) => setAgentPageUrl(e.target.value)} placeholder="https://www.skool.com/ai-automation-society/classroom/3d31807e?md=..." disabled={loading} />
              <span style={hintStyle}>The full URL of the page containing the video.</span>
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>Login URL <span style={{ color: '#9ca3af' }}>(optional — for private pages)</span></label>
              <input style={inputStyle} type="text" value={agentLoginUrl} onChange={(e) => setAgentLoginUrl(e.target.value)} placeholder="https://www.skool.com/login" disabled={loading} />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
              <div style={fieldStyle}>
                <label style={labelStyle}>Email / Username <span style={{ color: '#9ca3af' }}>(optional)</span></label>
                <input style={inputStyle} type="email" value={agentUsername} onChange={(e) => setAgentUsername(e.target.value)} placeholder="you@example.com" disabled={loading} autoComplete="username" />
              </div>
              <div style={fieldStyle}>
                <label style={labelStyle}>Password <span style={{ color: '#9ca3af' }}>(optional)</span></label>
                <div style={{ position: 'relative' }}>
                  <input style={{ ...inputStyle, paddingRight: '70px' }} type={showAgentPwd ? 'text' : 'password'} value={agentPassword} onChange={(e) => setAgentPassword(e.target.value)} placeholder="••••••••" disabled={loading} autoComplete="current-password" />
                  <button type="button" onClick={() => setShowAgentPwd(!showAgentPwd)} style={{ position: 'absolute', right: '8px', top: '50%', transform: 'translateY(-50%)', background: 'none', border: 'none', cursor: 'pointer', fontSize: '12px', color: '#6b7280' }}>{showAgentPwd ? 'Hide' : 'Show'}</button>
                </div>
              </div>
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>Chunk Size <span style={{ color: '#9ca3af' }}>(characters per RAG chunk)</span></label>
              <input style={{ ...inputStyle, width: '120px' }} type="number" min="200" max="4000" step="100" value={agentChunkSize} onChange={(e) => setAgentChunkSize(Number(e.target.value))} disabled={loading} />
              <span style={hintStyle}>Smaller = more precise retrieval. Larger = more context. Default: 1000.</span>
            </div>

            <button style={{ ...submitBtn, background: loading ? '#9ca3af' : '#7c3aed', fontSize: '15px', padding: '11px 24px' }} type="submit" disabled={loading}>
              {loading ? '🤖 Running Pipeline…' : '🤖 Run Full Agent Pipeline'}
            </button>
          </form>

          {pipelineSources && pipelineSources.length > 0 && (
            <div style={{ marginTop: '16px', border: '1px solid #e0e7ff', borderRadius: '8px', overflow: 'hidden' }}>
              <div style={{ background: '#eef2ff', borderBottom: '1px solid #c7d2fe', padding: '8px 14px' }}>
                <span style={{ fontWeight: 600, fontSize: '13px', color: '#3730a3' }}>🔗 URLs Found ({pipelineSources.length})</span>
              </div>
              <ul style={{ margin: 0, padding: '10px 14px 10px 30px', background: '#fff', listStyle: 'disc' }}>
                {pipelineSources.map((src, i) => (
                  <li key={i} style={{ marginBottom: '6px', fontSize: '12px', wordBreak: 'break-all' }}>
                    <span style={{ display: 'inline-block', background: '#e0e7ff', color: '#3730a3', borderRadius: '4px', padding: '1px 6px', fontSize: '11px', fontWeight: 600, marginRight: '6px', textTransform: 'uppercase' }}>{src.type}</span>
                    <a href={src.url} target="_blank" rel="noopener noreferrer" style={{ color: '#4f46e5', textDecoration: 'none' }}>{src.url}</a>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {pipelineTranscript && (
            <div style={{ marginTop: '16px', border: '1px solid #d8b4fe', borderRadius: '8px', overflow: 'hidden' }}>
              <div style={{ background: '#faf5ff', borderBottom: '1px solid #d8b4fe', padding: '8px 14px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontWeight: 600, fontSize: '13px', color: '#6b21a8' }}>✅ Pipeline Transcript ({pipelineTranscript.length.toLocaleString()} characters) — Stored in RAG</span>
                <button
                  onClick={() => { navigator.clipboard.writeText(pipelineTranscript); }}
                  style={{ background: 'none', border: '1px solid #7c3aed', borderRadius: '4px', padding: '3px 10px', fontSize: '12px', color: '#7c3aed', cursor: 'pointer' }}
                >
                  Copy
                </button>
              </div>
              <textarea
                readOnly
                value={pipelineTranscript}
                style={{
                  width: '100%', boxSizing: 'border-box',
                  height: '220px', padding: '12px',
                  fontSize: '13px', lineHeight: '1.6',
                  border: 'none', resize: 'vertical',
                  fontFamily: 'inherit', color: '#1f2937',
                  background: '#fff',
                }}
              />
            </div>
          )}

          {pipelinePageHtml && <PageHtmlViewer html={pipelinePageHtml} />}
        </div>
      )}
    </div>
  );
}

function PageHtmlViewer({ html }) {
  const [open, setOpen] = React.useState(false);
  const [view, setView] = React.useState('raw'); // 'raw' | 'preview'

  return (
    <div style={{ marginTop: '16px', border: '1px solid #e5e7eb', borderRadius: '8px', overflow: 'hidden' }}>
      {/* Header / toggle */}
      <div
        style={{ background: '#f9fafb', borderBottom: open ? '1px solid #e5e7eb' : 'none', padding: '8px 14px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: 'pointer', userSelect: 'none' }}
        onClick={() => setOpen(o => !o)}
      >
        <span style={{ fontWeight: 600, fontSize: '13px', color: '#374151' }}>
          🌐 Rendered Page HTML ({(html.length / 1024).toFixed(1)} KB) {open ? '▲' : '▼'}
        </span>
        <div style={{ display: 'flex', gap: '8px' }} onClick={e => e.stopPropagation()}>
          {open && (
            <>
              <button
                onClick={() => setView(v => v === 'raw' ? 'preview' : 'raw')}
                style={{ background: '#4f46e5', color: '#fff', border: 'none', borderRadius: '4px', padding: '3px 10px', fontSize: '12px', cursor: 'pointer' }}
              >
                {view === 'raw' ? '👁 Preview' : '📄 Raw HTML'}
              </button>
              <button
                onClick={() => navigator.clipboard.writeText(html)}
                style={{ background: 'none', border: '1px solid #6b7280', borderRadius: '4px', padding: '3px 10px', fontSize: '12px', color: '#374151', cursor: 'pointer' }}
              >
                Copy
              </button>
              <button
                onClick={() => {
                  const blob = new Blob([html], { type: 'text/html' });
                  const a = document.createElement('a');
                  a.href = URL.createObjectURL(blob);
                  a.download = 'page.html';
                  a.click();
                }}
                style={{ background: 'none', border: '1px solid #6b7280', borderRadius: '4px', padding: '3px 10px', fontSize: '12px', color: '#374151', cursor: 'pointer' }}
              >
                ⬇ Download
              </button>
            </>
          )}
        </div>
      </div>

      {open && (
        view === 'raw' ? (
          <textarea
            readOnly
            value={html}
            style={{
              width: '100%', boxSizing: 'border-box',
              height: '320px', padding: '12px',
              fontSize: '12px', lineHeight: '1.5',
              border: 'none', resize: 'vertical',
              fontFamily: 'monospace', color: '#1f2937',
              background: '#fff',
            }}
          />
        ) : (
          <iframe
            srcDoc={html}
            sandbox="allow-same-origin"
            style={{ width: '100%', height: '400px', border: 'none', background: '#fff' }}
            title="Page Preview"
          />
        )
      )}
    </div>
  );
}

export default DocumentUpload;
