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
from langchain_core.documents import Document
from PIL import Image

from src.chat import ChatManager
from src.config import Config

# -----------------------------------------------------------------------------
# Streamlit page configuration
# -----------------------------------------------------------------------------
# -----------------------------------------------------------------------------
# Custom logo preparation (resize to 32x32)
# -----------------------------------------------------------------------------
logo_src = Path(r"C:/Users/DELL/.gemini/antigravity/brain/0b595f73-38c4-4ce1-a536-3f568eba608f/.user_uploaded/media_1795869066756_3f9ee8ef.jpg")
custom_logo_path = Path(__file__).resolve().parent / "static" / "logo_small.png"
if not custom_logo_path.is_file():
    if logo_src.is_file():
        img = Image.open(logo_src).convert("RGBA")
        img = img.resize((32, 32), Image.LANCZOS)
        img.save(custom_logo_path)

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
    /* ---- Compact chat-history rows (desktop + mobile) ---- */
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([data-testid="stPopover"]) {
        flex-wrap: nowrap !important;
        align-items: center !important;
        gap: 0.2rem !important;
        margin-bottom: -0.35rem !important;
    }
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([data-testid="stPopover"]) > [data-testid="stColumn"]:first-child {
        flex: 1 1 auto !important;
        min-width: 0 !important;
        width: auto !important;
    }
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([data-testid="stPopover"]) > [data-testid="stColumn"]:last-child {
        flex: 0 0 32px !important;
        min-width: 32px !important;
        width: 32px !important;
    }
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([data-testid="stPopover"]) .stButton > button {
        padding: 0.3rem 0.5rem !important;
        min-height: 2rem !important;
        justify-content: flex-start !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
        white-space: nowrap !important;
    }
    section[data-testid="stSidebar"] [data-testid="stPopover"] > button {
        padding: 0.25rem 0.3rem !important;
        min-height: 2rem !important;
        border: none !important;
        background: transparent !important;
    }
    /* Desktop: reveal ⋮ menu on hover or focus */
    @media (hover: hover) {
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([data-testid="stPopover"]) > [data-testid="stColumn"]:last-child {
            opacity: 0;
            transition: opacity 0.15s ease;
        }
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([data-testid="stPopover"]):hover > [data-testid="stColumn"]:last-child,
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([data-testid="stPopover"]):focus-within > [data-testid="stColumn"]:last-child {
            opacity: 1;
        }
    }
    /* Touch devices: keep compact inline ⋮ accessible without extra row */
    @media (hover: none) {
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([data-testid="stPopover"]) > [data-testid="stColumn"]:last-child {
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
SESSIONS_FILE = Path(__file__).resolve().parent / "chat_sessions.json"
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
    "📄 Summarize my uploaded PDF",
    "📅 What are the important dates?",
    "📝 What is the exam schedule?",
    "🎓 What are the key instructions for students?",
]


def load_persisted_store() -> dict:
    """Load saved chat sessions from disk."""
    if SESSIONS_FILE.exists():
        try:
            with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("sessions"), dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"active_chat_id": None, "sessions": {}}


