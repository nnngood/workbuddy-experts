# -*- coding: utf-8 -*-
"""交付前校验三份审校产物（Word 修订+批注 / Excel / HTML）。

用法:
  python verify_outputs.py --issues <issues.json>
从 JSON 读取 source_docx、output_dir、title 及预期数量，校验：
  Word: 修订数=revise 数、批注数=comment 数、可打开
  Excel: 3 sheets、意见行数=issues 数、差错率数字
  HTML: 关键内容断言
"""
import os, sys, json, argparse, zipfile
from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{%s}" % W_NS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issues", required=True)
    args = ap.parse_args()
    with open(args.issues, encoding="utf-8") as f:
        data = json.load(f)
    issues = data["issues"]
    src = data["source_docx"]
    outdir = data.get("output_dir", ".")
    title = data.get("title", "书稿")
    base = os.path.splitext(os.path.basename(title))[0]
    word = os.path.join(outdir, base + "_审校批注版.docx")
    xlsx = os.path.join(outdir, base + "_审校意见.xlsx")
    html = os.path.join(outdir, base + "_审校报告.html")
    exp_rev = len([i for i in issues if i.get("fix") == "revise"])
    exp_cmt = len([i for i in issues if i.get("fix") == "comment"])
    ok = True

    # Word
    try:
        z = zipfile.ZipFile(word)
        names = z.namelist()
        assert "word/document.xml" in names
        has_cmt = "word/comments.xml" in names
        doc = etree.fromstring(z.read("word/document.xml"))
        n_ins = len(doc.findall(".//" + W + "ins"))
        n_del = len(doc.findall(".//" + W + "del"))
        n_cmt = len(etree.fromstring(z.read("word/comments.xml")).findall(W + "comment")) if has_cmt else 0
        z.close()
        print("Word: ins=%d del=%d comments=%d | 预期 rev=%d cmt=%d" % (n_ins, n_del, n_cmt, exp_rev, exp_cmt))
        assert n_ins == exp_rev and n_del == exp_rev and n_cmt == exp_cmt, "修订/批注数量不符"
        print("Word 校验: PASS")
    except Exception as e:
        ok = False
        print("Word 校验失败:", e)

    # Excel
    try:
        import openpyxl
        wb = openpyxl.load_workbook(xlsx)
        assert wb.sheetnames == ["意见总表", "差错率统计", "三审三校台账"], wb.sheetnames
        ws = wb["意见总表"]
        rows = sum(1 for r in ws.iter_rows(min_row=4) if r[0].value)
        assert rows == len(issues), "意见行数 %d != %d" % (rows, len(issues))
        print("Excel: sheets=%s 意见行=%d | 预期 %d" % (wb.sheetnames, rows, len(issues)))
        print("Excel 校验: PASS")
    except Exception as e:
        ok = False
        print("Excel 校验失败:", e)

    # HTML
    try:
        with open(html, encoding="utf-8") as f:
            h = f.read()
        for kw in ["三审三校审校报告", "内容质量提升重点", "数据一致性校验"]:
            assert kw in h, "HTML 缺关键词: " + kw
        print("HTML: 关键内容断言通过 | %d bytes" % len(h.encode("utf-8")))
        print("HTML 校验: PASS")
    except Exception as e:
        ok = False
        print("HTML 校验失败:", e)

    print("\n=====", "ALL PASS" if ok else "有失败")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
