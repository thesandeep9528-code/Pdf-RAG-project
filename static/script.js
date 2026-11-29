document.addEventListener('DOMContentLoaded', function() {
    const uploadBtn = document.getElementById('uploadBtn');
    const pdfInput = document.getElementById('pdfInput');
    const uploadStatus = document.getElementById('uploadStatus');
    const sendBtn = document.getElementById('sendBtn');
    const userMessage = document.getElementById('userMessage');
    const chatLog = document.getElementById('chatLog');

    // Helper to append messages
    function addMessage(role, text) {
        const msgDiv = document.createElement('div');
        msgDiv.className = 'chat-message ' + role;
        msgDiv.textContent = text;
        chatLog.appendChild(msgDiv);
        chatLog.scrollTop = chatLog.scrollHeight;
    }

    // Upload PDF
    uploadBtn.addEventListener('click', function() {
        uploadStatus.textContent = '';
        const file = pdfInput.files[0];
        if (!file) {
            uploadStatus.textContent = 'Please select a PDF file.';
            return;
        }
        const formData = new FormData();
        formData.append('file', file);
        fetch('/upload', {
            method: 'POST',
            body: formData
        })
        .then(res => res.json())
        .then(data => {
            if (data.error) {
                uploadStatus.textContent = 'Error: ' + data.error;
            } else {
                uploadStatus.textContent = data.message;
            }
        })
        .catch(err => {
            uploadStatus.textContent = 'Upload failed.';
            console.error(err);
        });
    });

    // Send chat message
    function sendMessage() {
        const msg = userMessage.value.trim();
        if (!msg) return;
        addMessage('user', msg);
        userMessage.value = '';
        fetch('/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: msg })
        })
        .then(res => res.json())
        .then(data => {
            if (data.error) {
                addMessage('assistant', 'Error: ' + data.error);
            } else {
                addMessage('assistant', data.answer);
                if (data.sources && data.sources.length) {
                    const srcText = data.sources.map(s => s.text || '').join('\n');
                    if (srcText) addMessage('assistant', 'Sources:\n' + srcText);
                }
            }
        })
        .catch(err => {
            addMessage('assistant', 'Request failed.');
            console.error(err);
        });
    }

    sendBtn.addEventListener('click', sendMessage);
    userMessage.addEventListener('keypress', function(e) {
        if (e.key === 'Enter') {
            e.preventDefault();
            sendMessage();
        }
    });
});
