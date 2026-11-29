import os
from pathlib import Path
from dotenv import load_dotenv
from typing import Dict, Any

# Load environment variables from .env in project root
env_path = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=env_path)


class Config:
    """
    Configuration class for the application.
    Centralizes all configuration parameters and supports environment variable overrides.
    """
    # API Keys
    # OpenAI API key
    # Load OpenAI API key – Streamlit Secrets take precedence over OS env vars
    try:
        import streamlit as st  # Streamlit is available in the deployed app
        _secret_key = st.secrets.get("OPENAI_API_KEY")
    except Exception:
        _secret_key = None
    OPENAI_API_KEY = _secret_key or os.getenv("OPENAI_API_KEY")
    if not OPENAI_API_KEY:
        raise ValueError(
            "OpenAI API key not found. Set it via Streamlit secrets (OPENAI_API_KEY) or an environment variable."
        )

    # Text chunking parameters
    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "200"))

    # Model settings
    # Load OpenAI model – Streamlit Secrets take precedence over OS env vars
    try:
        import streamlit as st
        _secret_model = st.secrets.get("OPENAI_MODEL")
    except Exception:
        _secret_model = None
    MODEL_NAME = _secret_model or os.getenv("MODEL_NAME", "gpt-5")
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

    # Retrieval settings
    TOP_K = int(os.getenv("TOP_K", "4"))

    # LLM parameters
    LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.7"))
    MAX_TOKENS = int(os.getenv("MAX_TOKENS", "2048"))

    # Memory settings
    MAX_HISTORY_TOKENS = int(os.getenv("MAX_HISTORY_TOKENS", "2000"))

    @classmethod
    def get_llm_params(cls) -> Dict[str, Any]:
        """
        Get LLM parameters as a dictionary for easy configuration.

        Returns:
            Dict[str, Any]: Dictionary of LLM parameters
        """
        return {
            "temperature": cls.LLM_TEMPERATURE,
            "max_output_tokens": cls.MAX_TOKENS,
        }

    @classmethod
    def is_valid(cls) -> bool:
        """
        Check if the configuration is valid (has required API keys).

        Returns:
            bool: True if configuration is valid, False otherwise
        """
        return bool(cls.OPENAI_API_KEY)
