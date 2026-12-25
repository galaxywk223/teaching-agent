"""检索评测：uv run python eval/run_eval.py。用示例教材比较嵌入模型和本地字面匹配的命中率。

命中标准：前 3 段里含有答案原文。问题有意避开教材用词，用来检验是否理解同义表达。
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import config, ingest, llm  # noqa: E402

QUESTIONS = [
    ("为什么早期的软件项目总是超预算、拖工期？", "软件危机的主要表现"),
    ("做项目之前怎样判断它值不值得做？", "技术可行性、经济可行性"),
    ("一款软件从诞生到报废，哪个阶段最烧钱？", "花费的成本通常也最高"),
    ("客户自己也讲不清想要什么，该选哪种开发方式？", "适合需求模糊"),
    ("哪种开发模型最重视提前发现风险？", "风险驱动"),
    ("Scrum 里谁来决定先做哪个功能？", "产品负责人决定做什么"),
    ("系统响应要快，这属于哪一类需求？", "非功能需求描述系统的性能"),
    ("想了解用户嘴上没说的真实做法，用什么办法？", "现场观察能够发现"),
    ("画数据流图时，两个外部实体能直接连线吗？", "外部实体之间不能直接出现数据流"),
    ("还书逾期才要交罚款，这是什么用例关系？", "两者是扩展关系"),
    ("一个模块直接改另一个模块的内部变量，叫什么？", "内容耦合是指"),
    ("新增功能时不想改动老代码，要遵循哪条原则？", "对扩展开放，对修改封闭"),
    ("年龄限 18 到 60 岁，应该挑哪些临界数字来测？", "刚好等于、刚好大于和刚好小于边界"),
    ("改完代码后，怎样确认没把原来的功能弄坏？", "回归测试"),
    ("操作系统升级后修改软件去配合，算哪类维护？", "适应性维护是使软件适应"),
]


def main():
    lines = ingest.read_lines(ROOT / "samples" / "软件工程基础.md")
    chunks = [(title, text)
              for title, part in ingest.split_chapters(lines, ingest.markdown_heads(lines)) for _, text in ingest.chunk_chapter(part)]
    assert all(any(answer in text for _, text in chunks) for _, answer in QUESTIONS), "有答案不在切片里"
    methods = {"本地字面匹配": llm.LocalEmbeddings()}
    if config.EMBED_MODEL:
        methods[config.EMBED_MODEL] = llm.get_embeddings()
    results = {}
    for name, model in methods.items():
        matrix = np.array(model.embed_documents([f"{title}\n{text}" for title, text in chunks]))
        queries = np.array([model.embed_query(q) for q, _ in QUESTIONS])
        scores = queries @ matrix.T / np.linalg.norm(matrix, axis=1)
        results[name] = [any(answer in chunks[i][1] for i in np.argsort(-row)[:3])
                         for row, (_, answer) in zip(scores, QUESTIONS)]
    print(f"{len(chunks)} 段切片，{len(QUESTIONS)} 个问题，前 3 段命中：")
    for name, hits in results.items():
        print(f"- {name}：{sum(hits)}/{len(hits)}")
        for (question, _), hit in zip(QUESTIONS, hits):
            if not hit:
                print(f"    未命中：{question}")


if __name__ == "__main__":
    main()
