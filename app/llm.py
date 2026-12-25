"""大模型与嵌入模型。"""
import json
import re
import zlib

import numpy as np
from langchain_core.embeddings import Embeddings
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from pydantic import ValidationError

from . import config


class AgentError(Exception):
    """可以直接显示给用户的错误。"""


def get_llm(temperature=0.3):
    if config.missing():
        raise AgentError("还没有配置大模型：请在 .env 里填写 " + "、".join(config.missing()) + "，然后重启。")
    return ChatOpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, model=config.LLM_MODEL,
                      temperature=temperature, timeout=120, max_retries=2)


class LocalEmbeddings(Embeddings):
    """把英文单词和中文相邻两字散列成向量，只反映字面重合。"""
    dim = 1024

    def embed_query(self, text):
        text = text.lower()
        words = re.findall(r"[a-z0-9_]+", text)
        for run in re.findall(r"[\u4e00-\u9fff]+", text):
            words += [run[i:i + 2] for i in range(len(run) - 1)] or [run]
        vector = np.zeros(self.dim)
        for word in words:
            vector[zlib.crc32(word.encode()) % self.dim] += 1
        vector = np.sqrt(vector)
        norm = np.linalg.norm(vector)
        if not norm:                       # 全零向量无法计算余弦相似度
            vector[0] = norm = 1
        return (vector / norm).tolist()

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]


def get_embeddings():
    if not config.EMBED_MODEL:
        return LocalEmbeddings()
    if not config.EMBED_API_KEY or not config.EMBED_BASE_URL:
        raise AgentError("还没有配置嵌入模型的密钥：请在 .env 里填写，或把 EMBED_MODEL 留空改用本地匹配。")
    return OpenAIEmbeddings(base_url=config.EMBED_BASE_URL, api_key=config.EMBED_API_KEY,
                            model=config.EMBED_MODEL, check_embedding_ctx_length=False, chunk_size=10)


def explain(exc):
    """把接口异常翻译成能照着处理的中文提示。"""
    if isinstance(exc, AgentError):
        return str(exc)
    name, text = type(exc).__name__, str(exc)
    if "Authentication" in name or "PermissionDenied" in name:
        return "模型接口拒绝了密钥：请检查 .env 里的密钥，以及它是否开通了所填的模型。"
    if "RateLimit" in name:
        return "模型接口限流或额度已用完：稍后再试，或到平台查看余额。"
    if "NotFound" in name:
        return "模型接口找不到所填的模型：请检查 .env 里的模型名和接口地址。"
    if "Timeout" in name:
        return "模型接口超时：请检查网络后重试。"
    if "Connection" in name:
        return "连不上模型接口：请检查网络和 .env 里的接口地址。"
    return f"出错了（{name}）：{text[:200]}"


async def ask_json(llm, messages, model):
    """让模型输出 JSON 并用 pydantic 校验，不合格时把原因告诉模型重试一次。"""
    messages = list(messages)
    for attempt in range(2):
        reply = await llm.ainvoke(messages)
        try:
            found = re.search(r"\{.*\}", reply.text, re.S)
            return model.model_validate(json.loads(found.group(0) if found else reply.text, strict=False))
        except (ValueError, ValidationError) as exc:
            if attempt:
                raise AgentError("模型连续两次没有按要求的格式输出，请重试或换一个模型。") from exc
            messages += [("ai", reply.text), ("human", f"输出不合格：{str(exc)[:600]}\n请只输出修正后的完整 JSON。")]
