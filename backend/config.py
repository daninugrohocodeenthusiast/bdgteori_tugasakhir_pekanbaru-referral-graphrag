from functools import lru_cache
from pathlib import Path
import os

from dotenv import load_dotenv
from pydantic import BaseModel


BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env", override=True)


class Settings(BaseModel):
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password_kamu"
    neo4j_database: str = "bdgteori"
    gemini_api_key: str = "api_key_gemini_kamu"


@lru_cache
def get_settings() -> Settings:
    return Settings(
        neo4j_uri=os.getenv("NEO4J_URI", "bolt://localhost:7687").strip(),
        neo4j_user=os.getenv("NEO4J_USER", "neo4j").strip(),
        neo4j_password=os.getenv("NEO4J_PASSWORD", "password_kamu").strip(),
        neo4j_database=os.getenv("NEO4J_DATABASE", "bdgteori").strip(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "api_key_gemini_kamu").strip(),
    )