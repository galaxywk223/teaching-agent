"""MCP 服务：把教材检索封装成标准工具。

本程序的 Agent 通过 MCP 客户端调用它；其他支持 MCP 的智能体也可以连接 http://127.0.0.1:8765/mcp/ 。
"""
import asyncio
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from . import db, vectors

mcp = FastMCP("teaching-agent", instructions="查询本机教材知识库。先列出教材和章节，再检索原文。")


def with_location(chunks):
    for c in chunks:
        c["location"] = f"《{c.pop('book')}》{c.pop('chapter')}" + (f" 第 {c['page']} 页" if c["page"] else "")
        del c["page"]
    return chunks


SELECT = ("SELECT c.id, c.page, c.text, h.title AS chapter, b.title AS book FROM chunks c "
          "JOIN chapters h ON h.id = c.chapter_id JOIN books b ON b.id = c.book_id ")


@mcp.tool
def list_books() -> list[dict]:
    """列出知识库里的全部教材。"""
    return db.rows("SELECT id, title FROM books ORDER BY id")


@mcp.tool
def list_chapters(book_id: Annotated[int, Field(description="教材 id")]) -> list[dict]:
    """列出一本教材的章节。"""
    return db.rows("SELECT id, seq, title FROM chapters WHERE book_id = ? ORDER BY seq", (book_id,))


@mcp.tool
async def search_textbook(
    book_id: Annotated[int, Field(description="教材 id")],
    query: Annotated[str, Field(description="要查的内容，写成完整的短语或问题")],
    chapter_ids: Annotated[list[int] | None, Field(description="只在这些章节里查，留空则查整本")] = None,
    top_k: Annotated[int, Field(ge=1, le=20, description="返回几段")] = 6,
) -> list[dict]:
    """按语义检索教材原文，返回最相关的片段、位置和相似度。"""
    hits = await asyncio.to_thread(vectors.search, book_id, query, chapter_ids, top_k)
    if not hits:
        return []
    marks = ",".join("?" * len(hits))
    found = {c["id"]: c for c in with_location(db.rows(SELECT + f"WHERE c.id IN ({marks})", [h[0] for h in hits]))}
    return [found[i] | {"score": round(score, 3)} for i, score in hits if i in found]


@mcp.tool
def read_chapter(
    chapter_id: Annotated[int, Field(description="章节 id")],
    limit: Annotated[int, Field(ge=1, le=60, description="最多返回几段，超出时均匀抽取")] = 20,
) -> list[dict]:
    """按原文顺序读取一章，用于需要覆盖整章的任务。"""
    chunks = with_location(db.rows(SELECT + "WHERE c.chapter_id = ? ORDER BY c.seq", (chapter_id,)))
    if len(chunks) > limit:
        chunks = [chunks[i * len(chunks) // limit] for i in range(limit)]
    return chunks
