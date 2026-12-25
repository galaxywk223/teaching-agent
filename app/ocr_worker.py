"""在 MinerU 自己的环境里运行：识别指定页，每页结果存成一个 JSON。由 app/ocr.py 调用。"""
import json
import sys
from pathlib import Path

BATCH = 8


def main():
    from mineru.parser import parse
    pdf, out, mode, pages = sys.argv[1], Path(sys.argv[2]), sys.argv[3], [int(n) for n in sys.argv[4].split(",")]
    for i in range(0, len(pages), BATCH):
        batch = pages[i:i + BATCH]
        result = parse(pdf, tier="basic", ocr_mode=mode, page_range=",".join(map(str, batch))).structured_content()
        found = {page["page_idx"] + 1: page["blocks"] for page in result["pages"]}
        for n in batch:
            blocks = [{"type": b["type"], "text": b["content"], "height": b["bbox"][3] - b["bbox"][1] if b.get("bbox") else 0}
                      for b in found.get(n, []) if isinstance(b.get("content"), str) and b["content"].strip()]
            part = out / f"{n}.part"
            part.write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
            part.replace(out / f"{n}.json")


if __name__ == "__main__":      # Windows 上 MinerU 会再开子进程，必须有这一行
    main()
