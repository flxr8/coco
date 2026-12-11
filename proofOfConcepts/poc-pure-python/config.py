"""All settings in one place: read from .env, with defaults for everything that isn't secret.

Usage elsewhere:  from config import settings;  settings.top_k
"""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / ".env")  # puts the values from .env into os.environ (does nothing if .env is missing)


def _bool(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes")


@dataclass(frozen=True)  # frozen: settings can't be changed by accident while the program runs
class Settings:
    # data: the shared, frozen dataset (never re-chunked)
    chunks_path: Path = Path(os.getenv("CHUNKS_PATH", HERE.parent.parent / "dataset" / "data" / "chunks.jsonl"))
    testset_path: Path = Path(os.getenv("TESTSET_PATH", HERE.parent.parent / "dataset" / "data" / "testset.jsonl"))

    # database
    database_url: str = os.getenv("DATABASE_URL", "postgresql://coco:coco@localhost:5432/coco")

    # embeddings: the model and the vector size must belong together
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "microsoft/harrier-oss-v1-0.6b")
    embedding_dims: int = int(os.getenv("EMBEDDING_DIMS", "1024"))
    embedding_query_prompt: str = os.getenv("EMBEDDING_QUERY_PROMPT", "web_search_query")  # instruction for questions

    # AI model for answers: no default on purpose, the team decides
    llm_base_url: str = os.getenv("LLM_BASE_URL", "")  # any OpenAI-compatible endpoint (Gemini, Groq, Ollama, ...)
    llm_model: str = os.getenv("LLM_MODEL", "")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    # Thinking time of reasoning models: minimal / low / medium / high; empty = model default (slow).
    llm_reasoning_effort: str = os.getenv("LLM_REASONING_EFFORT", "low")
    # Empty = use the model's default. Google advises keeping Gemini 3 models at their default (1.0).
    temperature: float | None = float(os.environ["TEMPERATURE"]) if os.getenv("TEMPERATURE") else None

    # retrieval
    top_k: int = int(os.getenv("TOP_K", "6"))
    min_score: float = float(os.getenv("MIN_SCORE", "0.55"))  # below this: refuse without calling the AI model
    hybrid: bool = _bool("HYBRID", "false")
    rrf_k: int = int(os.getenv("RRF_K", "60"))

    # logging
    log_dir: Path = Path(os.getenv("LOG_DIR", HERE / "logs"))

    def __repr__(self) -> str:  # never print the API key, e.g. in logs or error messages
        shown = {k: ("***" if k == "llm_api_key" and v else v) for k, v in self.__dict__.items()}
        return f"Settings({shown})"


settings = Settings()

if __name__ == "__main__":  # python config.py  -> show the active settings
    for key, value in vars(settings).items():
        print(f"{key:16} {'***' if key == 'llm_api_key' and value else value}")
