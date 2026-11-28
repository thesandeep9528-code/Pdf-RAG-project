from typing import List, Dict, Any, Optional
import logging
import time
import traceback

from langchain_openai import ChatOpenAI
from langchain_classic.chains import ConversationalRetrievalChain
from langchain_classic.memory import ConversationBufferMemory
from langchain_core.documents import Document
from langchain_core.prompts import PromptTemplate
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from src.config import Config

# ---------------------------------------------------------------------------
# Logging – prints to the Streamlit server console so errors are visible
# ---------------------------------------------------------------------------
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

# ---------------------------------------------------------------------------
# Safety limit: approximate max characters of context we send to the LLM.
# gpt-5-mini supports 272 K tokens (~4 chars/token → ~1 M chars), but we
# leave generous headroom for the system prompt, chat history, and answer.
# ---------------------------------------------------------------------------
_MAX_CONTEXT_CHARS = 600_000  # ~150 K tokens of context


class ChatManager:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.memory = None
        self.chain = None
        self.llm = None
        self._initialize_components()

    def _initialize_components(self):
        self.memory = ConversationBufferMemory(
            memory_key="chat_history",
            return_messages=True,
            output_key="answer",
        )

        if Config.OPENAI_API_KEY:
            self.llm = ChatOpenAI(
                model=Config.MODEL_NAME,
                api_key=Config.OPENAI_API_KEY,
                temperature=Config.LLM_TEMPERATURE,
                max_tokens=Config.MAX_TOKENS,
                request_timeout=120,          # 2-min timeout for large contexts
            )
            logger.info("LLM initialised: model=%s", Config.MODEL_NAME)
        else:
            raise ValueError("OpenAI API key not configured in Config")

    def _create_chain(self, retriever):
        system_template = """You are a helpful assistant that answers questions based on the provided context.
        If you cannot find the answer in the context, acknowledge that and provide general information if possible.
        Always cite your sources when the information comes from the provided context.
        
        Context:
        {context}
        """

        qa_prompt = PromptTemplate(
            input_variables=["context", "question"],
            template=system_template + "\nQuestion: {question}",
        )

        self.chain = ConversationalRetrievalChain.from_llm(
            llm=self.llm,
            retriever=retriever,
            memory=self.memory,
            return_source_documents=True,
            combine_docs_chain_kwargs={"prompt": qa_prompt},
            verbose=False,
        )
        return self.chain

    # ------------------------------------------------------------------
    #  Fallback: direct LLM call with exponential back-off & real logging
    # ------------------------------------------------------------------
    def _fallback_generation(self, query: str, context_text: str):
        """Generate a response by sending context + query directly to the LLM.

        Uses exponential back-off (3 attempts, 2 → 4 → 8 s) and logs every
        failure so the real error is never silently swallowed.
        """
        # Truncate context if it's dangerously large
        if len(context_text) > _MAX_CONTEXT_CHARS:
            logger.warning(
                "Context too large (%d chars); truncating to %d chars",
                len(context_text),
                _MAX_CONTEXT_CHARS,
            )
            context_text = context_text[:_MAX_CONTEXT_CHARS]

        system_prompt = (
            "You are a helpful college-notice assistant. "
            "Answer the user's question based on the following context extracted "
            "from an uploaded PDF notice.  If the context does not contain the "
            "answer, say so honestly.\n\n"
            f"Context:\n{context_text}"
        )

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=query),
        ]

        max_retries = 3
        last_error: Exception | None = None

        for attempt in range(1, max_retries + 1):
            try:
                logger.info(
                    "LLM call attempt %d/%d  (query=%s…)",
                    attempt,
                    max_retries,
                    query[:80],
                )
                response = self.llm.invoke(messages)
                logger.info("LLM call succeeded on attempt %d", attempt)
                return {"answer": response.content, "sources": []}

            except Exception as exc:
                last_error = exc
                logger.error(
                    "LLM call attempt %d/%d FAILED: %s: %s",
                    attempt,
                    max_retries,
                    type(exc).__name__,
                    str(exc)[:500],
                )
                logger.debug(traceback.format_exc())

                if attempt < max_retries:
                    wait = 2 ** attempt          # 2 s, 4 s, 8 s
                    logger.info("Retrying in %ds…", wait)
                    time.sleep(wait)

        # All retries exhausted — return the REAL error, not a generic message
        error_type = type(last_error).__name__ if last_error else "Unknown"
        error_msg = str(last_error)[:300] if last_error else "No details"
        logger.error("All %d LLM attempts failed. Last error: %s: %s",
                     max_retries, error_type, error_msg)

        # Provide a user-friendly but informative message
        if "rate" in error_msg.lower() or "429" in error_msg:
            user_msg = ("⚠️ The AI service is rate-limited right now. "
                        "Please wait a moment and try again.")
        elif "token" in error_msg.lower() or "length" in error_msg.lower():
            user_msg = ("⚠️ The uploaded PDF is too large to process in one go. "
                        "Try asking about a specific section or chapter instead.")
        elif "timeout" in error_msg.lower():
            user_msg = ("⚠️ The request timed out. The PDF may be very large. "
                        "Please try again or ask about a specific part.")
        elif "auth" in error_msg.lower() or "key" in error_msg.lower():
            user_msg = "⚠️ There is an issue with the AI service credentials. Please check your API key."
        else:
            user_msg = (f"⚠️ An error occurred while generating the response "
                        f"({error_type}). Please try again in a few seconds.")

        return {"answer": user_msg, "sources": []}

    # ------------------------------------------------------------------
    #  Main entry point
    # ------------------------------------------------------------------
    def generate_response(self, query: str, context_docs: List[Document]):
        # Brief pause to avoid burst rate-limits
        time.sleep(1)

        context_texts = [doc.page_content for doc in context_docs]
        context_text = "\n".join(context_texts)

        logger.info(
            "generate_response called: query=%s…  context_len=%d chars  chain=%s",
            query[:60],
            len(context_text),
            "active" if self.chain else "None",
        )

        # 1. Try the RAG chain if it has been initialised
        if self.chain:
            try:
                result = self.chain.invoke({"question": query})
                answer = result.get("answer") or result.get("output_text") or ""
                sources = []
                for d in result.get("source_documents", []):
                    md = getattr(d, "metadata", {})
                    sources.append({"text": d.page_content, "metadata": md})
                return {"answer": answer, "sources": sources}
            except Exception as e:
                logger.error("Chain error: %s: %s", type(e).__name__, str(e)[:300])
                logger.debug(traceback.format_exc())
                # Fall through to direct generation

        # 2. Direct generation (always used when no retriever is set)
        logger.info("Using direct LLM generation (no retriever/chain)")
        return self._fallback_generation(query, context_text)

    def set_retriever(self, retriever):
        self._create_chain(retriever)

    def reset_conversation(self):
        if self.memory:
            self.memory.clear()

    def get_conversation_history(self):
        if self.memory:
            return self.memory.chat_memory.messages
        return []