"""上传的教材先成为草稿：后台读取、识别扫描页、列出章节，老师核对后才入库。"""
import shutil
import tempfile
import threading
import uuid
from pathlib import Path

from . import ingest, ocr
from .llm import AgentError, explain

DRAFTS = {}


class Draft:
    def __init__(self, filename):
        ingest.check_type(filename)
        self.id = uuid.uuid4().hex
        self.filename = filename
        self.folder = Path(tempfile.mkdtemp(prefix="teaching-agent-"))
        self.path = self.folder / ("book" + Path(filename).suffix.lower())
        self.cancelled = threading.Event()
        self.pdf, self.chapters, self.missing = None, [], []
        self.status, self.error, self.done, self.total, self.fine = "reading", "", 0, 0, False
        DRAFTS[self.id] = self

    def start(self, work):
        def run():
            try:
                work()
            except Exception as exc:
                self.error = str(exc) if isinstance(exc, AgentError) else explain(exc)
                # 已经读出章节时，识别失败不影响继续使用原来的结果。
                self.status = "ready" if self.chapters else "failed"
            if self.cancelled.is_set():
                shutil.rmtree(self.folder, ignore_errors=True)
        threading.Thread(target=run, daemon=True).start()

    def progress(self, done, total):
        if self.cancelled.is_set():
            raise AgentError("已取消。")
        self.done, self.total = done, total

    def read(self):
        try:
            if self.path.suffix == ".pdf":
                self.pdf = ingest.Pdf(self.path, self.progress)
            else:
                lines = ingest.read_lines(self.path)
        except AgentError:
            raise
        except Exception as exc:
            raise AgentError("文件打不开，可能已损坏或加了密码。") from exc
        if not self.pdf:
            return self.split(lines, ingest.markdown_heads(lines))
        self.missing = self.pdf.scanned
        self.split(*self.pdf.content({}), finish=not (self.missing and ocr.installed()))
        if self.status != "ready" and self.missing:
            self.recognize(self.missing, "ocr")

    def recognize(self, pages, mode):
        self.status, self.error, self.done, self.total = "ocr", "", 0, len(pages)
        blocks = ocr.recognize(self.path, pages, mode, self.cancelled, self.progress)
        if not self.cancelled.is_set():
            self.missing, self.fine = [], len(pages) == len(self.pdf.pages)
            self.split(*self.pdf.content(blocks))

    def split(self, lines, heads, finish=True):
        enough = ingest.characters(lines) >= 50
        self.chapters = ingest.split_chapters(lines, heads) if enough else []
        if finish:
            if not enough and not self.missing:
                raise AgentError("没有读到文字。")
            self.status = "ready"

    def view(self):
        return {"id": self.id, "title": Path(self.filename).stem, "status": self.status, "error": self.error,
                "done": self.done, "total": self.total, "missing": len(self.missing), "fine": self.fine,
                "pdf_pages": len(self.pdf.pages) if self.pdf else 0,
                "ocr_ready": ocr.installed(), "ocr_command": ocr.COMMAND,
                "chapters": [{"title": title, "page": lines[0][0] if lines else None, "chars": ingest.characters(lines),
                              "start": " ".join(" ".join(t for _, t in lines[1:12]).split())[:60]}
                             for title, lines in self.chapters]}

    def save(self, title, picked):
        """picked 是 [(章节标题, [原章节序号])]，合并的章节有多个序号，跳过的不出现。"""
        used = [i for _, parts in picked for i in parts]
        if self.status != "ready" or not used or len(set(used)) != len(used) or not all(0 <= i < len(self.chapters) for i in used):
            raise AgentError("章节已经变化，请重新核对。")
        book_id = ingest.add_book(title, self.filename, [
            (name, [line for i in parts for line in self.chapters[i][1]]) for name, parts in picked])
        self.discard()
        return book_id

    def discard(self):
        DRAFTS.pop(self.id, None)
        self.cancelled.set()
        shutil.rmtree(self.folder, ignore_errors=True)
