"""教材入库：读取文件、识别章节、切片。"""
import logging
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pdfplumber
from docx import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from . import db, vectors
from .llm import AgentError

for noisy in ("pypdf", "pdfminer"):
    logging.getLogger(noisy).setLevel(logging.ERROR)
SUFFIXES = {".pdf", ".docx", ".md", ".txt"}
CHAPTER = re.compile(r"^(第\s*([一二三四五六七八九十百零\d]+)\s*[章讲]|Chapter\s+(\d+))[\s:：.、]*(.{0,40})$", re.I)
NUMBERED = re.compile(r"^([一二三四五六七八九十]+)、\s*(\S.{0,40})$")
TOC_LINE = re.compile(r"(\.{3,}|…|·{3,}|\s\d{1,4}\s*$)")
# PDF 抽取的文字常混入部首字符，看着一样但编码不同，会让检索失配。
RADICALS = {c: unicodedata.normalize("NFKC", chr(c)) for c in range(0x2F00, 0x2FD6)}
RADICALS |= str.maketrans("⻔⻚⻓⻅⻋⻢⻛⻥⻄⻆⻝⻩⻉⻜⻘⻰⻬⻮⻣⻤", "门页长见车马风鱼西角食黄贝飞青龙齐齿骨鬼")
SPLITTER = RecursiveCharacterTextSplitter(chunk_size=300, chunk_overlap=45, add_start_index=True, keep_separator="end",
                                          separators=["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""])


def clean(text):
    return text.translate(RADICALS).rstrip()


def read_lines(path):
    """读取 Word、Markdown 和 TXT，返回 [(None, 一行文字)]。"""
    if path.suffix.lower() == ".docx":
        lines = []
        for block in Document(str(path)).iter_inner_content():
            if hasattr(block, "rows"):
                lines += ["| " + " | ".join(c.text.strip().replace("\n", " ") for c in row.cells) + " |" for row in block.rows]
            else:
                level = re.match(r"(?:Heading|标题)\s*(\d)", block.style.name if block.style else "")
                lines += [("#" * int(level[1]) + " " if level else "") + block.text, ""]
    else:
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                lines = raw.decode(encoding).splitlines()
                break
            except UnicodeDecodeError:
                continue
        else:
            raise AgentError("无法识别文件编码，请另存为 UTF-8 后再上传。")
    return [(None, clean(line)) for line in lines]


def markdown_heads(lines):
    """标题统一表示为 [(行号, 级别, 文字)]，级别越小越大。"""
    heads, fence = [], False
    for i, (_, line) in enumerate(lines):
        if line.lstrip().startswith("```"):
            fence = not fence
        found = None if fence else re.match(r"(#{1,6})\s+(.+)", line)
        if found:
            heads.append((i, len(found[1]), found[2].strip()))
    return heads


# ---- PDF ----

class Pdf:
    """逐页文字、扫描页和标题。标题优先取书签，没有书签就看字号。"""

    def __init__(self, path, progress=lambda done, total: None):
        self.pages, self.scanned, rows, amount = {}, [], [], Counter()
        with pdfplumber.open(path) as pdf:
            for n, page in enumerate(pdf.pages, 1):
                # 按版面位置取行：按绘制顺序取的话，有些 PDF 的标题会全部堆到页尾。
                found = page.extract_text_lines(return_chars=True, y_tolerance=5)
                self.pages[n] = [clean(line["text"]) for line in found]
                if len(re.sub(r"\s", "", "".join(self.pages[n]))) < 20 and page.images:
                    self.scanned.append(n)
                else:
                    for line in found:
                        size = round(max((c["size"] for c in line["chars"] if c["text"].strip()), default=0), 1)
                        amount[size] += len(line["text"])
                        rows.append((n, size, clean(line["text"]).strip()))
                page.close()                              # 释放这一页的缓存
                progress(n, len(pdf.pages))
        self.titles = self.bookmarks(PdfReader(path))     # [(页码, 级别, 文字)]
        if len(self.titles) < 2 and rows:
            self.titles = self.large_text(rows, amount.most_common(1)[0][0])

    @staticmethod
    def bookmarks(reader):
        def walk(items, level):
            for item in items:
                if isinstance(item, list):
                    yield from walk(item, level + 1)
                else:
                    page = reader.get_destination_page_number(item)
                    if page is not None and page >= 0 and item.title:
                        yield page + 1, level, clean(item.title).strip()
        try:
            return list(walk(reader.outline, 1))
        except Exception:                                 # 书签损坏时改看字号
            return []

    @staticmethod
    def large_text(rows, body):
        rows = [r for r in rows if r[1] > body * 1.15 and len(r[2]) <= 60 and re.search(r"[^\W\d_]", r[2])]
        ranks = {size: i for i, size in enumerate(sorted({r[1] for r in rows}, reverse=True), 1)}
        return [(n, ranks[size], text) for n, size, text in rows]

    def content(self, blocks):
        """合并文字页和识别页，返回 (行, 标题)。blocks 是 MinerU 的结果 {页码: 内容块}。"""
        lines, heads, spots = [], [], {}
        heights = sorted((b["height"] for part in blocks.values() for b in part if b["type"].endswith("title")), reverse=True)
        tallest = heights[len(heights) // 10] if heights else 0
        numbered = any(is_numbered(b["text"]) for part in blocks.values() for b in part if b["type"].endswith("title"))
        for n, texts in self.pages.items():
            spots[n] = len(lines)
            if n not in blocks:
                lines += [(n, text) for text in texts]
                continue
            for block in blocks[n]:
                text = clean(block["text"])
                if block["type"].endswith("title"):
                    text = re.sub(r"^[\s.·•]+", "", " ".join(text.split()))
                    # MinerU 不分标题级别，按高度和编号推断。
                    level = 3 if block["height"] < tallest * 0.85 else 1 if is_numbered(text) or not numbered else 2
                    if n in self.scanned:
                        heads.append((len(lines), level, text))
                elif block["type"] == "equation":
                    text = f"$$\n{text}\n$$"
                lines += [(n, line) for line in text.splitlines()] + [(n, "")]
        after = 0
        for n, level, title in self.titles:
            if n in self.scanned and n in blocks and heads:
                continue
            after = locate(lines, title, n, max(after, spots.get(n, 0)))
            heads.append((after, level, title))
        return lines, sorted(set(heads))


def squash(text):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text)).lower()


def locate(lines, title, page, start):
    """找到标题所在的行。找不到时返回该页还没用过的第一行。"""
    want = squash(title)
    for i in range(start, len(lines)):
        if lines[i][0] != page:
            break
        have = squash(lines[i][1])
        if have and (have == want or len(have) >= 4 and want.startswith(have) or len(want) >= 4 and have.startswith(want)):
            return i
    return min(start, len(lines) - 1)


# ---- 章节 ----

DIGITS = "一二三四五六七八九十"
STYLES = (re.compile(rf"([{DIGITS}]+)、"), re.compile(r"(\d{1,2})\s*[、.．]\s*(?!\d)"))


def is_numbered(text):
    """带「第一章」「一、」「1、」这类章级编号，不含 1.1。"""
    text = text.lstrip(" .·•\t")
    return bool(CHAPTER.match(text) or any(style.match(text) for style in STYLES))


def number(text):
    if text.isdigit():
        return int(text)
    tens, _, ones = text.rpartition("十")
    return (DIGITS.find(tens) + 1 or 1) * 10 * ("十" in text) + (DIGITS.find(ones) + 1 if ones else 0)


def sequence(heads, style):
    """从标题里找出「一、二、三」或「1、2、3」这样连续编号的一串。"""
    found = []
    for head in heads:
        match = style.match(head[2])
        if match and number(match[1]) == len(found) + 1:
            found.append(head)
    return found


def main_heads(heads):
    """从多级标题里选出作为「章」的那些。"""
    levels = sorted({h[1] for h in heads})
    for at, level in enumerate(levels):
        same = {h[2] for h in heads if h[1] == level}
        near = [h for h in heads if h[1] in levels[at:at + 2]]
        for style in STYLES:
            run = sequence(near, style)
            common = Counter(h[1] for h in run).most_common(1)[0][0] if len(run) >= 2 else None
            if common and (common == level or len(same) < 2):
                return sorted({(h[0], h[2]) for h in heads if h[1] <= common} | {(h[0], h[2]) for h in run})
        if len(same) >= 2:
            return [(h[0], h[2]) for h in heads if h[1] == level]
    return []


def longest(marks, end):
    """目录、页眉会让同一章出现多次：每章只留正文最长的那次。"""
    best = {}
    for (start, key, title), stop in zip(marks, [m[0] for m in marks[1:]] + [end]):
        if key not in best or stop - start > best[key][1]:
            best[key] = (start, stop - start, title)
    return sorted((start, title) for start, _, title in best.values())


def split_chapters(lines, heads):
    """返回 [(章节标题, 该章的行)]。

    优先认「第 X 章」，其次认标题，再次认正文里的「一、」，都没有就整本算一章。
    """
    def marks(items, pattern):
        found = [(i, pattern.match(text), text) for i, text in items if not TOC_LINE.search(text)]
        return [(i, m[2] or m[3] if pattern is CHAPTER else m[1], " ".join(text.split())) for i, m, text in found if m]

    titles = [(i, text) for i, _, text in heads]
    plain = [(i, re.sub(r"^#+\s+", "", line).strip()) for i, (_, line) in enumerate(lines)]
    named = marks(titles, CHAPTER)
    if len({m[1] for m in named}) < 2:
        named = marks(plain, CHAPTER)
    starts = longest(named, len(lines)) if named else main_heads(heads)
    if not starts:
        numbered = marks(plain, NUMBERED)
        starts = longest(numbered, len(lines)) if len({m[1] for m in numbered}) >= 2 else []
    if not starts:
        return [("全文", lines)]

    # 只有标题没有正文的（书名、跨页重复的标题）并入下一章。
    merged = []
    for (start, title), end in zip(starts, [s[0] for s in starts[1:]] + [len(lines)]):
        if merged and merged[-1][2]:
            start = merged.pop()[0]
        merged.append((start, title, end < len(lines) and len(squash("".join(t for _, t in lines[start:end]))) < len(squash(title)) + 15))
    chapters = [(title, lines[start:end]) for (start, title, _), end in zip(merged, [m[0] for m in merged[1:]] + [len(lines)])]
    front = lines[:merged[0][0]]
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


def characters(lines):
    return len(re.sub(r"\s", "", "".join(line for _, line in lines)))


def check_type(filename):
    if Path(filename).suffix.lower() not in SUFFIXES:
        raise AgentError("只支持 PDF、Word（.docx）、Markdown 和 TXT。")


def add_book(title, filename, chapters):
    """把 [(章节标题, 行)] 切片入库并建立向量索引。"""
    chapters = [(name, chunks) for name, part in chapters if (chunks := chunk_chapter(part))]
    if not chapters:
        raise AgentError("没有可以入库的文字。")
    with db.connect() as conn:
        book_id = conn.execute("INSERT INTO books (title, filename) VALUES (?, ?)", (title, filename)).lastrowid
        for seq, (name, chunks) in enumerate(chapters, 1):
            chapter_id = conn.execute("INSERT INTO chapters (book_id, seq, title) VALUES (?, ?, ?)",
                                      (book_id, seq, name)).lastrowid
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
