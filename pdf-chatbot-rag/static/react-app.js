/* React front‑end for College Notice Bot */
const { useState, useEffect, useRef } = React;

function App() {
  // State
  const [pdfFile, setPdfFile] = useState(null);
  const [uploadStatus, setUploadStatus] = useState('');
  const [uploaded, setUploaded] = useState(false);
  const [messages, setMessages] = useState([]); // {role: 'user'|'assistant', text: ''}
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);

  const chatLogRef = useRef(null);

  // Auto‑scroll to bottom when messages change
  useEffect(() => {
    if (chatLogRef.current) {
      chatLogRef.current.scrollTop = chatLogRef.current.scrollHeight;
    }
  }, [messages]);

  // ---------- PDF Upload ----------
  const handleUpload = () => {
    if (!pdfFile) {
      setUploadStatus('Please select a PDF file.');
      return;
    }
    const formData = new FormData();
    formData.append('file', pdfFile);
    setUploadStatus('Uploading...');
    fetch('/upload', {
      method: 'POST',
      body: formData,
    })
      .then((res) => res.json())
      .then((data) => {
        if (data.error) {
          setUploadStatus('Error: ' + data.error);
        } else {
          setUploadStatus(data.message);
          setUploaded(true);
        }
      })
      .catch((err) => {
        console.error(err);
        setUploadStatus('Upload failed.');
      });
  };

  // Drag‑and‑drop helpers
  const handleDragOver = (e) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.classList.add('dragover');
  };
  const handleDragLeave = (e) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.classList.remove('dragover');
  };
  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.classList.remove('dragover');
    const files = e.dataTransfer.files;
    if (files && files[0]) {
      setPdfFile(files[0]);
      setUploadStatus(`Selected: ${files[0].name}`);
    }
  };

  // ---------- Chat ----------
  const sendMessage = () => {
    const trimmed = input.trim();
    if (!trimmed) return;
    // Append user message
    setMessages((prev) => [...prev, { role: 'user', text: trimmed }]);
    setInput('');
    setLoading(true);
    fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: trimmed }),
    })
      .then((res) => res.json())
      .then((data) => {
        setLoading(false);
        if (data.error) {
          setMessages((prev) => [...prev, { role: 'assistant', text: 'Error: ' + data.error }]);
        } else {
          const answer = data.answer || '(no answer)';
          setMessages((prev) => [...prev, { role: 'assistant', text: answer }]);
          if (data.sources && data.sources.length) {
            const srcText = data.sources.map((s) => s.text || '').join('\n');
            if (srcText) {
              setMessages((prev) => [...prev, { role: 'assistant', text: 'Sources:\n' + srcText }]);
            }
          }
        }
      })
      .catch((err) => {
        console.error(err);
        setLoading(false);
        setMessages((prev) => [...prev, { role: 'assistant', text: 'Request failed.' }]);
      });
  };

  const handleKeyPress = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      sendMessage();
    }
  };

  const resetChat = () => {
    setMessages([]);
    setUploaded(false);
    setPdfFile(null);
    setUploadStatus('');
  };

  // ---------- Render ----------
  return (
    <div className="d-flex flex-column h-100">
      {/* Header */}
      <nav className="navbar navbar-expand-lg navbar-dark bg-primary mb-2">
        <div className="container-fluid">
          <span className="navbar-brand">College Notice Bot</span>
          {uploaded && (
            <button className="btn btn-outline-light btn-sm" onClick={resetChat}>
              New Chat
            </button>
          )}
        </div>
      </nav>

      {/* Main content */}
      <div className="flex-grow-1 d-flex">
        {/* Sidebar (optional, can be used for future features) */}
        <aside className="d-none d-md-block col-md-3 col-lg-2 bg-white border-end p-3" id="sidebar">
          <h5 className="text-primary">College Notice Bot</h5>
          <p className="text-muted">Upload PDFs and ask questions about campus notices.</p>
        </aside>
        <main className="col p-3 d-flex flex-column" id="main-content">
          {/* If PDF not uploaded yet, show uploader */}
          {!uploaded && (
            <div
              className="upload-section mb-3"
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
            >
              <input type="file" accept="application/pdf" onChange={(e) => {
                setPdfFile(e.target.files[0]);
                setUploadStatus(`Selected: ${e.target.files[0].name}`);
              }} />
              <p>Drag & drop a PDF here, or click to select</p>
              <button className="btn btn-success mt-2 upload-btn" onClick={handleUpload}>Upload PDF</button>
              <p className="mt-2 filename">{uploadStatus}</p>
            </div>
          )}

          {/* Chat area */}
          {uploaded && (
            <div className="chat-section flex-grow-1 d-flex flex-column">
              <div className="flex-grow-1 overflow-auto mb-3" id="chatLog" ref={chatLogRef}>
                {messages.map((msg, idx) => (
                  <div key={idx} className={`chat-message ${msg.role}`}>{msg.text}</div>
                ))}
                {loading && (
                  <div className="spinner">
                    <div className="spinner-border text-primary" role="status">
                      <span className="visually-hidden">Loading...</span>
                    </div>
                  </div>
                )}
              </div>
              <div className="input-group">
                <input
                  type="text"
                  className="form-control"
                  placeholder="Ask a question..."
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyPress={handleKeyPress}
                />
                <button className="btn btn-primary" onClick={sendMessage}>Send</button>
              </div>
            </div>
          )}
        </main>
      </div>
      <footer className="bg-primary text-white text-center py-2 mt-auto">
        <small>Powered by OpenAI • College Notice Bot</small>
      </footer>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById('root')).render(<App />);