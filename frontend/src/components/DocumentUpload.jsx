import React from 'react';

function DocumentUpload({ onUpload, onTranscribeSkoolPage, onRunAgentPipeline, onExtractHtml, loading, transcript, pipelineTranscript, pipelineSources, pipelinePageHtml, pipelineChunks, pipelineDocIds, extractedHtml, extractHtmlStats, htmlVideoUrls, muxVideo }) {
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
  // HTML Extractor tab state
  const [htmlPageUrl, setHtmlPageUrl] = React.useState('');
  const [htmlUsername, setHtmlUsername] = React.useState('');
  const [htmlPassword, setHtmlPassword] = React.useState('');
  const [htmlLoginUrl, setHtmlLoginUrl] = React.useState('');
  const [showHtmlPwd, setShowHtmlPwd] = React.useState(false);
  const [htmlView, setHtmlView] = React.useState('html'); // 'html' | 'preview'
  // Track the last submitted URL so we can key panels to it (forces re-render on URL change)
  const [lastExtractedUrl, setLastExtractedUrl] = React.useState('');

  const handleExtractHtmlSubmit = (e) => {
    e.preventDefault();
    if (!htmlPageUrl) { alert('Please enter a page URL'); return; }
    // Track the URL being extracted so panels re-mount when URL changes
    setLastExtractedUrl(htmlPageUrl);
    onExtractHtml({ page_url: htmlPageUrl, username: htmlUsername, password: htmlPassword, login_url: htmlLoginUrl });
  };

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
        <button style={tabBtn(activeTab === 'htmlextract')} onClick={() => setActiveTab('htmlextract')}>🖥️ HTML Extractor</button>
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
            <VideoUrlsPanel sources={pipelineSources} />
          )}

          {pipelineTranscript && (
            <PipelineTranscriptPanel
              transcript={pipelineTranscript}
              chunks={pipelineChunks}
              docIds={pipelineDocIds}
            />
          )}

          {pipelinePageHtml && <PageHtmlViewer html={pipelinePageHtml} />}
        </div>
      )}

      {activeTab === 'htmlextract' && (
        <div>
          <form onSubmit={handleExtractHtmlSubmit}>
            <div style={{ background: '#fff7ed', border: '1px solid #fed7aa', borderRadius: '6px', padding: '10px 14px', fontSize: '12px', color: '#9a3412', marginBottom: '12px' }}>
              <strong>🖥️ HTML Extractor</strong><br /><br />
              Renders any page in a real browser (Playwright), then returns the full rendered HTML with all inline &lt;style&gt; blocks intact.<br /><br />
              <strong>✅ Works on:</strong> Any public or private (login-protected) page<br />
              <strong>⏱️ Time:</strong> 10–30 seconds
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>Page URL <span style={{ color: 'red' }}>*</span></label>
              <input style={inputStyle} type="text" value={htmlPageUrl} onChange={(e) => setHtmlPageUrl(e.target.value)} placeholder="https://example.com/page" disabled={loading} />
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>Login URL <span style={{ color: '#9ca3af' }}>(optional)</span></label>
              <input style={inputStyle} type="text" value={htmlLoginUrl} onChange={(e) => setHtmlLoginUrl(e.target.value)} placeholder="https://example.com/login" disabled={loading} />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
              <div style={fieldStyle}>
                <label style={labelStyle}>Email / Username <span style={{ color: '#9ca3af' }}>(optional)</span></label>
                <input style={inputStyle} type="text" value={htmlUsername} onChange={(e) => setHtmlUsername(e.target.value)} placeholder="you@example.com" disabled={loading} autoComplete="username" />
              </div>
              <div style={fieldStyle}>
                <label style={labelStyle}>Password <span style={{ color: '#9ca3af' }}>(optional)</span></label>
                <div style={{ position: 'relative' }}>
                  <input style={{ ...inputStyle, paddingRight: '70px' }} type={showHtmlPwd ? 'text' : 'password'} value={htmlPassword} onChange={(e) => setHtmlPassword(e.target.value)} placeholder="••••••••" disabled={loading} autoComplete="current-password" />
                  <button type="button" onClick={() => setShowHtmlPwd(!showHtmlPwd)} style={{ position: 'absolute', right: '8px', top: '50%', transform: 'translateY(-50%)', background: 'none', border: 'none', cursor: 'pointer', fontSize: '12px', color: '#6b7280' }}>{showHtmlPwd ? 'Hide' : 'Show'}</button>
                </div>
              </div>
            </div>

            <button style={{ ...submitBtn, background: loading ? '#9ca3af' : '#ea580c', fontSize: '15px', padding: '11px 24px' }} type="submit" disabled={loading}>
              {loading ? '🖥️ Extracting…' : '🖥️ Extract HTML'}
            </button>
          </form>

          {/* Loading spinner — shown while extraction is in progress */}
          {loading && lastExtractedUrl && !extractHtmlStats && (
            <div style={{ marginTop: '14px', padding: '14px', background: '#fff7ed', border: '1px solid #fed7aa', borderRadius: '8px', fontSize: '13px', color: '#9a3412', display: 'flex', alignItems: 'center', gap: '10px' }}>
              <span style={{ fontSize: '20px', animation: 'spin 1s linear infinite', display: 'inline-block' }}>⏳</span>
              <span>Extracting HTML from <strong style={{ wordBreak: 'break-all' }}>{lastExtractedUrl}</strong>…</span>
            </div>
          )}

          {extractHtmlStats && (
            <div style={{ marginTop: '14px', padding: '10px 14px', background: '#fff7ed', border: '1px solid #fed7aa', borderRadius: '8px', fontSize: '13px', color: '#9a3412' }}>
              ✅ Extraction complete for <strong style={{ wordBreak: 'break-all' }}>{lastExtractedUrl}</strong> —&nbsp;
              <strong>HTML:</strong> {extractHtmlStats.htmlSizeKb} KB &nbsp;|&nbsp;
              <strong>Inline style blocks:</strong> {extractHtmlStats.inlineCssCount}
            </div>
          )}

          {/* Mux Video Panel — key forces full re-mount when URL changes */}
          {muxVideo && <MuxVideoPanel key={`mux-${lastExtractedUrl}`} mux={muxVideo} />}

          {/* Video URLs found in the extracted HTML — key forces full re-mount when URL changes */}
          {htmlVideoUrls && htmlVideoUrls.length > 0 && (
            <VideoUrlsPanel key={`videos-${lastExtractedUrl}`} sources={htmlVideoUrls} />
          )}

          {/* Show "no videos" notice only after extraction is done and no URLs found */}
          {extractHtmlStats && !muxVideo && (!htmlVideoUrls || htmlVideoUrls.length === 0) && (
            <div style={{ marginTop: '12px', padding: '10px 14px', background: '#f9fafb', border: '1px solid #e5e7eb', borderRadius: '8px', fontSize: '13px', color: '#6b7280', textAlign: 'center' }}>
              ⚠️ No video URLs were detected in the extracted HTML.
            </div>
          )}

          {extractedHtml && (
            <div style={{ marginTop: '14px' }}>
              <div style={{ display: 'flex', gap: '8px', marginBottom: '10px' }}>
                {['html', 'preview'].map((v) => (
                  <button key={v} onClick={() => setHtmlView(v)} style={{ padding: '5px 14px', borderRadius: '6px', border: htmlView === v ? '2px solid #ea580c' : '2px solid #d1d5db', background: htmlView === v ? '#ea580c' : '#fff', color: htmlView === v ? '#fff' : '#374151', cursor: 'pointer', fontWeight: htmlView === v ? 600 : 400, fontSize: '13px' }}>
                    {v === 'html' ? '📄 HTML' : '👁 Preview'}
                  </button>
                ))}
                <button onClick={() => { const b = new Blob([extractedHtml], { type: 'text/html' }); const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = 'page.html'; a.click(); }} style={{ marginLeft: 'auto', padding: '5px 12px', borderRadius: '6px', border: '1px solid #6b7280', background: '#fff', fontSize: '12px', cursor: 'pointer', color: '#374151' }}>⬇ Download</button>
                <button onClick={() => navigator.clipboard.writeText(extractedHtml)} style={{ padding: '5px 12px', borderRadius: '6px', border: '1px solid #6b7280', background: '#fff', fontSize: '12px', cursor: 'pointer', color: '#374151' }}>Copy</button>
              </div>
              {htmlView === 'html' && (
                <textarea readOnly value={extractedHtml} style={{ width: '100%', boxSizing: 'border-box', height: '360px', padding: '12px', fontSize: '12px', lineHeight: '1.5', border: '1px solid #d1d5db', borderRadius: '6px', resize: 'vertical', fontFamily: 'monospace', color: '#1f2937', background: '#fff' }} />
              )}
              {htmlView === 'preview' && (
                <iframe srcDoc={extractedHtml} sandbox="allow-same-origin" style={{ width: '100%', height: '480px', border: '1px solid #d1d5db', borderRadius: '6px', background: '#fff' }} title="HTML Preview" />
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Type metadata for video source badges ────────────────────────────────────
const TYPE_META = {
  hls:        { icon: '🎬', label: 'HLS',        color: '#1d4ed8', bg: '#dbeafe' },
  'mux-hls':  { icon: '🎬', label: 'Mux HLS',    color: '#92400e', bg: '#fef3c7' },
  loom:       { icon: '🎥', label: 'Loom',       color: '#7c3aed', bg: '#ede9fe' },
  youtube:    { icon: '▶️',  label: 'YouTube',    color: '#b91c1c', bg: '#fee2e2' },
  vimeo:      { icon: '🎞️', label: 'Vimeo',      color: '#0369a1', bg: '#e0f2fe' },
  mp4:        { icon: '📹', label: 'MP4',        color: '#065f46', bg: '#d1fae5' },
  generic:    { icon: '🔗', label: 'Video',      color: '#92400e', bg: '#fef3c7' },
  storyboard: { icon: '🗂️', label: 'Storyboard', color: '#6d28d9', bg: '#ede9fe' },
  subtitle:   { icon: '📝', label: 'Subtitle',   color: '#374151', bg: '#f3f4f6' },
};

function VideoUrlsPanel({ sources }) {
  const [copied, setCopied] = React.useState(null);

  const copyUrl = (url, idx) => {
    navigator.clipboard.writeText(url);
    setCopied(idx);
    setTimeout(() => setCopied(null), 1500);
  };

  // Separate video sources from subtitles
  const videoSources = sources.filter(s => s.type !== 'subtitle');
  const subtitleSources = sources.filter(s => s.type === 'subtitle');

  return (
    <div style={{ marginTop: '16px', border: '1px solid #c7d2fe', borderRadius: '8px', overflow: 'hidden' }}>
      {/* Header */}
      <div style={{ background: '#eef2ff', borderBottom: '1px solid #c7d2fe', padding: '10px 14px', display: 'flex', alignItems: 'center', gap: '8px' }}>
        <span style={{ fontWeight: 700, fontSize: '14px', color: '#3730a3' }}>
          🔗 Extracted Video URLs
        </span>
        <span style={{ background: '#4f46e5', color: '#fff', borderRadius: '12px', padding: '1px 8px', fontSize: '12px', fontWeight: 600 }}>
          {videoSources.length} video{videoSources.length !== 1 ? 's' : ''}
        </span>
        {subtitleSources.length > 0 && (
          <span style={{ background: '#6b7280', color: '#fff', borderRadius: '12px', padding: '1px 8px', fontSize: '12px', fontWeight: 600 }}>
            {subtitleSources.length} subtitle{subtitleSources.length !== 1 ? 's' : ''}
          </span>
        )}
      </div>

      {/* Video sources */}
      {videoSources.length === 0 ? (
        <div style={{ padding: '14px', background: '#fff', fontSize: '13px', color: '#6b7280', textAlign: 'center' }}>
          ⚠️ No video URLs were detected on this page.
        </div>
      ) : (
        <div style={{ background: '#fff' }}>
          {videoSources.map((src, i) => {
            const meta = TYPE_META[src.type] || TYPE_META.generic;
            return (
              <div key={i} style={{
                padding: '10px 14px',
                borderBottom: i < videoSources.length - 1 ? '1px solid #f3f4f6' : 'none',
                display: 'flex', alignItems: 'flex-start', gap: '10px',
              }}>
                {/* Type badge */}
                <span style={{
                  display: 'inline-flex', alignItems: 'center', gap: '4px',
                  background: meta.bg, color: meta.color,
                  borderRadius: '5px', padding: '3px 8px',
                  fontSize: '11px', fontWeight: 700,
                  whiteSpace: 'nowrap', flexShrink: 0,
                  minWidth: '70px', justifyContent: 'center',
                }}>
                  {meta.icon} {meta.label}
                </span>

                {/* URL */}
                <div style={{ flex: 1, minWidth: 0 }}>
                  <a
                    href={src.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{
                      color: '#4f46e5', fontSize: '12px',
                      wordBreak: 'break-all', textDecoration: 'none',
                      lineHeight: '1.5',
                    }}
                    title={src.url}
                  >
                    {src.url}
                  </a>
                </div>

                {/* Copy button */}
                <button
                  onClick={() => copyUrl(src.url, i)}
                  style={{
                    flexShrink: 0,
                    background: copied === i ? '#16a34a' : '#f3f4f6',
                    color: copied === i ? '#fff' : '#374151',
                    border: 'none', borderRadius: '5px',
                    padding: '4px 10px', fontSize: '11px',
                    cursor: 'pointer', fontWeight: 600,
                    transition: 'background 0.2s',
                  }}
                >
                  {copied === i ? '✓ Copied' : 'Copy'}
                </button>
              </div>
            );
          })}
        </div>
      )}

      {/* Subtitle sources (collapsible) */}
      {subtitleSources.length > 0 && (
        <details style={{ borderTop: '1px solid #e5e7eb' }}>
          <summary style={{
            padding: '8px 14px', background: '#f9fafb',
            fontSize: '12px', color: '#6b7280', cursor: 'pointer',
            fontWeight: 600, userSelect: 'none',
          }}>
            📝 {subtitleSources.length} Subtitle / VTT URL{subtitleSources.length !== 1 ? 's' : ''} (click to expand)
          </summary>
          <div style={{ background: '#fff' }}>
            {subtitleSources.map((src, i) => (
              <div key={i} style={{
                padding: '8px 14px',
                borderBottom: i < subtitleSources.length - 1 ? '1px solid #f3f4f6' : 'none',
                display: 'flex', alignItems: 'center', gap: '10px',
              }}>
                <span style={{ background: '#f3f4f6', color: '#374151', borderRadius: '5px', padding: '2px 7px', fontSize: '11px', fontWeight: 600, whiteSpace: 'nowrap' }}>
                  📝 VTT
                </span>
                <a href={src.url} target="_blank" rel="noopener noreferrer"
                  style={{ flex: 1, color: '#6b7280', fontSize: '11px', wordBreak: 'break-all', textDecoration: 'none' }}>
                  {src.url}
                </a>
                <button
                  onClick={() => copyUrl(src.url, `sub_${i}`)}
                  style={{ flexShrink: 0, background: copied === `sub_${i}` ? '#16a34a' : '#f3f4f6', color: copied === `sub_${i}` ? '#fff' : '#374151', border: 'none', borderRadius: '5px', padding: '3px 8px', fontSize: '11px', cursor: 'pointer', fontWeight: 600 }}
                >
                  {copied === `sub_${i}` ? '✓' : 'Copy'}
                </button>
              </div>
            ))}
          </div>
        </details>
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

// ── Mux Video Panel ──────────────────────────────────────────────────────────
function MuxVideoPanel({ mux }) {
  const [copied, setCopied] = React.useState(null);

  const copy = (text, key) => {
    navigator.clipboard.writeText(text);
    setCopied(key);
    setTimeout(() => setCopied(null), 1500);
  };

  const durationStr = mux.duration_ms
    ? (() => {
        const totalSec = Math.round(mux.duration_ms / 1000);
        const h = Math.floor(totalSec / 3600);
        const m = Math.floor((totalSec % 3600) / 60);
        const s = totalSec % 60;
        return h > 0
          ? `${h}h ${m}m ${s}s`
          : `${m}m ${s}s`;
      })()
    : null;

  const rows = [
    { label: '🎬 HLS Stream URL', value: mux.hls_url, key: 'hls' },
    { label: '🖼️ Thumbnail URL', value: mux.thumbnail_url, key: 'thumb' },
    { label: '📋 Storyboard VTT', value: mux.storyboard_url, key: 'storyboard' },
  ];

  return (
    <div style={{ marginTop: '16px', border: '2px solid #f59e0b', borderRadius: '10px', overflow: 'hidden' }}>
      {/* Header */}
      <div style={{ background: '#fffbeb', borderBottom: '1px solid #fde68a', padding: '10px 16px', display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
        <span style={{ fontWeight: 700, fontSize: '14px', color: '#92400e' }}>🎥 Mux Video Detected</span>
        <span style={{ background: '#f59e0b', color: '#fff', borderRadius: '12px', padding: '2px 10px', fontSize: '12px', fontWeight: 700 }}>
          {mux.playback_id}
        </span>
        {mux.status && (
          <span style={{ background: mux.status === 'ready' ? '#d1fae5' : '#fee2e2', color: mux.status === 'ready' ? '#065f46' : '#991b1b', borderRadius: '12px', padding: '2px 10px', fontSize: '12px', fontWeight: 600 }}>
            {mux.status === 'ready' ? '✅ Ready' : `⏳ ${mux.status}`}
          </span>
        )}
        {durationStr && (
          <span style={{ fontSize: '12px', color: '#78350f', fontWeight: 600 }}>⏱ {durationStr}</span>
        )}
        {mux.aspect_ratio && (
          <span style={{ fontSize: '12px', color: '#78350f' }}>📐 {mux.aspect_ratio}</span>
        )}
      </div>

      {/* Thumbnail preview */}
      {mux.thumbnail_url && (
        <div style={{ background: '#000', textAlign: 'center', maxHeight: '200px', overflow: 'hidden' }}>
          <img
            src={mux.thumbnail_url}
            alt="Video thumbnail"
            style={{ maxHeight: '200px', maxWidth: '100%', objectFit: 'contain' }}
            onError={(e) => { e.target.style.display = 'none'; }}
          />
        </div>
      )}

      {/* URL rows */}
      <div style={{ background: '#fff' }}>
        {rows.map(({ label, value, key }) => value && (
          <div key={key} style={{ padding: '10px 14px', borderBottom: '1px solid #fef3c7', display: 'flex', alignItems: 'flex-start', gap: '10px' }}>
            <span style={{ fontSize: '12px', fontWeight: 700, color: '#92400e', whiteSpace: 'nowrap', minWidth: '140px', flexShrink: 0 }}>
              {label}
            </span>
            <a
              href={value}
              target="_blank"
              rel="noopener noreferrer"
              style={{ flex: 1, fontSize: '11px', color: '#1d4ed8', wordBreak: 'break-all', textDecoration: 'none', lineHeight: '1.5' }}
            >
              {value}
            </a>
            <button
              onClick={() => copy(value, key)}
              style={{ flexShrink: 0, background: copied === key ? '#16a34a' : '#fef3c7', color: copied === key ? '#fff' : '#92400e', border: '1px solid #f59e0b', borderRadius: '5px', padding: '3px 10px', fontSize: '11px', cursor: 'pointer', fontWeight: 600 }}
            >
              {copied === key ? '✓' : 'Copy'}
            </button>
          </div>
        ))}
      </div>

      {/* Token details (collapsible) */}
      <details style={{ borderTop: '1px solid #fde68a' }}>
        <summary style={{ padding: '8px 14px', background: '#fffbeb', fontSize: '12px', color: '#92400e', cursor: 'pointer', fontWeight: 600, userSelect: 'none' }}>
          🔑 Signed Tokens (click to expand)
        </summary>
        <div style={{ background: '#fff', padding: '10px 14px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
          {[
            { label: 'Playback Token', value: mux.playback_token, key: 'pt' },
            { label: 'Thumbnail Token', value: mux.thumbnail_token, key: 'tt' },
            { label: 'Storyboard Token', value: mux.storyboard_token, key: 'st' },
          ].map(({ label, value, key }) => value && (
            <div key={key} style={{ display: 'flex', alignItems: 'flex-start', gap: '8px' }}>
              <span style={{ fontSize: '11px', fontWeight: 700, color: '#6b7280', minWidth: '130px', flexShrink: 0 }}>{label}</span>
              <span style={{ flex: 1, fontSize: '10px', color: '#374151', wordBreak: 'break-all', fontFamily: 'monospace', lineHeight: '1.4' }}>{value}</span>
              <button
                onClick={() => copy(value, key)}
                style={{ flexShrink: 0, background: copied === key ? '#16a34a' : '#f3f4f6', color: copied === key ? '#fff' : '#374151', border: 'none', borderRadius: '4px', padding: '2px 8px', fontSize: '10px', cursor: 'pointer', fontWeight: 600 }}
              >
                {copied === key ? '✓' : 'Copy'}
              </button>
            </div>
          ))}
        </div>
      </details>
    </div>
  );
}

// ── Pipeline Transcript Panel ────────────────────────────────────────────────
function PipelineTranscriptPanel({ transcript, chunks, docIds }) {
  const [showDocIds, setShowDocIds] = React.useState(false);
  const [copied, setCopied] = React.useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(transcript);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const handleDownload = () => {
    const blob = new Blob([transcript], { type: 'text/plain' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'transcript.txt';
    a.click();
  };

  return (
    <div style={{ marginTop: '20px', border: '2px solid #7c3aed', borderRadius: '10px', overflow: 'hidden' }}>
      {/* ── Header with stats ── */}
      <div style={{
        background: 'linear-gradient(135deg, #4c1d95 0%, #7c3aed 100%)',
        padding: '12px 16px',
        display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap',
      }}>
        <span style={{ fontWeight: 700, fontSize: '14px', color: '#fff' }}>
          ✅ Transcript Extracted &amp; Stored in RAG
        </span>
        <span style={{ background: 'rgba(255,255,255,0.2)', color: '#fff', borderRadius: '12px', padding: '2px 10px', fontSize: '12px', fontWeight: 600 }}>
          {transcript.length.toLocaleString()} chars
        </span>
        {chunks != null && (
          <span style={{ background: 'rgba(255,255,255,0.2)', color: '#fff', borderRadius: '12px', padding: '2px 10px', fontSize: '12px', fontWeight: 600 }}>
            {chunks} chunks
          </span>
        )}
        {docIds && docIds.length > 0 && (
          <span style={{ background: 'rgba(255,255,255,0.2)', color: '#fff', borderRadius: '12px', padding: '2px 10px', fontSize: '12px', fontWeight: 600 }}>
            {docIds.length} doc IDs
          </span>
        )}
        <div style={{ marginLeft: 'auto', display: 'flex', gap: '8px' }}>
          <button
            onClick={handleCopy}
            style={{ background: copied ? '#16a34a' : 'rgba(255,255,255,0.15)', color: '#fff', border: '1px solid rgba(255,255,255,0.4)', borderRadius: '5px', padding: '4px 12px', fontSize: '12px', cursor: 'pointer', fontWeight: 600 }}
          >
            {copied ? '✓ Copied' : 'Copy'}
          </button>
          <button
            onClick={handleDownload}
            style={{ background: 'rgba(255,255,255,0.15)', color: '#fff', border: '1px solid rgba(255,255,255,0.4)', borderRadius: '5px', padding: '4px 12px', fontSize: '12px', cursor: 'pointer', fontWeight: 600 }}
          >
            ⬇ Download
          </button>
        </div>
      </div>

      {/* ── Doc IDs stored in vector DB ── */}
      {docIds && docIds.length > 0 && (
        <div style={{ background: '#f5f3ff', borderBottom: '1px solid #ddd6fe', padding: '8px 14px' }}>
          <button
            onClick={() => setShowDocIds(v => !v)}
            style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: '12px', color: '#6d28d9', fontWeight: 600, padding: 0 }}
          >
            🗄️ ChromaDB Doc IDs: {docIds[0]} … {docIds[docIds.length - 1]} {showDocIds ? '▲' : '▼'}
          </button>
          {showDocIds && (
            <div style={{ marginTop: '6px', display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
              {docIds.map((id) => (
                <span key={id} style={{ background: '#ede9fe', color: '#5b21b6', borderRadius: '4px', padding: '2px 7px', fontSize: '11px', fontFamily: 'monospace' }}>
                  {id}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ── Full transcript text ── */}
      <textarea
        readOnly
        value={transcript}
        style={{
          width: '100%', boxSizing: 'border-box',
          height: '320px', padding: '14px',
          fontSize: '13px', lineHeight: '1.7',
          border: 'none', resize: 'vertical',
          fontFamily: 'inherit', color: '#1f2937',
          background: '#fff',
        }}
      />

      {/* ── Footer hint ── */}
      <div style={{ background: '#f5f3ff', borderTop: '1px solid #ddd6fe', padding: '7px 14px', fontSize: '11px', color: '#7c3aed' }}>
        💡 This transcript has been chunked and stored in ChromaDB. You can now ask questions about it in the chat below.
      </div>
    </div>
  );
}

export default DocumentUpload;
