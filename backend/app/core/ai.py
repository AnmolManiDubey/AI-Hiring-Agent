import os

from dotenv import load_dotenv
from groq import Groq

load_dotenv()


def groq_client():
    key = os.getenv("GROQ_API_KEY", "").strip()
    return Groq(api_key=key, timeout=8.0, max_retries=0) if key else None


def groq_model():
    return os.getenv("GROQ_MODEL", "").strip() or "openai/gpt-oss-20b"
