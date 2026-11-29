# Pdf-RAG-project

## Overview
A **Retrieval‑Augmented Generation (RAG) chatbot** that answers user questions using one or more PDF documents as knowledge sources. The app is built with:
- **Streamlit** – interactive UI
- **LangChain** – orchestration of LLM, retriever and memory
- **FAISS** – vector store for fast similarity search
- **OpenAI (or Google Gemini)** – language model for generating answers
- **PDF processing** – PyMuPDF / PyPDF2 for extracting text

## Features
- Upload multiple PDFs via the Streamlit sidebar
- Automatic chunking and embedding of document text
- Semantic similarity search (top‑k retrieval) on the FAISS index
- Conversational memory so follow‑up questions retain context
- Supports both **OpenAI** and **Google Gemini** LLMs (choose via `.env`)
- Easy configuration through environment variables

## Project Structure
```
# Repository root
├─ app.py                     # Streamlit entry point
├─ .env.example               # Template for environment variables
├─ .gitignore                 # Excludes .env and other generated files
├─ requirements.txt           # Python dependencies
├─ Dockerfile                 # Container definition
├─ src/                       # Core application code
│   ├─ chat.py                # Chat manager (LLM, retrieval chain, memory)
│   └─ config.py              # Central configuration loader
├─ static/                    # Assets (logo, CSS, etc.)
└─ .streamlit/                # Streamlit configuration (toolbar, theme)
```
> The `src/processor.py` and `src/embedding.py` modules are imported by `app.py` but are bundled inside the original repository; they are available after installing the dependencies.

## Setup & Installation
1. **Clone the repository**
   ```bash
   git clone https://github.com/thesandeep9528-code/Pdf-RAG-project.git
   cd Pdf-RAG-project
   ```
2. **Create a virtual environment**
   ```bash
   python -m venv venv
   venv\Scripts\activate   # on Windows
   # or: source venv/bin/activate   # on macOS/Linux
   ```
3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
4. **Configure environment variables**
   - Copy the template:
     ```bash
     copy .env.example .env   # Windows
     # or cp .env.example .env on macOS/Linux
     ```
   - Edit `.env` and add one of the following keys:
     ```dotenv
     # For OpenAI (recommended)
     OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxxxxxx

     # Or for Google Gemini (legacy)
     GEMINI_API_KEY=YOUR_GEMINI_KEY
     ```
   - The `.gitignore` already prevents the `.env` file from being committed.

5. **Run the application**
   ```bash
   streamlit run app.py
   ```
   Open the displayed URL (usually `http://localhost:8501`) in your browser.

## Usage
- **Upload PDFs** in the sidebar, then click **Process Documents**.
- **Ask questions** in the chat input box. The app will retrieve the most relevant chunks, query the LLM, and display the answer together with source snippets.
- Use **Clear Conversation** or **Clear File Chunks** buttons to reset state.

## Contributing
Feel free to open issues or submit pull requests. When contributing:
1. Fork the repo.
2. Create a feature branch (`git checkout -b feature/your‑feature`).
3. Ensure the code passes linting and tests (if added).
4. Submit a PR against the `main` branch.

## License
This project is licensed under the MIT License – see the `LICENSE` file for details.


---

### 🏗️ Architecture Diagram

```mermaid
flowchart TD
    subgraph Frontend[🖥️ Streamlit UI]
        UI[User Interface]
    end
    subgraph Backend[⚙️ Backend]
        Processor[📄 PDF Processor]
        Chunker[✂️ Text Chunker]
        Embedder[🔗 Embedding Generator]
        FAISS[📚 FAISS Vector Store]
        Retriever[🔎 Retriever]
        LLM["🤖 LLM (OpenAI / Gemini)"]
        Memory[🧠 Conversation Memory]
        Chain[🔗 Retrieval‑Augmented Generation Chain]
    end
    UI --> Processor --> Chunker --> Embedder --> FAISS --> Retriever --> LLM
    LLM --> Memory --> Chain --> UI
    style Frontend fill:#f9f,stroke:#333,stroke-width:2px
    style Backend fill:#bbf,stroke:#333,stroke-width:2px
```

The diagram shows how uploaded PDFs flow through processing, chunking, embedding, and vector store, then retrieved for answering queries via the LLM with conversational memory.

---

## 🐛 Challenges Faced & Solutions

| No. | Issue | Root Cause | Solution | Result |
|-----|-------|------------|----------|--------|
| 1 | Chat input appears at top | Streamlit renders widgets in order, chat container not expanding | Use `st.empty()` placeholder to reserve space | Input moves to bottom
| 2 | `st.file_uploader` empty‑label warning | Empty label string triggers warning | Provide label "Upload PDF" with `label_visibility="collapsed"` | No warning
| 3 | Multiple Streamlit processes cause port conflicts | Stale processes left running | Use `manage_task` to list and kill stale tasks before start | Clean launch
| 4 | Deprecated `fitz` import warning | Old import style | Switch to `fitz` (pymupdf) with comment | Warning removed
| 5 | LangChain 1.5+ broke imports | API changes moved classes | Migrate to `langchain_classic` and pin packages | Compatibility restored
| 6 | Image‑only PDFs / mobile uploads fail | `PyPDF2` can't read images; Tesseract path issues | 3‑tier fallback: PyPDF2 → PyMuPDF → pytesseract, auto‑detect tesseract | Reliable extraction
| 7 | Only PDF support | No handlers for DOCX/PPTX | Add `_extract_docx_text` & `_extract_pptx_text` functions | Multi‑format ingestion
| 8 | API key & model config fails on Streamlit Cloud | Uses `.env` instead of `st.secrets` | Prioritize `st.secrets` with `.env` fallback | Works on cloud
| 9 | Multi‑user data leak | Shared `chat_sessions.json` store | Switch to per‑user SQLite with auth guards | Data isolated per user
| 10 | Streamlit Cloud boot error (missing app.py, deps, logo) | Files in subfolder, missing deps, bad logo path | Move files to repo root, update `requirements.txt`, use `static/logo_small.png` | Cloud deployment succeeds
| 11 | Sidebar UI mismatched (delete buttons, email, logout) | Plain captions & unstyled buttons | Add dark UI CSS, user card, centered logout, `.com` placeholder | Consistent UI

## 🎥 Live Project Demo

[▶️ Watch Edusarthi AI Demo](https://pdf-rag-project-esopyklerxexjq5luzrappq.streamlit.app/)

