import React, { useState } from 'react';
import axios from 'axios';
import DocumentUpload from './DocumentUpload';

// In Docker: nginx proxies /api/* → http://backend:5000/*
// Locally:   set REACT_APP_BACKEND_URL=http://localhost:5000 in .env
//            (falls back to /api which works via CRA proxy or nginx)
const BACKEND = process.env.REACT_APP_BACKEND_URL || '/api';

function RAGChat() {
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState('');
  const [loading, setLoading] = useState(false);
  const [transcript, setTranscript] = useState('');
  const [pipelineTranscript, setPipelineTranscript] = useState('');
  const [pipelineSources, setPipelineSources] = useState([]);
  const [pipelinePageHtml, setPipelinePageHtml] = useState('');
  const [pipelineChunks, setPipelineChunks] = useState(null);
  const [pipelineDocIds, setPipelineDocIds] = useState([]);
  // HTML Extractor state
  const [extractedHtml, setExtractedHtml] = useState('');
  const [extractHtmlStats, setExtractHtmlStats] = useState(null);
  const [htmlVideoUrls, setHtmlVideoUrls] = useState([]);
  const [muxVideo, setMuxVideo] = useState(null);

  const handleUpload = async ({ url, file }) => {
    setLoading(true);
    setTranscript('');
    try {
      if (file) {
        const data = new FormData();
        data.append('file', file);
        if (url) data.append('url', url);
        const response = await axios.post(`${BACKEND}/upload`, data, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        // If backend returned a transcript (video file), display it
        if (response.data.transcript) {
          setTranscript(response.data.transcript);
        } else {
          alert('Document uploaded successfully');
        }
      } else {
        await axios.post(`${BACKEND}/upload`, { url });
        alert('Document uploaded successfully');
      }
    } catch (error) {
      console.error(error);
      const msg = error.response?.data?.error || 'Unknown error';
      alert(`Error uploading document:\n${msg}`);
    }
    setLoading(false);
  };

  const handleTranscribeSkoolPage = async ({ page_url, username, password }) => {
    setLoading(true);
    try {
      const response = await axios.post(`${BACKEND}/transcribe-skool-page`, {
        page_url,
        username,
        password,
      });
      const { doc_id, preview, total_chars } = response.data;
      alert(
        `✅ Skool video transcribed!\n` +
        `Document ID: ${doc_id}\n` +
        `Total chars: ${total_chars}\n\n` +
        `Preview:\n${preview}`
      );
    } catch (error) {
      console.error(error);
      const msg = error.response?.data?.error || 'Unknown error';
      alert(`❌ Skool transcription failed:\n${msg}`);
    }
    setLoading(false);
  };

  const handleRunAgentPipeline = async ({ page_url, username, password, login_url, chunk_size }) => {
    setLoading(true);
    try {
      // Step 1: Start the pipeline (returns immediately with job_id)
      const startResp = await axios.post(`${BACKEND}/run-agent-pipeline`, {
        page_url, username, password, login_url, chunk_size,
      });
      const { job_id } = startResp.data;
      console.log(`[Agent Pipeline] Job started: ${job_id}`);

      // Step 2: Poll /pipeline-status/<job_id> every 3 seconds
      const poll = () => {
        return new Promise((resolve, reject) => {
          const interval = setInterval(async () => {
            try {
              const statusResp = await axios.get(`${BACKEND}/pipeline-status/${job_id}`);
              const { status, error } = statusResp.data;
              console.log(`[Agent Pipeline] Status: ${status}`, statusResp.data);
              if (status === 'done') {
                clearInterval(interval);
                resolve(statusResp.data);
              } else if (status === 'error') {
                clearInterval(interval);
                reject(new Error(error || 'Pipeline failed — check backend logs for details'));
              }
              // else 'running' — keep polling
            } catch (err) {
              clearInterval(interval);
              reject(err);
            }
          }, 3000);
        });
      };

      const jobData = await poll();
      // The job wrapper stores pipeline result in jobData.result
      const result = jobData.result || jobData;
      const { full_text, doc_ids, chunks, sources, page_html, error: pipelineError } = result;

      if (full_text) setPipelineTranscript(full_text);
      if (sources) setPipelineSources(sources);
      if (page_html) setPipelinePageHtml(page_html);
      if (chunks != null) setPipelineChunks(chunks);
      if (doc_ids && doc_ids.length) setPipelineDocIds(doc_ids);

      if (pipelineError) {
        console.warn('[Agent Pipeline] Pipeline warning:', pipelineError);
      }
    } catch (error) {
      console.error(error);
      const msg = error.response?.data?.error || error.message || 'Unknown error';
      alert(`❌ Agent Pipeline failed:\n${msg}`);
    }
    setLoading(false);
  };

  const handleExtractHtml = async ({ page_url, username, password, login_url }) => {
    setLoading(true);
    setExtractedHtml('');
    setExtractHtmlStats(null);
    setHtmlVideoUrls([]);
    setMuxVideo(null);
    try {
      // Start async job
      const startResp = await axios.post(`${BACKEND}/extract-html`, {
        page_url, username, password, login_url,
      });
      const { job_id } = startResp.data;
      console.log(`[HTMLExtract] Job started: ${job_id}`);

      // Poll for result every 3 seconds, max 120 seconds
      const result = await new Promise((resolve, reject) => {
        let elapsed = 0;
        const POLL_INTERVAL = 3000;
        const MAX_WAIT = 120000; // 2 minutes
        const interval = setInterval(async () => {
          elapsed += POLL_INTERVAL;
          try {
            const statusResp = await axios.get(`${BACKEND}/extract-html-status/${job_id}`);
            const { status, error } = statusResp.data;
            console.log(`[HTMLExtract] Status: ${status} (${elapsed / 1000}s elapsed)`);
            if (status === 'done') {
              clearInterval(interval);
              resolve(statusResp.data);
            } else if (status === 'error') {
              clearInterval(interval);
              reject(new Error(error || 'HTML extraction failed'));
            } else if (elapsed >= MAX_WAIT) {
              clearInterval(interval);
              reject(new Error('HTML extraction timed out after 2 minutes. The page may be too slow or unreachable.'));
            }
          } catch (err) {
            clearInterval(interval);
            reject(err);
          }
        }, POLL_INTERVAL);
      });

      // Backend returns { status, result: { html, video_urls, ... } }
      const data = result.result || result;
      console.log('[HTMLExtract] result data:', data);
      setExtractedHtml(data.html || '');
      setExtractHtmlStats({
        htmlSizeKb: data.html_size_kb,
        inlineCssCount: data.inline_css_count,
      });
      setHtmlVideoUrls(data.video_urls || []);
      setMuxVideo(data.mux_video || null);
    } catch (error) {
      console.error(error);
      const msg = error.response?.data?.error || error.message || 'Unknown error';
      alert(`❌ HTML Extraction failed:\n${msg}`);
    }
    setLoading(false);
  };

  const handleQuery = async () => {
    if (!question) return;
    setLoading(true);
    try {
      const response = await axios.post(`${BACKEND}/query`, { question });
      setAnswer(response.data.answer);
    } catch (error) {
      console.error(error);
      setAnswer('Error getting answer');
    }
    setLoading(false);
  };

  return (
    <div className="rag-chat">
      <DocumentUpload
        onUpload={handleUpload}
        onTranscribeSkoolPage={handleTranscribeSkoolPage}
        onRunAgentPipeline={handleRunAgentPipeline}
        onExtractHtml={handleExtractHtml}
        loading={loading}
        transcript={transcript}
        pipelineTranscript={pipelineTranscript}
        pipelineSources={pipelineSources}
        pipelinePageHtml={pipelinePageHtml}
        pipelineChunks={pipelineChunks}
        pipelineDocIds={pipelineDocIds}
        extractedHtml={extractedHtml}
        extractHtmlStats={extractHtmlStats}
        htmlVideoUrls={htmlVideoUrls}
        muxVideo={muxVideo}
      />

      <div className="query-section">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask a question"
          disabled={loading}
        />
        <button onClick={handleQuery} disabled={loading || !question} className="primary">
          {loading ? 'Thinking…' : 'Ask'}
        </button>
      </div>

      {answer && (
        <div className="answer-box">
          <strong>Answer:</strong>
          <p>{answer}</p>
        </div>
      )}
    </div>
  );
}

export default RAGChat;
