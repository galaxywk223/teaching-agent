"""配置：全部来自 .env，缺少密钥时网页会给出提示而不是崩溃。"""
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def env(name, default=""):
    return (os.getenv(name) or "").strip() or default


DATA = Path(env("DATA_DIR", str(ROOT / "data")))
DATA.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA / "app.db"

LLM_BASE_URL = env("LLM_BASE_URL")
LLM_API_KEY = env("LLM_API_KEY")
LLM_MODEL = env("LLM_MODEL")


def bailian_key():
    """没填密钥时，沿用百炼 CLI（bl auth login）在本机保存的密钥，且只发往阿里云地址。"""
    if not re.fullmatch(r"https://[\w.-]+\.aliyuncs\.com(/.*)?", LLM_BASE_URL):
        return ""
    try:
        path = Path.home() / ".bailian" / "config.json"
        return json.loads(path.read_text(encoding="utf-8")).get("api_key") or ""
    except (OSError, ValueError):
        return ""


LLM_API_KEY = LLM_API_KEY or bailian_key()
EMBED_MODEL = env("EMBED_MODEL")
EMBED_BASE_URL = env("EMBED_BASE_URL", LLM_BASE_URL)
# 换了嵌入平台就必须单独填密钥，避免把大模型的密钥发给别家。
EMBED_API_KEY = env("EMBED_API_KEY", LLM_API_KEY if EMBED_BASE_URL == LLM_BASE_URL else "")
MILVUS_URI = env("MILVUS_URI", str(DATA / "milvus.db"))
PORT = int(env("PORT", "8765"))


def missing():
    values = {"LLM_BASE_URL": LLM_BASE_URL, "LLM_API_KEY": LLM_API_KEY, "LLM_MODEL": LLM_MODEL}
    return [name for name, value in values.items() if not value]
