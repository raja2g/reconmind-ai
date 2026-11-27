from __future__ import annotations
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')

def project_path(key: str, default: str) -> Path:
    value = Path(os.getenv(key, default))
    return value if value.is_absolute() else ROOT / value

DB_PATH = project_path('RECONMIND_DB', 'data/reconmind.db')
CHROMA_PATH = project_path('RECONMIND_CHROMA', 'data/chroma')
KNOWLEDGE_DIR = ROOT / 'knowledge_base'
CONFIG_PATH = ROOT / 'config' / 'reconciliation.json'
MODEL = os.getenv('OPENAI_MODEL', 'gpt-4.1-mini')
EMBEDDING_MODEL = os.getenv('OPENAI_EMBEDDING_MODEL', 'text-embedding-3-small')

def has_cloud_key() -> bool:
    return bool(os.getenv('OPENAI_API_KEY', '').strip())

def demo_analysis_mode() -> bool:
    return os.getenv('DEMO_ANALYSIS_MODE', '0') == '1'
