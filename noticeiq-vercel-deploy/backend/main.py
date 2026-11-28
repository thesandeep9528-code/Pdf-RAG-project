import os
import shutil
from pathlib import Path
from typing import List, Dict, Any

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# Import the existing code
from src.chat import ChatManager
from backend.src.config import Config

app = FastAPI()

# Initialise ChatManager (will raise if API key missing)
chat_manager = ChatManager(api_key=Config.OPENAI_API_KEY)

# Directory to temporarily store uploaded PDFs (will be cleared per request)
UPLOAD_DIR = Path(__file__).parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

class ChatRequest(BaseModel):
    query: str
    # In a real deployment the client would send a vector store ID or similar.
    # For simplicity we assume the relevant documents are already loaded in the retriever.

@app.get("/api/health")
async def health_check():
    return {"status": "ok"}

@app.post("/api/upload")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")
    dest_path = UPLOAD_DIR / file.filename
    with dest_path.open('wb') as out_file:
        content = await file.read()
        out_file.write(content)
    # Here you would trigger PDF processing / embedding creation.
    # For this wrapper we simply acknowledge receipt.
    return {"filename": file.filename, "message": "PDF uploaded successfully"}

@app.post("/api/chat")
async def chat_endpoint(request: ChatRequest):
    # In the original Streamlit app the retriever is built from the uploaded PDFs.
    # For this wrapper we assume the retriever is already attached to the ChatManager.
    # If no retriever is set, the manager will fall back to direct generation.
    try:
        # context_docs placeholder – empty list signals direct generation.
        response = chat_manager.generate_response(request.query, context_docs=[])
        return JSONResponse(content=response)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@app.post("/api/summarize")
async def summarize_endpoint(file: UploadFile = File(...)):
    # Re‑use the upload logic then call a summarisation routine if available.
    # Placeholder implementation – returns a simple acknowledgement.
    upload_res = await upload_pdf(file)
    # TODO: invoke a real summarisation function from the existing codebase.
    return {"filename": upload_res["filename"], "summary": "<summary not implemented>"}

@app.get("/api/history")
async def get_history():
    # The original app stores history in a JSON file; expose it if present.
    hist_path = Path(__file__).parent.parent / "pdf-chatbot-rag" / "chat_sessions.json"
    if not hist_path.is_file():
        return {"history": []}
    try:
        import json
        with hist_path.open() as f:
            data = json.load(f)
        return {"history": data}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
