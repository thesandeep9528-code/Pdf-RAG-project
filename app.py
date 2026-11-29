import base64
import html
import io
import json
import os
import re
import time
import uuid
from pathlib import Path
import shutil

import pymupdf as fitz  # PyMuPDF (replaces legacy 'fitz' import)
import PyPDF2
import pytesseract
import streamlit as st
from docx import Document as DocxDocument
from langchain_core.documents import Document
from PIL import Image
from pptx import Presentation

from src import db
from src.chat import ChatManager
from src.config import Config

db.init_db()

# -----------------------------------------------------------------------------
# Streamlit page configuration
# -----------------------------------------------------------------------------
# -----------------------------------------------------------------------------
# Custom logo preparation (resize to 32x32)
# -----------------------------------------------------------------------------
custom_logo_path = Path(__file__).resolve().parent / "static" / "logo_small.png"
# Logo is pre-committed to static/; no local path dependency needed on the server.

# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Edusarthi AI",
    page_icon=str(custom_logo_path),
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    /* Reduce sidebar width and remove white background */
    .stSidebar {
        max-width: 260px;
        background-color: transparent;
        margin-right: auto;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------------------------------------------------------
st.markdown(
    """
    <style>
    @media (max-width: 768px) {
        .main .block-container {
            max-width: 100% !important;
            padding-top: 1rem !important;
            padding-bottom: 5rem !important;
        }
        .suggestions-grid {
            grid-template-columns: 1fr !important;
        }
        .pdf-pill, .welcome_card {
            font-size: 0.9rem !important;
        }
        .stButton > button {
            width: 100% !important;
        }
    }
    /* ---- Sidebar brand header (logo + title on one row) ---- */
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(h2) {
        flex-wrap: nowrap !important;
        align-items: center !important;
        gap: 0.5rem !important;
        margin-bottom: 0.6rem !important;
    }
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(h2) > [data-testid="stColumn"]:first-child:not(:only-child) {
        flex: 0 0 36px !important;
        min-width: 36px !important;
        width: 36px !important;
    }
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has(h2) > [data-testid="stColumn"]:last-child:not(:first-child) {
        flex: 1 1 auto !important;
        min-width: 0 !important;
        width: auto !important;
        opacity: 1 !important;
    }
    /* ---- Compact chat-history rows (desktop + mobile) ---- */
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:not(:has(h2)):has(button[aria-label*="⋮"]),
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:not(:has(h2)):has([data-testid="stBaseButton-secondary"]) {
        flex-wrap: nowrap !important;
        align-items: center !important;
        gap: 0.2rem !important;
        margin-bottom: -0.35rem !important;
    }
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:not(:has(h2)) > [data-testid="stColumn"]:first-child:not(:only-child) {
        flex: 1 1 auto !important;
        min-width: 0 !important;
        width: auto !important;
    }
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:not(:has(h2)) > [data-testid="stColumn"]:last-child:not(:first-child) {
        flex: 0 0 32px !important;
        min-width: 32px !important;
        width: 32px !important;
    }
    section[data-testid="stSidebar"] .stButton > button {
        padding: 0.3rem 0.5rem !important;
        min-height: 2rem !important;
        justify-content: flex-start !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
        white-space: nowrap !important;
    }
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:not(:has(h2)) > [data-testid="stColumn"]:last-child:not(:first-child) .stButton > button {
        padding: 0.25rem 0.3rem !important;
        justify-content: center !important;
        border: none !important;
        background: transparent !important;
    }
    /* Desktop: reveal ⋮ menu on hover or focus */
    @media (hover: hover) and (min-width: 769px) {
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:not(:has(h2)) > [data-testid="stColumn"]:last-child:not(:first-child) {
            opacity: 0;
            transition: opacity 0.15s ease;
        }
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:not(:has(h2)):hover > [data-testid="stColumn"]:last-child:not(:first-child),
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:not(:has(h2)):focus-within > [data-testid="stColumn"]:last-child:not(:first-child) {
            opacity: 1;
        }
    }
    /* Touch devices & mobile width: keep compact inline ⋮ accessible without extra row */
    @media (hover: none), (max-width: 768px) {
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:not(:has(h2)) > [data-testid="stColumn"]:last-child:not(:first-child) {
            opacity: 0.75;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------------------------------------------------------
# Ensure Tesseract executable path – auto-detect cross-platform (Linux / Windows)
# -----------------------------------------------------------------------------
_tesseract_bin = shutil.which("tesseract")
if _tesseract_bin:
    pytesseract.pytesseract.tesseract_cmd = _tesseract_bin
elif os.name == "nt" and Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe").is_file():
    pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# -----------------------------------------------------------------------------
# Persistence & Constants
# -----------------------------------------------------------------------------
MAX_PDF_BYTES = 200 * 1024 * 1024  # 200 MB limit
DEFAULT_NEW_TITLE = "New Conversation"

# Professional chat avatars
USER_AVATAR = "👤"
ASSISTANT_AVATAR = "🤖"

_TITLE_STOPWORDS = {
    "what", "is", "are", "was", "were", "the", "a", "an", "of", "in", "on",
    "for", "to", "from", "about", "tell", "me", "please", "explain", "can",
    "you", "could", "would", "how", "when", "where", "which", "who", "do",
    "does", "did", "give", "show", "find", "regarding", "this", "that", "pdf",
    "notice", "document", "file", "summarize", "summary",
}


def generate_chat_title(first_question: str) -> str:
    """Create a concise, readable title from the user's first question."""
    cleaned = re.sub(r"[^\w\s-]", " ", first_question).strip()
    words = [w for w in cleaned.split() if w]
    if not words:
        return DEFAULT_NEW_TITLE

    keywords = [w for w in words if w.lower() not in _TITLE_STOPWORDS]
    chosen = keywords[:4] if len(keywords) >= 2 else words[:5]
    title = " ".join(chosen).strip()
    if not title:
        return DEFAULT_NEW_TITLE
    title = title[:42].rstrip()
    return title.title()


# Suggested questions shown on empty conversations (ChatGPT-style)
SUGGESTED_QUESTIONS = [
    "📄 Summarize my uploaded document",
    "📅 What are the important dates?",
    "📝 What is the exam schedule?",
    "🎓 What are the key instructions for students?",
]


def create_new_session(user_id: str) -> str:
    """Create a new empty conversation owned by user_id and return its ID."""
    chat_id = db.create_conversation(user_id, DEFAULT_NEW_TITLE)
    st.session_state.chat_sessions = db.list_user_conversations(user_id)
    st.session_state.current_chat_id = chat_id
    st.query_params["chat"] = chat_id
    return chat_id


# -----------------------------------------------------------------------------
# Helper: extract text (PDF / DOCX / PPTX)
# -----------------------------------------------------------------------------
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".pptx"}


def _extract_pdf_text(file_bytes: bytes) -> tuple[str, str | None]:
    """Return extracted text and optional error message for PDF bytes."""
    try:
        # 1. Fast plain-text extraction with PyPDF2
        try:
            reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
            text = "".join(p.extract_text() or "" for p in reader.pages)
            if text.strip():
                return text, None
        except Exception:
            pass

        # 2. Fallback to PyMuPDF (handles mobile/non-standard PDFs & renders pages for OCR)
        with fitz.open(stream=file_bytes, filetype="pdf") as doc:
            fitz_text = "\n".join(page.get_text() or "" for page in doc)
            if fitz_text.strip():
                return fitz_text, None

            # 3. OCR fallback for scanned/image-only PDFs
            ocr_cmd = pytesseract.pytesseract.tesseract_cmd
            if not (shutil.which(ocr_cmd) or Path(ocr_cmd).is_file()):
                return "", "Scanned PDF detected, but Tesseract OCR is not installed on the server."

            ocr_parts = []
            total_pages = len(doc)
            progress = st.progress(0)
            try:
                for page_num in range(total_pages):
                    page = doc.load_page(page_num)
                    pix = page.get_pixmap(dpi=150)
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    ocr_parts.append(pytesseract.image_to_string(img))
                    progress.progress((page_num + 1) / total_pages)
            finally:
                progress.empty()

            ocr_text = "\n".join(ocr_parts)
            if not ocr_text.strip():
                return "", "OCR did not extract any text."
            return ocr_text, None
    except Exception as e:  # pragma: no cover – defensive
        return "", f"Failed to read PDF: {e}"


def _extract_docx_text(file_bytes: bytes) -> tuple[str, str | None]:
    """Return extracted text and optional error message for DOCX bytes."""
    try:
        doc = DocxDocument(io.BytesIO(file_bytes))
        parts: list[str] = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                parts.append(text)
        for table in doc.tables:
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_cells:
                    parts.append(" | ".join(row_cells))
        extracted = "\n".join(parts)
        if not extracted.strip():
            return "", "No extractable text found in the uploaded DOCX file."
        return extracted, None
    except Exception as e:
        return "", f"Failed to read DOCX: {e}"


def _extract_pptx_text(file_bytes: bytes) -> tuple[str, str | None]:
    """Return slide-ordered text with slide numbers for PPTX bytes."""
    try:
        prs = Presentation(io.BytesIO(file_bytes))
        slide_sections: list[str] = []
        for idx, slide in enumerate(prs.slides, start=1):
            lines: list[str] = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        text = para.text.strip()
                        if text:
                            lines.append(text)
                if shape.has_table:
                    for row in shape.table.rows:
                        row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                        if row_cells:
                            lines.append(" | ".join(row_cells))
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    lines.append(f"[Speaker Notes] {notes}")
            if lines:
                slide_sections.append(f"--- Slide {idx} ---\n" + "\n".join(lines))
        extracted = "\n\n".join(slide_sections)
        if not extracted.strip():
            return "", "No extractable text found in the uploaded PPTX file."
        return extracted, None
    except Exception as e:
        return "", f"Failed to read PPTX: {e}"


def extract_text_from_uploaded(file_bytes: bytes, file_name: str = "document.pdf") -> tuple[str, str | None]:
    """Return extracted text and optional error message for PDF, DOCX, or PPTX files."""
    if not file_bytes:
        return "", "Uploaded file is empty."

    ext = Path(file_name).suffix.lower() if file_name else ".pdf"
    if ext not in SUPPORTED_EXTENSIONS:
        return "", f"Unsupported file format '{ext or 'unknown'}'. Please upload a PDF, DOCX, or PPTX file."

    if ext == ".pdf":
        return _extract_pdf_text(file_bytes)
    if ext == ".docx":
        return _extract_docx_text(file_bytes)
    return _extract_pptx_text(file_bytes)


def build_context_docs(
    pdf_text: str,
    messages: list[dict],
    user_id: str = "",
    conversation_id: str = "",
    doc_name: str = "",
) -> list[Document]:
    """Build context documents scoped to the authenticated user's uploaded document and chat history."""
    base_meta = {"user_id": user_id, "conversation_id": conversation_id}
    if pdf_text.strip():
        docs = [
            Document(
                page_content=pdf_text,
                metadata={**base_meta, "source": doc_name or "uploaded_document"},
            )
        ]
    else:
        docs = [
            Document(
                page_content=(
                    "No document (PDF, DOCX, or PPTX) has been uploaded yet in this conversation. "
                    "Respond naturally, warmly, and helpfully to greetings, casual messages, "
                    "and general knowledge questions. If the user asks a college-specific "
                    "question that requires details from a college notice or document (such as exam dates, "
                    "results, holiday schedules, or official circulars), politely inform them "
                    "that no document is uploaded yet and ask them to attach or drag & drop "
                    "a PDF, DOCX, or PPTX file first."
                ),
                metadata=base_meta,
            )
        ]
    if messages:
        recent = messages[-10:]
        history_lines = []
        for msg in recent:
            speaker = "User" if msg["role"] == "user" else "Assistant"
            history_lines.append(f"{speaker}: {msg['content']}")
        docs.append(
            Document(
                page_content="Previous Conversation History (use for follow-up context):\n"
                + "\n".join(history_lines),
                metadata=base_meta,
            )
        )
    return docs


# -----------------------------------------------------------------------------
# Session state initialisation – ChatManager & toast (per-user chats load after auth)
# -----------------------------------------------------------------------------
if "chat_manager" not in st.session_state:
    st.session_state.chat_manager = ChatManager(api_key=Config.OPENAI_API_KEY)

if "pending_toast" in st.session_state:
    toast_msg, toast_icon = st.session_state.pop("pending_toast")
    st.toast(toast_msg, icon=toast_icon)

# -----------------------------------------------------------------------------
# Custom Dark ChatGPT-like CSS
# -----------------------------------------------------------------------------
st.markdown(
    """
    <style>
    /* Global dark theme polish */
    .stApp {
        background-color: #212121;
        color: #ececec;
    }

    /* Hide Streamlit footer, menu, and bottom-right badges/profile links */
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; display: none !important; }
    [data-testid="stToolbar"],
    [data-testid="stDecoration"],
    [data-testid="stStatusWidget"],
    [data-testid="manage-app-button"],
    [class*="viewerBadge"],
    [class*="profileContainer"],
    [class*="profilePreview"],
    a[href*="streamlit.io/cloud"] {
        display: none !important;
    }

    /* Main container spacing so messages never hide behind fixed bottom input */
    .main .block-container {
        max-width: 860px;
        padding-top: 1.75rem;
        padding-bottom: 7.5rem;
    }

    /* Sidebar styling */
    section[data-testid="stSidebar"] {
        background-color: #171717;
        border-right: 1px solid #2b2b2b;
    }
    section[data-testid="stSidebar"] .stButton > button {
        width: 100%;
        justify-content: flex-start;
        text-align: left;
        border-radius: 10px;
        padding: 0.55rem 0.85rem;
        font-size: 0.9rem;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        border: 1px solid transparent;
        transition: background-color 0.15s ease, border-color 0.15s ease;
    }
    section[data-testid="stSidebar"] .stButton > button[kind="secondary"] {
        background-color: transparent;
        color: #d4d4d8;
    }
    section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {
        background-color: #262626;
        color: #ffffff;
    }
    section[data-testid="stSidebar"] .stButton > button[kind="primary"] {
        background-color: #2f2f2f;
        color: #ffffff;
        border-color: #424242;
        font-weight: 600;
    }

    /* Sidebar user profile card & logout button */
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
        display: flex;
        flex-direction: column;
        min-height: calc(100vh - 4rem);
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > div {
        flex: 1;
        display: flex;
        flex-direction: column;
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"]:has(> .stElementContainer .sidebar-user-footer),
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] > div:has(.sidebar-user-card) {
        margin-top: auto;
        padding-top: 0.75rem;
    }
    .sidebar-user-footer {
        border-top: 1px solid #2b2b2b;
        padding-top: 0.75rem;
    }
    .sidebar-user-card {
        display: flex;
        align-items: center;
        gap: 0.65rem;
        background-color: #1f2026;
        border: 1px solid #2e3039;
        border-radius: 12px;
        padding: 0.58rem 0.72rem;
        margin-bottom: 0.55rem;
    }
    .sidebar-user-avatar {
        width: 34px;
        height: 34px;
        border-radius: 50%;
        background: linear-gradient(135deg, #10a37f, #0d8a6a);
        color: #ffffff;
        font-weight: 700;
        font-size: 0.92rem;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .sidebar-user-info {
        min-width: 0;
        flex: 1;
    }
    .sidebar-user-name {
        color: #f4f4f5;
        font-size: 0.87rem;
        font-weight: 600;
        line-height: 1.25;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .sidebar-user-email {
        color: #a1a1aa;
        font-size: 0.75rem;
        line-height: 1.3;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    section[data-testid="stSidebar"] div:has(.sidebar-user-card) .stButton > button {
        justify-content: center !important;
        text-align: center !important;
        background-color: #26272e !important;
        color: #e4e4e7 !important;
        border: 1px solid #3a3b45 !important;
        border-radius: 10px !important;
        font-weight: 500 !important;
        padding: 0.45rem 0.85rem !important;
        transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease !important;
    }
    section[data-testid="stSidebar"] div:has(.sidebar-user-card) .stButton > button:hover {
        background-color: rgba(239, 68, 68, 0.15) !important;
        border-color: rgba(239, 68, 68, 0.48) !important;
        color: #fca5a5 !important;
    }

    /* Chat message bubbles: User on RIGHT, Assistant on LEFT */
    div[data-testid="stChatMessage"] {
        padding: 0.9rem 1.15rem;
        margin-bottom: 0.85rem;
        border-radius: 16px;
        box-shadow: 0 1px 2px rgba(0, 0, 0, 0.25);
        gap: 0.75rem;
    }
    /* Professional avatar styling */
    div[data-testid="stChatMessage"] img,
    div[data-testid="stChatMessage"] [data-testid="stChatMessageAvatarUser"],
    div[data-testid="stChatMessage"] [data-testid="stChatMessageAvatarAssistant"] {
        width: 32px !important;
        height: 32px !important;
        border-radius: 8px !important;
        font-size: 1rem !important;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    div[data-testid="stChatMessage"] [data-testid="stChatMessageAvatarUser"] {
        background-color: #4a90d9 !important;
    }
    div[data-testid="stChatMessage"] [data-testid="stChatMessageAvatarAssistant"] {
        background-color: #10a37f !important;
    }
    div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
        margin-left: auto;
        margin-right: 0;
        max-width: 75%;
        width: fit-content;
        min-width: 120px;
        flex-direction: row-reverse;
        background-color: #2f2f2f;
        border: 1px solid #3f3f46;
        border-radius: 18px 18px 4px 18px;
    }
    div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) div[data-testid="stMarkdownContainer"] {
        text-align: left;
    }
    div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {
        margin-right: auto;
        margin-left: 0;
        max-width: 86%;
        background-color: #1a1b20;
        border: 1px solid #2e3039;
        border-radius: 18px 18px 18px 4px;
    }

    /* Typography inside assistant responses */
    div[data-testid="stChatMessage"] h1,
    div[data-testid="stChatMessage"] h2,
    div[data-testid="stChatMessage"] h3 {
        margin-top: 0.5rem;
        margin-bottom: 0.4rem;
        color: #f4f4f5;
    }
    div[data-testid="stChatMessage"] ul,
    div[data-testid="stChatMessage"] ol {
        padding-left: 1.35rem;
        margin-bottom: 0.6rem;
    }
    div[data-testid="stChatMessage"] p {
        line-height: 1.6;
        margin-bottom: 0.5rem;
    }
    div[data-testid="stChatMessage"] p:last-child {
        margin-bottom: 0;
    }

    /* Fixed bottom chat input styling */
    div[data-testid="stBottom"] {
        background: linear-gradient(180deg, rgba(33,33,33,0) 0%, #212121 28%);
        padding-top: 1rem;
        padding-bottom: 1rem;
    }
    div[data-testid="stChatInput"] {
        max-width: 860px;
        margin: 0 auto;
        background-color: #2f2f2f;
        border: 1px solid #444444;
        border-radius: 24px;
        padding: 0.25rem 0.5rem;
    }

    /* Empty-state welcome card */
    .welcome-card {
        text-align: center;
        padding: 3rem 1.5rem 2rem 1.5rem;
        color: #b4b4b4;
    }
    .welcome-card h2 {
        color: #ffffff;
        margin-bottom: 0.5rem;
        font-weight: 600;
    }
    .pdf-pill {
        display: inline-block;
        background-color: #2a2b32;
        border: 1px solid #3f3f46;
        color: #d4d4d8;
        font-size: 0.8rem;
        padding: 0.25rem 0.7rem;
        border-radius: 999px;
        margin-bottom: 1rem;
    }

    /* Suggested-question chips */
    .suggestions-heading {
        text-align: center;
        color: #ffffff;
        font-size: 1.5rem;
        font-weight: 600;
        margin-top: 4rem;
        margin-bottom: 1.5rem;
    }
    .suggestions-grid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 0.75rem;
        max-width: 540px;
        margin: 0 auto 2rem auto;
    }
    /* Style the Streamlit buttons inside the grid */
    .suggestions-grid .stButton > button {
        width: 100%;
        background-color: #2a2b32;
        color: #d4d4d8;
        border: 1px solid #3f3f46;
        border-radius: 14px;
        padding: 0.75rem 1rem;
        font-size: 0.88rem;
        text-align: left;
        cursor: pointer;
        transition: background-color 0.15s ease, border-color 0.15s ease;
    }
    .suggestions-grid .stButton > button:hover {
        background-color: #353640;
        border-color: #52525b;
        color: #ffffff;
    }

    /* Login screen styling */
    .login-header {
        text-align: center;
        margin-bottom: 1.25rem;
    }
    .login-brand {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 0.65rem;
        margin-bottom: 0.65rem;
    }
    .login-brand img {
        width: 42px;
        height: 42px;
        border-radius: 10px;
        object-fit: cover;
    }
    .login-brand span {
        font-size: 1.75rem;
        font-weight: 700;
        color: #ffffff;
        letter-spacing: -0.02em;
    }
    .login-welcome-title {
        font-size: 1.2rem;
        font-weight: 600;
        color: #ececec;
        margin-bottom: 0.35rem;
    }
    .login-welcome-sub {
        font-size: 0.92rem;
        color: #a1a1aa;
        line-height: 1.45;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# -----------------------------------------------------------------------------
# Login Gate (Simple Name + Email entry)
# -----------------------------------------------------------------------------
def _get_logo_data_uri() -> str | None:
    if custom_logo_path.is_file():
        try:
            encoded = base64.b64encode(custom_logo_path.read_bytes()).decode("ascii")
            return f"data:image/png;base64,{encoded}"
        except OSError:
            pass
    return None


def _reset_session_context() -> None:
    """Clear per-user session state and query params to prevent cross-user leakage."""
    for key in (
        "chat_sessions",
        "current_chat_id",
        "_pending_delete_cid",
        "_suggested_prompt",
    ):
        st.session_state.pop(key, None)
    if "chat_manager" in st.session_state:
        st.session_state.chat_manager.reset_conversation()
    st.query_params.clear()


def render_login_screen() -> None:
    """Render the centered Edusarthi AI login & registration screen."""
    st.markdown(
        """
        <style>
        section[data-testid="stSidebar"],
        [data-testid="collapsedControl"] {
            display: none !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    logo_uri = _get_logo_data_uri()
    logo_html = f'<img src="{logo_uri}" alt="Edusarthi AI logo" />' if logo_uri else '<span style="font-size:2rem;">🎓</span>'

    _, center_col, _ = st.columns([1, 1.4, 1])
    with center_col:
        st.markdown(
            f"""
            <div class="login-header">
                <div class="login-brand">
                    {logo_html}
                    <span>Edusarthi AI</span>
                </div>
                <div class="login-welcome-title">Welcome to Edusarthi AI</div>
                <div class="login-welcome-sub">
                    Your smart college notice &amp; document assistant.<br/>
                    Sign in or create a private account to continue.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        tab_login, tab_register = st.tabs(["Login", "Create Account"])

        with tab_login:
            with st.form("login_form", clear_on_submit=False):
                login_email = st.text_input("Email Address", placeholder="e.g. sandeep@gmail.com")
                login_password = st.text_input("Password", type="password", placeholder="Enter your password")
                login_submit = st.form_submit_button(
                    "Login to Edusarthi AI",
                    type="primary",
                    use_container_width=True,
                )

            if login_submit:
                user, err = db.authenticate_user(login_email, login_password)
                if err:
                    st.error(err)
                else:
                    _reset_session_context()
                    st.session_state.logged_in_user = user
                    st.session_state.pending_toast = (f"Welcome back, {user['name']}!", "👋")
                    st.rerun()

        with tab_register:
            with st.form("register_form", clear_on_submit=False):
                reg_name = st.text_input("Full Name", placeholder="e.g. Sandeep Kumar")
                reg_email = st.text_input("Email Address", placeholder="e.g. sandeep@gmail.com")
                reg_password = st.text_input("Password", type="password", placeholder="At least 6 characters")
                reg_confirm = st.text_input("Confirm Password", type="password", placeholder="Re-enter password")
                reg_submit = st.form_submit_button(
                    "Create Private Account",
                    type="primary",
                    use_container_width=True,
                )

            if reg_submit:
                if reg_password != reg_confirm:
                    st.error("Passwords do not match.")
                else:
                    user, err = db.register_user(reg_name, reg_email, reg_password)
                    if err:
                        st.error(err)
                    else:
                        _reset_session_context()
                        st.session_state.logged_in_user = user
                        st.session_state.pending_toast = (f"Account created! Welcome, {user['name']}!", "🎉")
                        st.rerun()


if not st.session_state.get("logged_in_user"):
    render_login_screen()
    st.stop()

logged_in_user = st.session_state["logged_in_user"]
user_id = logged_in_user["id"]

# Load ONLY this authenticated user's conversations from SQLite
st.session_state.chat_sessions = db.list_user_conversations(user_id)
requested_id = st.query_params.get("chat")
if requested_id and db.get_conversation(requested_id, user_id) is not None:
    st.session_state.current_chat_id = requested_id
elif (
    "current_chat_id" not in st.session_state
    or st.session_state.current_chat_id not in st.session_state.chat_sessions
):
    if st.session_state.chat_sessions:
        latest_id = max(
            st.session_state.chat_sessions,
            key=lambda cid: st.session_state.chat_sessions[cid].get("updated_at", 0),
        )
        st.session_state.current_chat_id = latest_id
    else:
        create_new_session(user_id)

current_chat_id = st.session_state.current_chat_id
current_chat = st.session_state.chat_sessions[current_chat_id]

# -----------------------------------------------------------------------------
# Left Sidebar – New Chat + Saved Chat History
# -----------------------------------------------------------------------------
with st.sidebar:
    col_logo, col_title = st.columns([0.18, 0.82], gap="small")
    with col_logo:
        st.image(custom_logo_path, width=32)
    with col_title:
        st.markdown(
            "<h2 style='margin:0; padding-top:2px; font-size:1.35rem; line-height:1.2; white-space:nowrap;'>Edusarthi AI</h2>",
            unsafe_allow_html=True,
        )

    if st.button("➕ New Chat", key="new_chat_btn", use_container_width=True):
        create_new_session(user_id)
        st.rerun()

    st.markdown("---")
    st.caption("Chat History")

    # --- Deletion confirmation bar (renders above the chat list) ---
    _pending_del = st.session_state.get("_pending_delete_cid")
    if _pending_del and _pending_del in st.session_state.chat_sessions:
        _del_title = st.session_state.chat_sessions[_pending_del].get("title") or DEFAULT_NEW_TITLE
        st.warning(f"Delete **{_del_title}**?", icon="⚠️")
        c_yes, c_no = st.columns(2)
        with c_yes:
            if st.button("🗑 Yes, delete", key="confirm_del_yes", use_container_width=True):
                db.delete_conversation(_pending_del, user_id)
                st.session_state.chat_sessions = db.list_user_conversations(user_id)
                if st.session_state.current_chat_id == _pending_del:
                    if st.session_state.chat_sessions:
                        new_id = max(
                            st.session_state.chat_sessions,
                            key=lambda c: st.session_state.chat_sessions[c].get("updated_at", 0),
                        )
                        st.session_state.current_chat_id = new_id
                        st.query_params["chat"] = new_id
                    else:
                        create_new_session(user_id)
                st.session_state.pop("_pending_delete_cid", None)
                st.rerun()
        with c_no:
            if st.button("Cancel", key="confirm_del_no", use_container_width=True):
                st.session_state.pop("_pending_delete_cid", None)
                st.rerun()
    elif _pending_del:
        # stale reference — clear it
        st.session_state.pop("_pending_delete_cid", None)

    sorted_ids = sorted(
        st.session_state.chat_sessions.keys(),
        key=lambda cid: st.session_state.chat_sessions[cid].get("updated_at", 0),
        reverse=True,
    )

    for cid in sorted_ids:
        sess = st.session_state.chat_sessions[cid]
        title = sess.get("title") or DEFAULT_NEW_TITLE
        is_active = cid == st.session_state.current_chat_id
        btn_type = "primary" if is_active else "secondary"

        # Compact row: chat title + tiny delete button (hidden until hover on desktop)
        col_title, col_menu = st.columns([0.88, 0.12], gap="small")
        with col_title:
            if st.button(f"💬 {title}", key=f"hist_{cid}", type=btn_type, use_container_width=True):
                if not is_active and db.get_conversation(cid, user_id) is not None:
                    st.session_state.current_chat_id = cid
                    st.query_params["chat"] = cid
                    st.rerun()
        with col_menu:
            if st.button("⋮", key=f"menu_{cid}", help="Delete this chat"):
                st.session_state._pending_delete_cid = cid
                st.rerun()

    with st.container():
        safe_name = html.escape(logged_in_user["name"])
        safe_email = html.escape(logged_in_user["email"])
        initial = html.escape((logged_in_user["name"].strip()[:1] or "U").upper())
        st.markdown(
            f"""
            <div class="sidebar-user-footer">
                <div class="sidebar-user-card">
                    <div class="sidebar-user-avatar">{initial}</div>
                    <div class="sidebar-user-info">
                        <div class="sidebar-user-name">{safe_name}</div>
                        <div class="sidebar-user-email" title="{safe_email}">{safe_email}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("🚪 Logout", key="logout_btn", use_container_width=True):
            st.session_state.pop("logged_in_user", None)
            _reset_session_context()
            st.rerun()


# -----------------------------------------------------------------------------
# Main Chat Area
# -----------------------------------------------------------------------------
if current_chat.get("pdf_name"):
    safe_pdf_name = html.escape(current_chat["pdf_name"])
    st.markdown(
        f'<div class="pdf-pill">📄 Active Notice: {safe_pdf_name}</div>',
        unsafe_allow_html=True,
    )

# -------------------------------------------------------------------------
# Suggested Questions – shown only when conversation has no messages yet
# -------------------------------------------------------------------------
if not current_chat["messages"]:
    safe_user_name = html.escape(logged_in_user["name"])
    st.markdown(
        f'<div class="suggestions-heading">Welcome, {safe_user_name}! How can I help you today?</div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="suggestions-grid">', unsafe_allow_html=True)
    cols = st.columns(2)
    for idx, question in enumerate(SUGGESTED_QUESTIONS):
        with cols[idx % 2]:
            if st.button(question, key=f"suggestion_{idx}", use_container_width=True):
                st.session_state._suggested_prompt = question
                st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)

for idx, msg in enumerate(current_chat["messages"]):
    role = "assistant" if msg["role"] == "assistant" else "user"
    avatar = ASSISTANT_AVATAR if role == "assistant" else USER_AVATAR
    # Layout: message bubble and a tiny delete button side by side
    col_msg, col_btn = st.columns([0.96, 0.04], gap="small")
    with col_msg:
        with st.chat_message(role, avatar=avatar):
            st.markdown(msg["content"])
    with col_btn:
        if st.button("✖", key=f"del_{idx}", help="Delete this message"):
            db.delete_message_at(current_chat_id, user_id, idx)
            st.rerun()

# -----------------------------------------------------------------------------
# Handle suggested-question click (injected as a pending prompt)
# -----------------------------------------------------------------------------
if "_suggested_prompt" in st.session_state:
    _sq = st.session_state.pop("_suggested_prompt")
    # Strip the leading emoji for a cleaner query
    _sq_clean = re.sub(r"^[^\w]+", "", _sq).strip()

    if not current_chat["messages"] or current_chat.get("title") == DEFAULT_NEW_TITLE:
        db.update_conversation_title(current_chat_id, user_id, generate_chat_title(_sq_clean))

    db.add_message(current_chat_id, user_id, "user", _sq_clean)

    with st.chat_message("user", avatar=USER_AVATAR):
        st.markdown(_sq_clean)

    doc_record = db.get_conversation_document(current_chat_id, user_id)
    doc_text = doc_record["extracted_text"] if doc_record else ""
    doc_name = doc_record["filename"] if doc_record else ""

    with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
        with st.spinner("Thinking…"):
            context_docs = build_context_docs(
                doc_text,
                current_chat["messages"],
                user_id=user_id,
                conversation_id=current_chat_id,
                doc_name=doc_name,
            )
            response = st.session_state.chat_manager.generate_response(
                query=_sq_clean,
                context_docs=context_docs,
            )
            answer = response.get("answer", "(no answer)")
            st.markdown(answer)

    db.add_message(current_chat_id, user_id, "assistant", answer)
    st.rerun()

# -----------------------------------------------------------------------------
# Fixed Bottom Chat Input with Integrated Document Attachment & Drag-and-Drop
# -----------------------------------------------------------------------------
user_input = st.chat_input(
    "Ask a question or drag & drop a PDF, DOCX, or PPTX here…",
    accept_file=True,
    file_type=["pdf", "docx", "pptx"],
    key="chat_input_box",
)

if user_input is not None:
    prompt = (user_input.text or "").strip()
    uploaded_files = user_input.files or []
    should_rerun = False

    # 1. Handle document attachment / drag-and-drop if provided
    if uploaded_files:
        uploaded_file = uploaded_files[0]
        raw_name = getattr(uploaded_file, "name", None) or "uploaded_document"
        safe_name = Path(raw_name).name
        file_size = getattr(uploaded_file, "size", None)
        if file_size is not None and file_size > MAX_PDF_BYTES:
            st.toast("File exceeds the 200 MB limit.", icon="❌")
        else:
            try:
                if hasattr(uploaded_file, "getvalue"):
                    file_bytes = uploaded_file.getvalue()
                else:
                    uploaded_file.seek(0)
                    file_bytes = uploaded_file.read()
            except Exception as upload_err:
                file_bytes = b""
                st.toast(f"Failed to read uploaded file: {upload_err}", icon="❌")

            if file_bytes:
                with st.spinner("Processing document…"):
                    text, err = extract_text_from_uploaded(file_bytes, safe_name)
                if err:
                    st.toast(err, icon="❌")
                else:
                    db.upsert_conversation_document(current_chat_id, user_id, safe_name, text)
                    st.session_state.pending_toast = (f"{safe_name} processed successfully!", "✅")
                    should_rerun = True
            else:
                st.toast("Uploaded file is empty.", icon="❌")

    # 2. Handle user text question in the SAME conversation
    if prompt:
        if not current_chat["messages"] or current_chat.get("title") == DEFAULT_NEW_TITLE:
            db.update_conversation_title(current_chat_id, user_id, generate_chat_title(prompt))

        db.add_message(current_chat_id, user_id, "user", prompt)

        with st.chat_message("user", avatar=USER_AVATAR):
            st.markdown(prompt)

        doc_record = db.get_conversation_document(current_chat_id, user_id)
        doc_text = doc_record["extracted_text"] if doc_record else ""
        doc_name = doc_record["filename"] if doc_record else ""

        with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
            with st.spinner("Thinking…"):
                context_docs = build_context_docs(
                    doc_text,
                    current_chat["messages"],
                    user_id=user_id,
                    conversation_id=current_chat_id,
                    doc_name=doc_name,
                )
                response = st.session_state.chat_manager.generate_response(
                    query=prompt,
                    context_docs=context_docs,
                )
                answer = response.get("answer", "(no answer)")
                st.markdown(answer)

        db.add_message(current_chat_id, user_id, "assistant", answer)
        st.rerun()
    elif should_rerun:
        st.rerun()
