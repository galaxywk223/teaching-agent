"""网页服务。启动：uv run python -m app.main"""
import asyncio
import json
import re
import shutil
import tempfile
import threading
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote, urlsplit

import uvicorn
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, db, export, ingest, skills, vectors
from .agent import Run
from .llm import AgentError, explain
from .mcp_server import mcp

MAX_UPLOAD = 100 * 1024 * 1024
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
SAMPLE = config.ROOT / "samples" / "软件工程基础.md"
mcp_app = mcp.http_app(path="/")


@asynccontextmanager
async def lifespan(app):
    db.init()
    skills.load()
    async with mcp_app.lifespan(app):
        yield
    vectors.close()


app = FastAPI(title="教学辅助 Agent", lifespan=lifespan)


@app.middleware("http")
async def local_only(request: Request, call_next):
    """只接受本机网页的请求，防止其他网站借浏览器操作本机数据。"""
    origin = request.headers.get("origin")
    if request.url.hostname not in LOCAL_HOSTS or origin and urlsplit(origin).hostname not in LOCAL_HOSTS:
        return JSONResponse({"detail": "只允许从本机访问"}, 403)
    return await call_next(request)


@app.exception_handler(AgentError)
async def agent_error(_, exc):
    return JSONResponse({"detail": str(exc)}, 400)


def need(row, what):
    if not row:
        raise HTTPException(404, f"{what}不存在，可能已被删除。")
    return row


@app.get("/api/status")
def status():
    return {"missing": config.missing(), "model": config.LLM_MODEL,
            "embedding": config.EMBED_MODEL or "本地字面匹配",
            "vector_store": "Milvus" if config.MILVUS_URI.startswith("http") else "Milvus Lite",
            "skills": [vars(s) for s in skills.load().values()]}


@app.get("/api/books")
def list_books():
    books = db.rows("SELECT b.id, b.title, b.created_at, (SELECT count(*) FROM chunks WHERE book_id = b.id) AS chunks "
                    "FROM books b ORDER BY b.id DESC")
    for book in books:
        book["chapters"] = db.rows("SELECT id, title FROM chapters WHERE book_id = ? ORDER BY seq", (book["id"],))
    return books


async def store(path, filename):
    try:
        return {"id": await asyncio.to_thread(ingest.add_book, path, filename)}
    except AgentError:
        raise
    except Exception as exc:
        raise AgentError(explain(exc)) from exc


@app.post("/api/books")
async def upload_book(file: UploadFile):
    name = Path((file.filename or "").replace("\\", "/")).name
    if (file.size or 0) > MAX_UPLOAD:
        raise AgentError("文件超过 100 MB。")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / ("book" + Path(name).suffix.lower())
        with path.open("wb") as out:
            await asyncio.to_thread(shutil.copyfileobj, file.file, out)
        return await store(path, name)


@app.post("/api/books/sample")
async def add_sample():
    return await store(SAMPLE, SAMPLE.name)


@app.delete("/api/books/{book_id}")
def delete_book(book_id: int):
    ingest.delete_book(book_id)
    return {"ok": True}


class RunRequest(BaseModel):
    book_id: int
    request: str = Field(min_length=1, max_length=2000)
    skill: str | None = None
    chapter_ids: list[int] = []
    previous_id: int | None = None


@app.post("/api/runs")
async def create_run(body: RunRequest):
    if config.missing():
        raise AgentError("还没有配置大模型：请在 .env 里填写 " + "、".join(config.missing()) + "，然后重启。")
    book = need(db.one("SELECT id, title FROM books WHERE id = ?", (body.book_id,)), "教材")
    if body.skill and body.skill not in skills.load():
        raise AgentError("没有这个技能。")
    run = Run(book, body.request.strip(), body.skill, body.chapter_ids, body.previous_id)

    async def stream():
        async for event in run.events():
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/runs")
def list_runs():
    return db.rows("SELECT r.id, r.book_id, r.book_title, r.request, r.skill, r.status, r.created_at, d.title "
                   "FROM runs r LEFT JOIN documents d ON d.run_id = r.id ORDER BY r.id DESC LIMIT 200")


@app.get("/api/runs/{run_id}")
def get_run(run_id: int):
    run = need(db.one("SELECT * FROM runs WHERE id = ?", (run_id,)), "记录")
    run["steps"] = db.rows("SELECT title, detail FROM steps WHERE run_id = ? ORDER BY seq", (run_id,))
    run["document"] = db.one("SELECT id, kind, title, markdown FROM documents WHERE run_id = ?", (run_id,))
    if run["document"]:
        run["citations"] = db.rows("SELECT num, location, text FROM citations WHERE document_id = ? ORDER BY num",
                                   (run["document"]["id"],))
    return run


@app.delete("/api/runs/{run_id}")
def delete_run(run_id: int):
    db.run("DELETE FROM runs WHERE id = ?", (run_id,))
    return {"ok": True}


@app.get("/api/documents/{document_id}/export")
def export_document(document_id: int, answers: bool = True):
    document = need(db.one("SELECT * FROM documents WHERE id = ?", (document_id,)), "文档")
    citations = db.rows("SELECT * FROM citations WHERE document_id = ? ORDER BY num", (document_id,))
    name = re.sub(r'[\\/:*?"<>|\s]+', " ", document["title"]).strip() or "文档"
    if document["kind"] == "exam":
        name += "（含答案）" if answers else "（学生卷）"
    return Response(export.to_docx(document, citations, answers),
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}.docx"})


app.mount("/mcp", mcp_app)
app.mount("/", StaticFiles(directory=config.ROOT / "web", html=True))


def main():
    url = f"http://127.0.0.1:{config.PORT}"
    print(f"教学辅助 Agent：{url}  （按 Ctrl+C 停止）")
    if config.env("OPEN_BROWSER", "1") != "0":
        threading.Timer(1.5, webbrowser.open, (url,)).start()
    uvicorn.run(app, host="127.0.0.1", port=config.PORT, log_level="warning")


if __name__ == "__main__":
    main()
