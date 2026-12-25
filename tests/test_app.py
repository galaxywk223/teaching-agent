import io
import json
import os
import subprocess
import sys
import time

import pytest
from docx import Document
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AIMessageChunk

from app import agent, db, export, ingest, llm, main, ocr
from app.agent import Sources, normalize, question_batch


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app, base_url="http://127.0.0.1") as c:
        yield c


@pytest.fixture(scope="module")
def book(client):
    book_id = client.post("/api/books/sample").raise_for_status().json()["id"]
    return next(b for b in client.get("/api/books").json() if b["id"] == book_id)


class FakeLLM:
    """按提示词内容返回固定结果，用来检查流程本身。"""
    calls = 0

    def bind_tools(self, tools):
        self.tools = tools
        return self

    async def ainvoke(self, messages):
        system = messages[0][1]
        if "分配给合适的技能" in system:
            need = messages[-1][1]
            skill = "exam" if "出题" in need else "lecture" if "讲义" in need else "qa"
            return AIMessage(json.dumps({"skill": skill, "chapter_ids": [99999], "title": "测试成果",
                                         "counts": {"single": 1, "judge": 1} if skill == "exam" else {}}))
        if "拟定大纲" in system:
            return AIMessage('{"sections": [{"title": "甲", "query": "瀑布模型"}, {"title": "乙", "query": "用例图"}]}')
        judge = "只出判断题" in system
        return AIMessage(json.dumps({"questions": [{
            "stem": "瀑布模型是文档驱动的模型。", "options": [] if judge else ["A. 甲", "B. 乙", "C. 丙", "D. 丁"],
            "answer": "正确" if judge else "B", "explanation": "见原文", "source": 1}]}, ensure_ascii=False))

    async def astream(self, messages):
        if getattr(self, "tools", None) and not any(isinstance(m, dict) and m["role"] == "tool" for m in messages):
            yield AIMessageChunk("", tool_call_chunks=[{"name": "search_textbook", "id": "1", "index": 0,
                                                       "args": '{"book_id": 12345, "query": "瀑布模型"}'}])
            return
        for part in ("瀑布模型按顺序", "进行【1】。", "无效编号[99]。"):
            yield AIMessageChunk(part)


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(agent, "get_llm", lambda *_: FakeLLM())


def run(client, book, request, **extra):
    text = client.post("/api/runs", json={"book_id": book["id"], "request": request, **extra}).raise_for_status().text
    events = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]
    assert events[-1]["type"] == "done", events[-1]
    return events, client.get(f"/api/runs/{events[-1]['run_id']}").json()


def test_sample_chapters(book):
    assert [c["title"][:3] for c in book["chapters"]] == ["第一章", "第二章", "第三章", "第四章", "第五章"]


def test_search_after_restart(tmp_path):
    """先后两个进程：第一个入库，第二个检索。同一进程内重连测不出集合未加载的问题。"""
    def run(code):
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "DATA_DIR": str(tmp_path), "PYTHONUTF8": "1"})
        assert done.returncode == 0, done.stderr[-500:]
        return done.stdout.split()[-1]

    book_id = run("from fastapi.testclient import TestClient\nfrom app import main\n"
                  "with TestClient(main.app, base_url='http://127.0.0.1') as c:\n"
                  "    print(c.post('/api/books/sample').json()['id'])")
    assert int(run(f"from app import vectors\nprint(len(vectors.search({book_id}, '需求分析')))\nvectors.close()")) > 0


def test_chapters_skip_toc_and_page_headers():
    lines = [(1, "第一章 绪论 ........ 1"), (1, "第二章 方法 5"), (2, "第一章 绪论"), (2, "内容" * 40), (2, "更多" * 40),
             (3, "第一章 绪论"), (4, "第二章 方法"), (4, "内容" * 40)]
    assert [t for t, _ in ingest.split_chapters(lines, [])][-2:] == ["第一章 绪论", "第二章 方法"]


def chapters_of(heads):
    """按 (级别, 标题) 造一本每节都有正文的教材，返回识别出的章节。"""
    lines, marks = [], []
    for level, title in heads:
        marks.append((len(lines), level, title))
        lines += [(1, title), (1, "正文内容" * 20)]
    return [t for t, _ in ingest.split_chapters(lines, marks)]


def test_chapters_from_heading_levels():
    # 编号连续的标题级别不一致时，仍按编号分章；小节里的 1、2 不算章。
    assert chapters_of([(1, "1、概述"), (2, "1.1、概念"), (3, "1. 只读层"), (3, "2. 可写层"), (2, "2、命令"), (2, "2.1 镜像"),
                        (1, "3、卷")]) == ["1、概述", "2、命令", "3、卷"]
    # 上级标题没有编号时，不被下级的编号带偏。
    assert chapters_of([(1, "甲篇"), (2, "1. 子节"), (2, "2. 子节"), (1, "乙篇"), (2, "1. 子节")]) == ["甲篇", "乙篇"]
    assert chapters_of([(1, "书名"), (2, "一、绪论"), (2, "二、方法")]) == ["书名", "一、绪论", "二、方法"]


