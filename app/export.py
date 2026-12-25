"""把 Markdown 转成排版统一的 Word 文档，出处写成上标编号和文末参考来源。"""
import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from markdown_it import MarkdownIt

ANSWERS = "\n## 参考答案"


def set_font(style, east, west="Times New Roman", size=None, bold=None):
    style.font.name = west
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for name in list(fonts.attrib):
        if name.endswith("Theme"):
            del fonts.attrib[name]
    fonts.set(qn("w:eastAsia"), east)
    fonts.set(qn("w:hAnsi"), west)
    if size:
        style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    style.font.color.rgb = RGBColor(0, 0, 0)


def new_document():
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = Cm(2.6)
    page.top_margin = page.bottom_margin = Cm(2.4)
    normal = doc.styles["Normal"]
    set_font(normal, "宋体", size=11)
    normal.paragraph_format.line_spacing = 1.4
    normal.paragraph_format.space_after = Pt(4)
    for name, size in (("Title", 18), ("Heading 1", 14), ("Heading 2", 12), ("Heading 3", 11)):
        style = doc.styles[name]
        set_font(style, "黑体", "Arial", size, True)
        style.paragraph_format.space_before = Pt(0 if name == "Title" else 14 if size == 14 else 8)
        style.paragraph_format.space_after = Pt(12 if name == "Title" else 6)
        style.paragraph_format.keep_with_next = True
    title = doc.styles["Title"]
    title.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    border = title.element.get_or_add_pPr().find(qn("w:pBdr"))
    if border is not None:
        border.getparent().remove(border)
    footer = page.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run()
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        node = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            node.set(qn("w:fldCharType"), kind)
        else:
            node.text = text
        run._r.append(node)
    return doc


def add_inline(paragraph, token):
    bold = italic = False
    for t in token.children or []:
        if t.type in ("strong_open", "strong_close"):
            bold = t.type == "strong_open"
        elif t.type in ("em_open", "em_close"):
            italic = t.type == "em_open"
        elif t.type == "code_inline":
            paragraph.add_run(t.content).font.name = "Consolas"
        elif t.type in ("softbreak", "hardbreak"):
            paragraph.add_run().add_break()
        elif t.content:
            for part in re.split(r"(\[\d+\])", t.content):
                if part:
                    run = paragraph.add_run(part)
                    run.bold, run.italic = bold or None, italic or None
                    if re.fullmatch(r"\[\d+\]", part):
                        run.font.superscript = True


def add_table(doc, tokens):
    grid, row = [], []
    for t in tokens:
        if t.type == "tr_open":
            row = []
        elif t.type == "inline":
            row.append(t)
        elif t.type == "tr_close":
            grid.append(row)
    table = doc.add_table(len(grid), len(grid[0]), style="Table Grid")
    # 列宽按内容长短分配，「时间」这类短列不和长列平分。
    table.autofit = False
    lengths = [max(len(row[c].content) for row in grid if c < len(row)) for c in range(len(grid[0]))]
    weights = [min(max(n, 9), 60) ** 0.6 for n in lengths]
    widths = [Cm(15.8 * w / sum(weights)) for w in weights]
    for column, width in zip(table.columns, widths):
        column.width = width
        for cell in column.cells:
            cell.width = width
    for r, cells in enumerate(grid):
        for c, token in enumerate(cells):
            paragraph = table.cell(r, c).paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.2
            # Word 单元格里没有 <br>，换成真正的换行。
            for child in token.children or []:
                if child.type == "html_inline" and re.fullmatch(r"<br\s*/?>", child.content):
                    child.type = "hardbreak"
            add_inline(paragraph, token)
            if r == 0:
                for run in paragraph.runs:
                    run.bold = True
    head = table.rows[0]._tr.get_or_add_trPr()
    head.append(OxmlElement("w:tblHeader"))
    for row in table.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def add_markdown(doc, markdown):
    tokens = MarkdownIt("commonmark").enable("table").parse(markdown)
    lists, first, i = [], False, 0
    while i < len(tokens):
        t = tokens[i]
        if t.type == "heading_open":
            level = int(t.tag[1])
            style = "Title" if level == 1 else f"Heading {min(level - 1, 3)}"
            add_inline(doc.add_paragraph(style=style), tokens[i + 1])
            i += 2
        elif t.type == "table_open":
            end = next(j for j in range(i, len(tokens)) if tokens[j].type == "table_close")
            add_table(doc, tokens[i:end])
            i = end
        elif t.type in ("bullet_list_open", "ordered_list_open"):
            lists.append(int(t.attrGet("start") or 1) if t.type[0] == "o" else None)
        elif t.type in ("bullet_list_close", "ordered_list_close"):
            lists.pop()
        elif t.type == "list_item_open":
            first = True
        elif t.type in ("fence", "code_block"):
            for line in t.content.rstrip("\n").split("\n"):
                paragraph = doc.add_paragraph()
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.line_spacing = 1.1
                paragraph.paragraph_format.left_indent = Cm(0.7)
                run = paragraph.add_run(line)
                run.font.name, run.font.size = "Consolas", Pt(9.5)
            paragraph.paragraph_format.space_after = Pt(8)
        elif t.type == "inline":
            paragraph = doc.add_paragraph()
            if lists:
                paragraph.paragraph_format.left_indent = Cm(0.75 * len(lists))
                if first and not re.match(r"[A-F]\. ", t.content):     # 试卷选项自带字母，不加圆点
                    paragraph.paragraph_format.first_line_indent = Cm(-0.5)
                    if lists[-1] is None:
                        paragraph.add_run("•  ")
                    else:
                        paragraph.add_run(f"{lists[-1]}. ")
                        lists[-1] += 1
                first = False
            add_inline(paragraph, t)
        i += 1


def to_docx(document, citations, answers=True):
    """answers=False 时导出学生卷：不含参考答案和出处。"""
    markdown = document["markdown"]
    student = document["kind"] == "exam" and not answers
    doc = new_document()
    doc.core_properties.title = document["title"]
    doc.core_properties.author = ""
    if document["kind"] == "answer":
        doc.add_paragraph(document["title"], style="Title")
    if document["kind"] == "exam":
        paper, _, key = markdown.partition(ANSWERS)
        add_markdown(doc, paper)
        if not student:
            start = len(doc.paragraphs)
            add_markdown(doc, ANSWERS + key)
            doc.paragraphs[start].paragraph_format.page_break_before = True
    else:
        add_markdown(doc, markdown)
    if citations and not student:
        doc.add_paragraph("参考来源", style="Heading 1")
        for c in citations:
            excerpt = " ".join(re.sub(r"^#+\s*", "", c["text"], flags=re.M).split())
            paragraph = doc.add_paragraph(f"[{c['num']}] {c['location']}：“{excerpt[:80]}{'…' if len(excerpt) > 80 else ''}”")
            paragraph.paragraph_format.left_indent = Cm(0.9)
            paragraph.paragraph_format.first_line_indent = Cm(-0.9)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
