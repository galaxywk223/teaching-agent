"""安装自检：uv run python -m app.check。逐项检查配置、模型、工具调用、嵌入和向量库。"""
import sys
import tempfile
from pathlib import Path

from pymilvus import MilvusClient

from . import config, skills
from .llm import AgentError, explain, get_embeddings, get_llm


def check_config():
    if config.missing():
        raise AgentError(".env 里还没有填写 " + "、".join(config.missing()))
    return f"{len(skills.load())} 个技能"


def check_llm():
    return f"{config.LLM_MODEL} 回复：{get_llm(0).invoke('只回复两个字：正常').text.strip()[:20]}"


def check_tools():
    tool = {"type": "function", "function": {"name": "search", "description": "检索教材", "parameters": {
        "type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}}
    if not get_llm(0).bind_tools([tool]).invoke("请调用 search 工具检索「瀑布模型」").tool_calls:
        raise AgentError("模型没有发起工具调用，请换一个支持工具调用的模型")
    return "支持"


def check_embedding():
    name = config.EMBED_MODEL or "本地字面匹配（未配置嵌入模型）"
    return f"{name}，{len(get_embeddings().embed_query('测试'))} 维"


def check_milvus():
    if config.MILVUS_URI.startswith("http"):
        client = MilvusClient(uri=config.MILVUS_URI, timeout=10)
        client.list_collections()
        client.close()
        return config.MILVUS_URI
    # 用临时文件检查，不影响正在运行的程序。
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        client = MilvusClient(uri=str(Path(folder) / "check.db"))
        client.list_collections()
        client.close()
    return "Milvus Lite"


def main():
    ok = True
    for name, check in (("配置", check_config), ("大模型", check_llm), ("工具调用", check_tools),
                        ("嵌入模型", check_embedding), ("向量库", check_milvus)):
        try:
            print(f"[通过] {name}：{check()}")
        except Exception as exc:
            ok = False
            print(f"[失败] {name}：{explain(exc)}")
    print("全部通过，可以启动：uv run python -m app.main" if ok else "请按提示修正后重新运行自检。")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
