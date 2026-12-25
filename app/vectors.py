"""向量库（Milvus）。默认 Milvus Lite，设置 MILVUS_URI 后连接 Docker 版。"""
import hashlib
import threading

from pymilvus import DataType, MilvusClient

from . import config, db
from .llm import AgentError, get_embeddings

LOCK = threading.RLock()      # Milvus Lite 要求对同一集合的写入排队
_client = None


def index_key():
    return f"{config.EMBED_MODEL or 'local'}|{config.MILVUS_URI}"


def collection():
    """不同嵌入模型的向量不能混用，各用一个集合。"""
    return "teaching_" + hashlib.md5((config.EMBED_MODEL or "local").encode()).hexdigest()[:8]


def client():
    global _client
    if _client is None:
        try:
            _client = MilvusClient(uri=config.MILVUS_URI)
        except Exception as exc:
            raise AgentError(f"连不上向量库 {config.MILVUS_URI}：如果用的是 Docker 版 Milvus，请先启动它；"
                             "如果是默认的本地文件，请确认没有同时打开两个本程序。") from exc
        if _client.has_collection(collection()):
            _client.load_collection(collection())      # 重新打开后要先加载才能检索
    return _client


def close():
    global _client
    with LOCK:
        if _client is not None:
            _client.close()
            _client = None


def ensure_index(book_id):
    """换过嵌入模型或向量库的教材，在第一次使用时自动重建索引。"""
    with LOCK:
        book = db.one("SELECT index_key FROM books WHERE id = ?", (book_id,))
        if not book:
            raise AgentError("教材不存在，可能已被删除。")
        if book["index_key"] == index_key() and client().has_collection(collection()):
            return
        chunks = db.rows("SELECT c.id, c.chapter_id, c.text, h.title FROM chunks c "
                         "JOIN chapters h ON h.id = c.chapter_id WHERE c.book_id = ? ORDER BY c.id", (book_id,))
        found = get_embeddings().embed_documents([f"{c['title']}\n{c['text']}" for c in chunks])
        if not client().has_collection(collection()):
            schema = client().create_schema(auto_id=False)
            schema.add_field("id", DataType.INT64, is_primary=True)
            schema.add_field("book_id", DataType.INT64)
            schema.add_field("chapter_id", DataType.INT64)
            schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=len(found[0]))
            params = client().prepare_index_params()
            params.add_index("embedding", index_type="FLAT", metric_type="COSINE")
            client().create_collection(collection(), schema=schema, index_params=params,
                                       consistency_level="Strong")
        client().delete(collection(), filter=f"book_id == {int(book_id)}")
        data = [{"id": c["id"], "book_id": book_id, "chapter_id": c["chapter_id"], "embedding": v}
                for c, v in zip(chunks, found)]
        for i in range(0, len(data), 200):
            client().insert(collection(), data[i:i + 200])
        db.run("UPDATE books SET index_key = ? WHERE id = ?", (index_key(), book_id))


def remove(book_id):
    with LOCK:
        if client().has_collection(collection()):
            client().delete(collection(), filter=f"book_id == {int(book_id)}")


def search(book_id, query, chapter_ids=None, top_k=6):
    """返回 [(切片 id, 相似度)]，按相似度从高到低。"""
    ensure_index(book_id)
    vector = get_embeddings().embed_query(query)
    condition = f"book_id == {int(book_id)}"
    if chapter_ids:
        condition += f" and chapter_id in {[int(c) for c in chapter_ids]}"
    with LOCK:
        found = client().search(collection(), data=[vector], limit=top_k, filter=condition)
    return [(hit["id"], hit["distance"]) for hit in found[0]]