def test_title_only_section_joins_next():
    lines = [(1, "书名"), (1, "一、绪论"), (1, "正文内容" * 20), (2, "二、方法"), (2, "正文内容" * 20)]
    heads = [(0, 1, "书名"), (1, 2, "一、绪论"), (3, 2, "二、方法")]
    assert [t for t, _ in ingest.split_chapters(lines, heads)] == ["一、绪论", "二、方法"]


def test_chinese_numbers():
    assert [ingest.number(x) for x in ("一", "九", "十", "十二", "二十", "二十三", "7")] == [1, 9, 10, 12, 20, 23, 7]


def make_pdf(pages):
    """每页一段英文大字标题和正文；内容为 None 的页只放一张图片，相当于扫描页。"""
    objects, kids = [b"<</Type/Catalog/Pages 2 0 R>>", b"", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
                     b"<</Type/XObject/Subtype/Image/Width 1/Height 1/ColorSpace/DeviceGray/BitsPerComponent 8/Length 1>>stream\nA\nendstream"], []
    for title in pages:
        draw = b"q 500 0 0 700 50 50 cm /I Do Q" if title is None else (
            f"BT /F 24 Tf 50 700 Td ({title}) Tj /F 10 Tf 0 -40 Td (" + "plain body text " * 5 + ") Tj ET").encode()
        objects.append(b"<</Length %d>>stream\n%s\nendstream" % (len(draw), draw))
        objects.append(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Contents %d 0 R/Resources<</Font<</F 3 0 R>>/XObject<</I 4 0 R>>>>>>" % len(objects))
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<</Type/Pages/Kids[%s]/Count %d>>" % (b" ".join(kids), len(kids))
    out, offsets = b"%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref)


def upload(client, name, content):
    draft = client.post("/api/drafts", files={"file": (name, content)}).raise_for_status().json()["id"]
    for _ in range(100):
        view = client.get(f"/api/drafts/{draft}").json()
        if view["status"] in ("ready", "failed"):
            return view
        time.sleep(0.05)
    raise AssertionError(view)


def test_pdf_chapters_by_font_size_and_review(client, monkeypatch):
    monkeypatch.setattr(ocr, "installed", lambda: False)
    view = upload(client, "book.pdf", make_pdf(["1. Alpha", "2. Beta", "3. Gamma", "4. Delta", None]))
    assert [(c["title"], c["page"]) for c in view["chapters"]] == [("1. Alpha", 1), ("2. Beta", 2), ("3. Gamma", 3), ("4. Delta", 4)]
    assert view["missing"] == 1
    url = f"/api/drafts/{view['id']}"
    for parts in ([[0], [0]], [[9]]):
        assert client.post(url + "/save", json={"title": "书", "chapters": [{"title": "甲", "parts": p} for p in parts]}).status_code == 400
    # 合并前两章、跳过第三章
    saved = client.post(url + "/save", json={"title": "书", "chapters": [{"title": "甲", "parts": [0, 1]}, {"title": "丁", "parts": [3]}]})
    book_id = saved.raise_for_status().json()["id"]
    book = next(b for b in client.get("/api/books").json() if b["id"] == book_id)
    assert book["title"] == "书" and [c["title"] for c in book["chapters"]] == ["甲", "丁"]
    text = " ".join(r["text"] for r in db.rows("SELECT text FROM chunks WHERE book_id = ?", (book_id,)))
    assert "Beta" in text and "Gamma" not in text
    assert client.get(url).status_code == 404


def test_scanned_pages_are_recognized(client, monkeypatch):
    def recognize(pdf, pages, mode, cancelled, progress):
        assert (pages, mode) == ([1, 2], "ocr")
        return {1: [{"type": "paragraph_title", "text": "1、导数", "height": 0.03}, {"type": "paragraph_title", "text": "小结", "height": 0.03},
                    {"type": "equation", "text": "y=x^2", "height": 0.02}, {"type": "text", "text": "正文内容" * 20, "height": 0.1}],
                2: [{"type": "paragraph_title", "text": "2、积分", "height": 0.03}, {"type": "text", "text": "正文内容" * 20, "height": 0.1}]}
    monkeypatch.setattr(ocr, "installed", lambda: True)
    monkeypatch.setattr(ocr, "recognize", recognize)
    view = upload(client, "scan.pdf", make_pdf([None, None]))
    assert [(c["title"], c["page"]) for c in view["chapters"]] == [("1、导数", 1), ("2、积分", 2)] and view["missing"] == 0
    assert "$$ y=x^2 $$" in view["chapters"][0]["start"]


def test_scanned_book_without_mineru(client, monkeypatch):
    monkeypatch.setattr(ocr, "installed", lambda: False)
    view = upload(client, "scan.pdf", make_pdf([None]))
    assert view["status"] == "ready" and not view["chapters"] and view["missing"] == 1
    client.delete(f"/api/drafts/{view['id']}").raise_for_status()
    assert client.get(f"/api/drafts/{view['id']}").status_code == 404


def test_answer_uses_tools_and_cleans_citations(client, book, fake):
    events, saved = run(client, book, "瀑布模型是什么")
    assert any("检索教材" in e.get("title", "") for e in events)
    assert saved["document"]["markdown"] == "瀑布模型按顺序进行[1]。无效编号。"
    assert len(saved["citations"]) == 1


def test_lecture_and_export(client, book, fake):
    _, saved = run(client, book, "生成讲义", chapter_ids=[book["chapters"][1]["id"]])
    assert "## 甲" in saved["document"]["markdown"] and "## 乙" in saved["document"]["markdown"]
    assert all("第二章" in c["location"] for c in saved["citations"])
    word = client.get(f"/api/documents/{saved['document']['id']}/export")
    texts = [p.text for p in Document(io.BytesIO(word.content)).paragraphs]
    assert texts[0] == "测试成果" and "参考来源" in texts


def test_exam_student_paper_has_no_answers(client, book, fake):
    _, saved = run(client, book, "出题")
    url = f"/api/documents/{saved['document']['id']}/export"
    full, student = ("\n".join(p.text for p in Document(io.BytesIO(client.get(url + q).content)).paragraphs)
                     for q in ("", "?answers=false"))
    assert "参考答案" in full and "见原文" in full and "参考来源" in full
    assert "参考答案" not in student and "见原文" not in student and "参考来源" not in student
    assert "A. 甲" in student


def test_deleting_book_keeps_documents(client, fake):
    book_id = client.post("/api/books/sample").json()["id"]
    _, saved = run(client, {"id": book_id}, "瀑布模型是什么")
    client.delete(f"/api/books/{book_id}").raise_for_status()
    again = client.get(f"/api/runs/{saved['id']}").json()
    assert again["book_id"] is None and again["citations"] == saved["citations"]


def test_failure_is_reported(client, book, monkeypatch):
    def broken(*_):
        raise llm.AgentError("密钥不对")
    monkeypatch.setattr(agent, "get_llm", broken)
    text = client.post("/api/runs", json={"book_id": book["id"], "request": "你好"}).text
    assert "密钥不对" in text and client.get("/api/runs").json()[0]["status"] == "failed"


def test_other_sites_are_rejected(client):
    assert client.get("/api/books", headers={"origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/books", headers={"host": "evil.example"}).status_code == 403


def test_bad_uploads(client):
    assert client.post("/api/drafts", files={"file": ("a.exe", b"x")}).status_code == 400
    for name, content in (("a.pdf", b"not a pdf"), ("a.txt", b"short")):
        view = upload(client, name, content)
        assert view["status"] == "failed" and view["error"]


@pytest.mark.parametrize("kind,change", [("single", {"answer": "AB"}), ("multi", {"answer": "A"}), ("judge", {"answer": "对"}),
                                         ("single", {"options": ["甲", "甲", "丙", "丁"]}), ("single", {"source": 9})])
def test_question_rules(kind, change):
    good = {"stem": "题干内容", "options": ["甲", "乙", "丙", "丁"], "answer": "A", "explanation": "解析", "source": 1}
    with pytest.raises(ValueError):
        question_batch(kind, 1, {1}).model_validate({"questions": [good | change]})


def test_citations_are_renumbered():
    sources = Sources()
    sources.add([{"id": i, "location": "", "text": ""} for i in (10, 20, 30)])
    text, cited, _ = sources.used(normalize("甲[3,1]。乙【3】。"))
    assert text == "甲[1][2]。乙[1]。" and [c["chunk_id"] for c in cited] == [30, 10]


def test_word_table_and_code():
    data = export.to_docx({"title": "t", "kind": "document", "markdown": "# t\n\n| a | b |\n|---|---|\n| 1<br>2 | **x** |\n\n```\ncode\n```"}, [])
    doc = Document(io.BytesIO(data))
    assert doc.tables[0].cell(1, 0).text == "1\n2" and any(p.text == "code" for p in doc.paragraphs)


def test_bold_next_to_chinese_text():
    assert normalize("**瀑布模型：**把开发") == "**瀑布模型：** 把开发"
    assert normalize("```\ncode\n```[1, 2]\n后文") == "```\ncode\n```\n\n[1][2]\n后文"
    assert normalize("**甲**和**乙**") == "**甲**和**乙**"
    assert normalize("```\na**(b)**c\n```") == "```\na**(b)**c\n```"
