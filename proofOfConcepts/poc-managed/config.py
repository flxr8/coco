"""All settings in one place, read from .env (same idea as the pure-Python PoC)."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / ".env")
DATA = HERE.parent.parent / "dataset" / "data"


@dataclass(frozen=True)
class Settings:
    documents_path: Path = Path(os.getenv("DOCUMENTS_PATH", DATA / "documents.jsonl"))
    chunks_path: Path = Path(os.getenv("CHUNKS_PATH", DATA / "chunks.jsonl"))
    testset_path: Path = Path(os.getenv("TESTSET_PATH", DATA / "testset.jsonl"))
    state_path: Path = HERE / "state.json"  # vector store id + which uploaded file is which page

    api_key: str = os.getenv("OPENAI_API_KEY", "")
    model: str = os.getenv("OPENAI_MODEL", "")
    chunk_max_tokens: int = int(os.getenv("CHUNK_MAX_TOKENS", "800"))
    chunk_overlap_tokens: int = int(os.getenv("CHUNK_OVERLAP_TOKENS", "400"))
    top_k: int = int(os.getenv("TOP_K", "6"))
    min_score: float = float(os.getenv("MIN_SCORE", "0.0"))

    def __repr__(self) -> str:  # never print the API key
        return f"Settings({ {k: ('***' if k == 'api_key' and v else v) for k, v in self.__dict__.items()} })"


settings = Settings()
