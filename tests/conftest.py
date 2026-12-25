import os
import tempfile

# 测试使用临时数据目录和本地匹配向量，不联网、不花钱、不碰真实数据。
os.environ.update(DATA_DIR=tempfile.mkdtemp(), EMBED_MODEL="", MILVUS_URI="", LLM_API_KEY="test",
                  LLM_BASE_URL="http://127.0.0.1:9/v1", LLM_MODEL="test")