def save_persisted_store(sessions: dict, active_chat_id: str | None) -> None:
    """Persist chat sessions to disk so they survive page refreshes."""
    try:
        payload = {"active_chat_id": active_chat_id, "sessions": sessions}
        with open(SESSIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def create_new_session() -> str:
    """Create a new empty conversation and return its ID."""
    chat_id = str(uuid.uuid4())[:8]
    st.session_state.chat_sessions[chat_id] = {
        "title": DEFAULT_NEW_TITLE,
        "messages": [],
        "pdf_text": "",
        "pdf_name": "",
        "updated_at": time.time(),
    }
    st.session_state.current_chat_id = chat_id
    st.query_params["chat"] = chat_id
    save_persisted_store(st.session_state.chat_sessions, chat_id)
    return chat_id


# -----------------------------------------------------------------------------
# Helper: extract text (PDF -> plain text, with OCR fallback)
# -----------------------------------------------------------------------------
def extract_text_from_uploaded(file_bytes: bytes) -> tuple[str, str | None]:
    """Return extracted text and optional error message.
    Attempts fast text extraction with PyPDF2, then PyMuPDF text extraction,
    and finally falls back to OCR for scanned/image PDFs.
    """
    if not file_bytes:
        return "", "Uploaded PDF file is empty."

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


def build_context_docs(pdf_text: str, messages: list[dict]) -> list[Document]:
    """Build context documents from PDF content (or conversational guidance) and chat history."""
    if pdf_text.strip():
        docs = [Document(page_content=pdf_text)]
    else:
        docs = [
            Document(
                page_content=(
                    "No college notice PDF has been uploaded yet in this conversation. "
                    "Respond naturally, warmly, and helpfully to greetings, casual messages, "
                    "and general knowledge questions. If the user asks a college-specific "
                    "question that requires details from a college notice (such as exam dates, "
                    "results, holiday schedules, or official circulars), politely inform them "
                    "that no notice PDF is uploaded yet and ask them to attach or drag & drop "
                    "the PDF first."
                )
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
                + "\n".join(history_lines)
            )
        )
    return docs


# -----------------------------------------------------------------------------
# Session state initialisation – persisted across reruns & browser refreshes
# -----------------------------------------------------------------------------
if "chat_manager" not in st.session_state:
    st.session_state.chat_manager = ChatManager(api_key=Config.OPENAI_API_KEY)

if "chat_sessions" not in st.session_state:
    persisted = load_persisted_store()
    st.session_state.chat_sessions = persisted["sessions"]
    requested_id = st.query_params.get("chat") or persisted.get("active_chat_id")
    if requested_id and requested_id in st.session_state.chat_sessions:
        st.session_state.current_chat_id = requested_id
    elif st.session_state.chat_sessions:
        latest_id = max(
            st.session_state.chat_sessions,
            key=lambda cid: st.session_state.chat_sessions[cid].get("updated_at", 0),
        )
        st.session_state.current_chat_id = latest_id
    else:
        create_new_session()

if "current_chat_id" not in st.session_state or st.session_state.current_chat_id not in st.session_state.chat_sessions:
    if st.session_state.chat_sessions:
        st.session_state.current_chat_id = next(iter(st.session_state.chat_sessions))
    else:
        create_new_session()

if "pending_toast" in st.session_state:
    toast_msg, toast_icon = st.session_state.pop("pending_toast")
    st.toast(toast_msg, icon=toast_icon)

current_chat = st.session_state.chat_sessions[st.session_state.current_chat_id]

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
    </style>
    """,
    unsafe_allow_html=True,
)

# -----------------------------------------------------------------------------
# Left Sidebar – New Chat + Saved Chat History
# -----------------------------------------------------------------------------
with st.sidebar:
    col_logo, col_title = st.columns([0.15, 0.85])
    with col_logo:
        st.image(custom_logo_path, width=32)
    with col_title:
        st.markdown("<h2 style='margin:0; padding-top:4px;'>Edusarthi AI</h2>", unsafe_allow_html=True)
        if st.button("➕ New Chat", key="new_chat_btn", type="primary", use_container_width=True):
            create_new_session()
            st.rerun()

    st.markdown("---")
    st.caption("Chat History")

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

        # Compact row: chat title + tiny popover menu
        col_title, col_menu = st.columns([0.88, 0.12], gap="small")
        with col_title:
            if st.button(f"💬 {title}", key=f"hist_{cid}", type=btn_type, use_container_width=True):
                if not is_active:
                    st.session_state.current_chat_id = cid
                    st.query_params["chat"] = cid
                    save_persisted_store(st.session_state.chat_sessions, cid)
                    st.rerun()
        with col_menu:
            # Popover acts as contextual menu (click/tap to open)
            with st.popover("⋮", use_container_width=True):
                st.markdown(f"**Delete** _{title}_?")
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("🗑 Yes", key=f"cdel_{cid}", use_container_width=True):
                        del st.session_state.chat_sessions[cid]
                        if st.session_state.current_chat_id == cid:
                            if st.session_state.chat_sessions:
                                new_id = max(
                                    st.session_state.chat_sessions,
                                    key=lambda c: st.session_state.chat_sessions[c].get("updated_at", 0),
                                )
                                st.session_state.current_chat_id = new_id
                                st.query_params["chat"] = new_id
                            else:
                                new_id = create_new_session()
                                st.session_state.current_chat_id = new_id
                                st.query_params["chat"] = new_id
                        save_persisted_store(st.session_state.chat_sessions, st.session_state.current_chat_id)
                        st.rerun()
                with c2:
                    if st.button("Cancel", key=f"ccan_{cid}", use_container_width=True):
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
    st.markdown(
        '<div class="suggestions-heading">How can I help you today?</div>',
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
            # Remove the selected message
            current_chat["messages"].pop(idx)
            current_chat["updated_at"] = time.time()
            save_persisted_store(
                st.session_state.chat_sessions,
                st.session_state.current_chat_id,
            )
            st.rerun()

# -----------------------------------------------------------------------------
# Handle suggested-question click (injected as a pending prompt)
# -----------------------------------------------------------------------------
if "_suggested_prompt" in st.session_state:
    _sq = st.session_state.pop("_suggested_prompt")
    # Strip the leading emoji for a cleaner query
    _sq_clean = re.sub(r"^[^\w]+", "", _sq).strip()

    if not current_chat["messages"] or current_chat.get("title") == DEFAULT_NEW_TITLE:
        current_chat["title"] = generate_chat_title(_sq_clean)

    current_chat["messages"].append({"role": "user", "content": _sq_clean})
    current_chat["updated_at"] = time.time()
    save_persisted_store(
        st.session_state.chat_sessions,
        st.session_state.current_chat_id,
    )

    with st.chat_message("user", avatar=USER_AVATAR):
        st.markdown(_sq_clean)

    with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
        with st.spinner("Thinking…"):
            context_docs = build_context_docs(
                current_chat.get("pdf_text", ""),
                current_chat["messages"][:-1],
            )
            response = st.session_state.chat_manager.generate_response(
                query=_sq_clean,
                context_docs=context_docs,
            )
            answer = response.get("answer", "(no answer)")
            st.markdown(answer)

    current_chat["messages"].append({"role": "assistant", "content": answer})
    current_chat["updated_at"] = time.time()
    save_persisted_store(
        st.session_state.chat_sessions,
        st.session_state.current_chat_id,
    )
    st.rerun()

# -----------------------------------------------------------------------------
# Fixed Bottom Chat Input with Integrated PDF Attachment & Drag-and-Drop
# -----------------------------------------------------------------------------
user_input = st.chat_input(
    "Ask a question or drag & drop a PDF notice here…",
    accept_file=True,
    file_type=["pdf"],
    key="chat_input_box",
)

if user_input is not None:
    prompt = (user_input.text or "").strip()
    uploaded_files = user_input.files or []
    should_rerun = False

    # 1. Handle PDF attachment / drag-and-drop if provided
    if uploaded_files:
        uploaded_file = uploaded_files[0]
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
                with st.spinner("Processing PDF notice…"):
                    text, err = extract_text_from_uploaded(file_bytes)
                if err:
                    st.toast(err, icon="❌")
                else:
                    safe_name = Path(uploaded_file.name).name if getattr(uploaded_file, "name", None) else "uploaded_notice.pdf"
                    current_chat["pdf_text"] = text
                    current_chat["pdf_name"] = safe_name
                    current_chat["updated_at"] = time.time()
                    save_persisted_store(
                        st.session_state.chat_sessions,
                        st.session_state.current_chat_id,
                    )
                    st.session_state.pending_toast = ("PDF uploaded and processed successfully!", "✅")
                    should_rerun = True

    # 2. Handle user text question in the SAME conversation
    if prompt:
        if not current_chat["messages"] or current_chat.get("title") == DEFAULT_NEW_TITLE:
            current_chat["title"] = generate_chat_title(prompt)

        current_chat["messages"].append({"role": "user", "content": prompt})
        current_chat["updated_at"] = time.time()
        save_persisted_store(
            st.session_state.chat_sessions,
            st.session_state.current_chat_id,
        )

        with st.chat_message("user", avatar=USER_AVATAR):
            st.markdown(prompt)

        with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
            with st.spinner("Thinking…"):
                context_docs = build_context_docs(
                    current_chat.get("pdf_text", ""),
                    current_chat["messages"][:-1],
                )
                response = st.session_state.chat_manager.generate_response(
                    query=prompt,
                    context_docs=context_docs,
                )
                answer = response.get("answer", "(no answer)")
                st.markdown(answer)

        current_chat["messages"].append({"role": "assistant", "content": answer})
        current_chat["updated_at"] = time.time()
        save_persisted_store(
            st.session_state.chat_sessions,
            st.session_state.current_chat_id,
        )
        st.rerun()
    elif should_rerun:
        st.rerun()
