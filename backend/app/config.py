import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")
load_dotenv()

DB_PATH = Path(os.getenv("VOICEBILL_DB_PATH", str(BASE_DIR / "voicebill.db")))
DEFAULT_LANGUAGE = os.getenv("DEFAULT_STT_LANGUAGE", "ta-IN")

LLM_API_KEY = os.getenv("AZURE_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY", "")
LLM_BASE_URL = os.getenv("AZURE_OPENAI_ENDPOINT") or os.getenv("OPENAI_BASE_URL") or None
LLM_MODEL = (
    os.getenv("AZURE_OPENAI_DEPLOYMENT")
    or os.getenv("AZURE_OPENAI_MODEL")
    or os.getenv("LLM_MODEL", "gpt-4o-mini")
)
IS_AZURE = bool(os.getenv("AZURE_OPENAI_ENDPOINT"))
