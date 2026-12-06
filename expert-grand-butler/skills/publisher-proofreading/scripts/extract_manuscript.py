# -*- coding: utf-8 -*-
"""提取 docx 书稿为带段落索引的文本，供审校检查。

用法:
  python extract_manuscript.py <book.docx> [--out <manuscript.txt>]
默认输出到 stdout；段落每行一条，行首为“段落索引 | 文本”，便于后续 ISSUES.para 定位。
"""
import sys, os, json, argparse
from docx import Document


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("docx")
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", default=None,
                    help="可选：同时输出段落数组 JSON（[{idx,text}]）")
    args = ap.parse_args()

    d = Document(args.docx)
    paras = [p.text for p in d.paragraphs]
    lines = ["%d | %s" % (i, t) for i, t in enumerate(paras)]
    blob = "\n".join(lines)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(blob)
        print("段落数: %d | 总字符: %d" % (len(paras), sum(len(t) for t in paras)), file=sys.stderr)
    else:
        print(blob)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump([{"idx": i, "text": t} for i, t in enumerate(paras)],
                      f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
