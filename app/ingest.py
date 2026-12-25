"""教材入库：读取文件、识别章节、切片。"""
import logging
import re
import unicodedata
from pathlib import Path

from docx import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from . import db, vectors
from .llm import AgentError

logging.getLogger("pypdf").setLevel(logging.ERROR)
SUFFIXES = {".pdf", ".docx", ".md", ".txt"}
CHAPTER = re.compile(r"^(第\s*([一二三四五六七八九十百零\d]+)\s*[章讲]|Chapter\s+(\d+))[\s:：.、]*(.{0,40})$", re.I)
NUMBERED = re.compile(r"^([一二三四五六七八九十]+)、\s*(\S.{0,40})$")
TOC_LINE = re.compile(r"(\.{3,}|…|·{3,}|\s\d{1,4}\s*$)")
# PDF 抽取的文字常混入部首字符，看着一样但编码不同，会让检索失配。
RADICALS = {c: unicodedata.normalize("NFKC", chr(c)) for c in range(0x2F00, 0x2FD6)}
RADICALS |= str.maketrans("⻔⻚⻓⻅⻋⻢⻛⻥⻄⻆⻝⻩⻉⻜⻘⻰⻬⻮⻣⻤", "门页长见车马风鱼西角食黄贝飞青龙齐齿骨鬼")
SPLITTER = RecursiveCharacterTextSplitter(chunk_size=300, chunk_overlap=45, add_start_index=True, keep_separator="end",
                                          separators=["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""])


def read_lines(path):
    """返回 [(页码或 None, 一行文字)]。"""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        lines = [(n, line) for n, page in enumerate(PdfReader(path).pages, 1)
                 for line in (page.extract_text() or "").splitlines()]
    elif suffix == ".docx":
        lines = []
        for block in Document(str(path)).iter_inner_content():
            if hasattr(block, "rows"):
                lines += [(None, "| " + " | ".join(c.text.strip().replace("\n", " ") for c in row.cells) + " |")
                          for row in block.rows]
            else:
                level = re.match(r"(?:Heading|标题)\s*(\d)", block.style.name if block.style else "")
                lines += [(None, ("#" * int(level[1]) + " " if level else "") + block.text), (None, "")]
    else:
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise AgentError("无法识别文件编码，请另存为 UTF-8 后再上传。")
        lines = [(None, line) for line in text.splitlines()]
    return [(page, line.translate(RADICALS).rstrip()) for page, line in lines]


def split_chapters(lines, has_headings=True):
    """返回 [(章节标题, 该章的行)]。

    优先认「第 X 章」，其次认标题样式，再次认「一、」，都没有就整本算一章。
    PDF 没有标题样式，行首的 # 多半是代码注释，不能当标题。
    """
    marks, numbered, fence, headings = [], [], False, []
    for i, (_, line) in enumerate(lines):
        if line.lstrip().startswith("```"):
            fence = not fence
        if fence:
            continue
        heading = re.match(r"(#{1,6})\s+(.+)", line) if has_headings else None
        text = (heading[2] if heading else line).strip()
        if heading:
            headings.append((i, len(heading[1]), text))
        found = CHAPTER.match(text)
        if found and not TOC_LINE.search(text):
            marks.append((i, found[2] or found[3], " ".join(text.split())))
        found = NUMBERED.match(text)
        if found and not TOC_LINE.search(text):
            numbered.append((i, found[1], text))
    levels = [level for _, level, _ in headings]
    level = next((n for n in range(1, 7) if levels.count(n) >= 2), 0)
    if not marks and not level and len({m[1] for m in numbered}) >= 2:
        marks = numbered
    if marks:
        # 目录、页眉会让同一章出现多次：每章只留正文最长的那次。
        ends = [m[0] for m in marks[1:]] + [len(lines)]
        best = {}
        for (start, number, title), end in zip(marks, ends):
            if number not in best or end - start > best[number][1]:
                best[number] = (start, end - start, title)
        starts = sorted((start, title) for start, _, title in best.values())
    else:
        starts = [(i, text) for i, n, text in headings if n == level]
    if not starts:
        return [("全文", lines)]
    ends = [s[0] for s in starts[1:]] + [len(lines)]
    chapters = [(title, lines[start:end]) for (start, title), end in zip(starts, ends)]
    front = lines[:starts[0][0]]
    if sum(len(line) for _, line in front) > 300:
        chapters.insert(0, ("开头部分", front))
    return chapters


def chunk_chapter(lines):
    """返回 [(页码, 切片文字)]。"""
    text, offsets = "", []
    for page, line in lines:
        offsets.append((len(text), page))
        text += line + "\n"
    chunks = []
    for doc in SPLITTER.create_documents([text]):
        start = doc.metadata["start_index"]
        page = next((p for at, p in reversed(offsets) if at <= start), None)
        if len(re.sub(r"[\W_]", "", doc.page_content)) >= 10:
            chunks.append((page, doc.page_content))
    return chunks


def add_book(path, filename):
    if Path(filename).suffix.lower() not in SUFFIXES:
        raise AgentError("只支持 PDF、Word（.docx）、Markdown 和 TXT。")
    path = Path(path)
    try:
        lines = read_lines(path)
    except AgentError:
        raise
    except Exception as exc:
        raise AgentError("文件打不开，可能已损坏或加了密码。") from exc
    if len(re.sub(r"\s", "", "".join(line for _, line in lines))) < 50:
        raise AgentError("没有读到文字。如果是扫描版 PDF，请先做文字识别（OCR）再上传。")
    with db.connect() as conn:
        book_id = conn.execute("INSERT INTO books (title, filename) VALUES (?, ?)",
                               (Path(filename).stem, filename)).lastrowid
        seq = 0
        for title, part in split_chapters(lines, path.suffix.lower() != ".pdf"):
            chunks = chunk_chapter(part)
            if not chunks:
                continue
            seq += 1
            chapter_id = conn.execute("INSERT INTO chapters (book_id, seq, title) VALUES (?, ?, ?)",
                                      (book_id, seq, title)).lastrowid
            conn.executemany("INSERT INTO chunks (book_id, chapter_id, seq, page, text) VALUES (?, ?, ?, ?, ?)",
                             [(book_id, chapter_id, n, page, text) for n, (page, text) in enumerate(chunks, 1)])
    try:
        vectors.ensure_index(book_id)
    except Exception:
        delete_book(book_id)
        raise
    return book_id


def delete_book(book_id):
    vectors.remove(book_id)
    db.run("DELETE FROM books WHERE id = ?", (book_id,))
