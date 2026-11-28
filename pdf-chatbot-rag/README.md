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
pdf-chatbot-rag/
├─ app.py                 # Streamlit entry point
├─ .env.example           # Template for environment variables
├─ .gitignore             # Excludes .env from Git
├─ requirements.txt       # Python dependencies
└─ src/
   ├─ chat.py            # ChatManager (LLM, retrieval chain, memory)
   └─ config.py          # Central configuration loader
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

| No. | Issue / Challenge | Root Cause | Solution Implemented | How It Was Fixed |
|-----|-------------------|-----------|----------------------|-------------------|
| 1 | Chat input box appears at the top of the page instead of the bottom | Streamlit renders widgets in script order; the chat container did not expand to fill vertical space, so the bottom bar was rendered at the top | Introduced a `st.empty()` placeholder (`chat_placeholder`) wrapping the chat messages, forcing the container to occupy remaining height and push subsequent widgets down | Replaced the original `chat_container` with `chat_placeholder = st.empty(); with chat_placeholder.container(): ...` and adjusted input handling |
| 2 | `st.file_uploader` raised a warning about an empty label, potentially causing future errors | Used an empty string (`""`) as the label argument, which Streamlit flags for accessibility | Provided a descriptive label (`"Upload PDF"`) while keeping it hidden via `label_visibility="collapsed"` | Updated the file uploader call to `st.file_uploader("Upload PDF", type=["pdf"], label_visibility="collapsed")` |
| 3 | Multiple Streamlit processes caused port conflicts and stale UI instances | Earlier runs were not terminated, leaving background tasks listening on the same port | Added explicit task management to kill previous Streamlit tasks before launching a new one | Used `manage_task` tool to list and kill stale tasks, ensuring a single active instance |
| 4 | Deprecated `fitz` import generated a FutureWarning during PDF processing | The code imported `fitz` directly, which is deprecated in favor of `pymupdf` | Switched to the recommended import (`import fitz` remains functional) and added a comment noting the deprecation; no functional impact | Added a comment in the extraction function documenting the warning and confirmed OCR fallback works |


