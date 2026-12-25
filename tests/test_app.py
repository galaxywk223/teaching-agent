import io
import json

import pytest
from docx import Document
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AIMessageChunk

from app import agent, export, ingest, llm, main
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


def test_chapters_skip_toc_and_page_headers():
    lines = [(1, "第一章 绪论 ........ 1"), (1, "第二章 方法 5"), (2, "第一章 绪论"), (2, "内容" * 40), (2, "更多" * 40),
             (3, "第一章 绪论"), (4, "第二章 方法"), (4, "内容" * 40)]
    assert [t for t, _ in ingest.split_chapters(lines)][-2:] == ["第一章 绪论", "第二章 方法"]


def test_pdf_code_comments_are_not_chapters():
    lines = [(1, "# 安装"), (1, "文字"), (2, "# 启动"), (2, "文字")]
    assert [t for t, _ in ingest.split_chapters(lines, has_headings=False)] == ["全文"]
    assert len(ingest.split_chapters(lines)) == 2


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
    for name, content in (("a.exe", b"x"), ("a.pdf", b"not a pdf"), ("a.txt", b"short")):
        assert client.post("/api/books", files={"file": (name, content)}).status_code == 400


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
    assert normalize("**甲**和**乙**") == "**甲**和**乙**"
    assert normalize("```\na**(b)**c\n```") == "```\na**(b)**c\n```"
