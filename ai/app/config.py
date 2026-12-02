"""실행 설정. 키와 모델은 .env 에서만 읽는다 (NF3001)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND / ".env")
load_dotenv(BACKEND.parent / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", BACKEND / "data"))
DB_PATH = DATA_DIR / "planner.db"

CHAT_MODEL = os.getenv("CHAT_MODEL", "gpt-4.1-mini")
REPLAN_LIMIT = int(os.getenv("REPLAN_LIMIT", "3"))          # NF3004 재계획 상한
LOGGING_AGENT_ENABLED = os.getenv("LOGGING_AGENT_ENABLED", "true").lower() != "false"
FRONT_ORIGINS = [o.strip() for o in os.getenv(
    "FRONT_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500").split(",") if o.strip()]


def llm_key() -> str:
    return os.getenv("OPENAI_API_KEY", "").strip()


def llm_base_url() -> str | None:
    return os.getenv("OPENAI_BASE_URL", "").strip() or None
