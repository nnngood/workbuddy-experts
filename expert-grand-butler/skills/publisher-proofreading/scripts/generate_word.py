# -*- coding: utf-8 -*-
"""生成 Word 修订（track changes）+ 批注版书稿。

用法:
  python generate_word.py --issues <issues.json> [--output <out.docx>]

数据源 ISSUES JSON 结构见 references/output-spec.md：
  - fix=revise  用修订模式直接改正文（old/new 精确替换，支持重叠合并）
  - fix=comment 以批注形式提示
  - fix=none    跳过（已在清单记录，不产生 Word 动作）
依赖: python-docx(无)、lxml；源 docx 路径取自 JSON 的 source_docx。
"""
import zipfile, shutil, os, sys, json, argparse
from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{%s}" % W_NS
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "{%s}" % CT_NS
REL = "{%s}" % REL_NS

REV_AUTHOR = "AI审校修订"
CMT_AUTHOR = "AI三审三校审校意见"
REV_DATE = "2026-09-02T10:00:00Z"


def para_text(p):
    return "".join(t.text or "" for t in p.iter(W + "t"))


def get_plain_runs(p):
    return [c for c in p if c.tag == W + "r"]


def apply_revision(p, old, new, rev_id):
    runs = get_plain_runs(p)
    if not runs:
        return False
    texts = []
    for r in runs:
        t_el = r.find(W + "t")
        texts.append(t_el.text or "" if t_el is not None else "")
    full = "".join(texts)
    pos = full.find(old)
    if pos < 0:
        return False
    acc = 0
    start_run_i = None
    for i, t in enumerate(texts):
        if acc <= pos < acc + len(t):
            start_run_i = i
            break
        acc += len(t)
    if start_run_i is None:
        return False
    in_off = pos - acc
    start_t = texts[start_run_i]
    end_in = in_off + len(old)
    if end_in <= len(start_t):
        run = runs[start_run_i]
        t_el = run.find(W + "t")
        prefix, suffix = start_t[:in_off], start_t[end_in:]
        rpr = run.find(W + "rPr")
        if t_el is not None:
            t_el.text = prefix
        del_el = etree.Element(W + "del")
        del_el.set(W + "id", str(rev_id)); del_el.set(W + "author", REV_AUTHOR)
        del_el.set(W + "date", REV_DATE)
        del_r = etree.SubElement(del_el, W + "r")
        if rpr is not None:
            del_r.append(etree.fromstring(etree.tostring(rpr)))
        dt = etree.SubElement(del_r, W + "delText"); dt.text = old
        run.addnext(del_el)
        ins_el = etree.Element(W + "ins")
        ins_el.set(W + "id", str(rev_id)); ins_el.set(W + "author", REV_AUTHOR)
        ins_el.set(W + "date", REV_DATE)
        ins_r = etree.SubElement(ins_el, W + "r")
        if rpr is not None:
            ins_r.append(etree.fromstring(etree.tostring(rpr)))
        it = etree.SubElement(ins_r, W + "t"); it.text = new
        del_el.addnext(ins_el)
        if suffix:
            suf_r = etree.Element(W + "r")
            if rpr is not None:
                suf_r.append(etree.fromstring(etree.tostring(rpr)))
            st = etree.SubElement(suf_r, W + "t"); st.text = suffix
            ins_el.addnext(suf_r)
        return True
    # 跨 run 兜底：整段重建
    first_rpr = runs[0].find(W + "rPr")
    del_el = etree.Element(W + "del")
    del_el.set(W + "id", str(rev_id)); del_el.set(W + "author", REV_AUTHOR)
    del_el.set(W + "date", REV_DATE)
    dr = etree.SubElement(del_el, W + "r")
    if first_rpr is not None:
        dr.append(etree.fromstring(etree.tostring(first_rpr)))
    dt = etree.SubElement(dr, W + "delText"); dt.text = full
    ins_el = etree.Element(W + "ins")
    ins_el.set(W + "id", str(rev_id)); ins_el.set(W + "author", REV_AUTHOR)
    ins_el.set(W + "date", REV_DATE)
    ir = etree.SubElement(ins_el, W + "r")
    if first_rpr is not None:
        ir.append(etree.fromstring(etree.tostring(first_rpr)))
    it = etree.SubElement(ir, W + "t")
    it.text = full[:pos] + new + full[pos + len(old):]
    for r in runs:
        p.remove(r)
    anchor = None
    for c in p:
        if c.tag == W + "pPr":
            anchor = c
    if anchor is not None:
        anchor.addnext(del_el); del_el.addnext(ins_el)
    else:
        p.insert(0, del_el); del_el.addnext(ins_el)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issues", required=True)
    ap.add_argument("--output", default=None)
    args = ap.parse_args()

    with open(args.issues, encoding="utf-8") as f:
        data = json.load(f)
    src = data["source_docx"]
    issues = data["issues"]
    if args.output:
        out = args.output
    else:
        out = os.path.join(data.get("output_dir", "."),
                           os.path.splitext(os.path.basename(src))[0] + "_审校批注版.docx")

    tmp = os.path.join(os.path.dirname(out), "_ppr_tmp")
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp)
    with zipfile.ZipFile(src) as z:
        z.extractall(tmp)

    doc_path = os.path.join(tmp, "word", "document.xml")
    tree = etree.parse(doc_path)
    body = tree.getroot().find(W + "body")
    ps = [p for p in body if p.tag == W + "p"]

    comments_path = os.path.join(tmp, "word", "comments.xml")
    if os.path.exists(comments_path):
        ctree = etree.parse(comments_path)
        croot = ctree.getroot()
        used_ids = {int(c.get(W + "id")) for c in croot.findall(W + "comment")}
    else:
        croot = etree.fromstring('<w:comments xmlns:w="%s"></w:comments>' % W_NS)
        used_ids = set()

    rev_done, rev_fail, cmt_done, cmt_fail = [], [], [], []
    rev_id = 0
    for it in issues:
        idx = it["para"]
        if idx >= len(ps):
            (rev_fail if it.get("fix") == "revise" else cmt_fail).append((it["id"], idx))
            continue
        p = ps[idx]
        if it.get("fix") == "none":
            continue
        kw = it.get("keyword")
        txt = para_text(p)
        if kw and kw not in txt and kw.replace(" ", "") not in txt.replace(" ", ""):
            (rev_fail if it.get("fix") == "revise" else cmt_fail).append((it["id"], idx))
            continue
        if it.get("fix") == "revise":
            if apply_revision(p, it["old"], it["new"], rev_id):
                rev_done.append(it["id"]); rev_id += 1
            else:
                rev_fail.append((it["id"], it.get("old")))
        else:
            cid = max(used_ids, default=-1) + 1
            used_ids.add(cid)
            comment = etree.SubElement(croot, W + "comment")
            comment.set(W + "id", str(cid)); comment.set(W + "author", CMT_AUTHOR)
            comment.set(W + "date", REV_DATE)
            cp = etree.SubElement(comment, W + "p")
            cr = etree.SubElement(cp, W + "r")
            ct = etree.SubElement(cr, W + "t")
            ct.text = "【%s｜%s】%s\n建议：%s\n依据：%s\n计错值：%s ｜ 责任环节：%s" % (
                it["id"], it["dimension"], it["issue"], it["suggestion"],
                it["basis"], it["score"], it["stage"])
            start = etree.Element(W + "commentRangeStart"); start.set(W + "id", str(cid))
            p.insert(0, start)
            end = etree.Element(W + "commentRangeEnd"); end.set(W + "id", str(cid))
            p.append(end)
            ref_run = etree.SubElement(p, W + "r")
            rpr = etree.SubElement(ref_run, W + "rPr")
            rs = etree.SubElement(rpr, W + "rStyle"); rs.set(W + "val", "CommentReference")
            ref = etree.SubElement(ref_run, W + "commentReference"); ref.set(W + "id", str(cid))
            cmt_done.append(it["id"])

    if cmt_done:
        if os.path.exists(comments_path):
            ctree.write(comments_path, xml_declaration=True, encoding="UTF-8", standalone=True)
        else:
            with open(comments_path, "wb") as f:
                f.write(etree.tostring(croot, xml_declaration=True, encoding="UTF-8", standalone=True))
    tree.write(doc_path, xml_declaration=True, encoding="UTF-8", standalone=True)

    rels_path = os.path.join(tmp, "word", "_rels", "document.xml.rels")
    rtree = etree.parse(rels_path); rroot = rtree.getroot()
    if not any(r.get("Type", "").endswith("/comments") for r in rroot):
        n = 0
        while any(r.get("Id") == "rId%d" % n for r in rroot):
            n += 1
        rel = etree.SubElement(rroot, REL + "Relationship")
        rel.set("Id", "rId%d" % n)
        rel.set("Type", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments")
        rel.set("Target", "comments.xml")
        rtree.write(rels_path, xml_declaration=True, encoding="UTF-8", standalone=True)

    ct_path = os.path.join(tmp, "[Content_Types].xml")
    ctree2 = etree.parse(ct_path); croot2 = ctree2.getroot()
    if not any(ov.get("PartName") == "/word/comments.xml" for ov in croot2.findall(CT + "Override")):
        ov = etree.SubElement(croot2, CT + "Override")
        ov.set("PartName", "/word/comments.xml")
        ov.set("ContentType", "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml")
        ctree2.write(ct_path, xml_declaration=True, encoding="UTF-8", standalone=True)

    if os.path.exists(out):
        os.remove(out)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for folder, _, files in os.walk(tmp):
            for fn in files:
                full = os.path.join(folder, fn)
                z.write(full, os.path.relpath(full, tmp).replace("\\", "/"))
    shutil.rmtree(tmp)
    print("Word 修订+批注版: %s" % out)
    print("修订(revise): %d 项 %s" % (len(rev_done), rev_done))
    print("批注(comment): %d 项 %s" % (len(cmt_done), cmt_done))
    if rev_fail:
        print("修订失败: %s" % rev_fail)
    if cmt_fail:
        print("批注失败: %s" % cmt_fail)
    if rev_fail or cmt_fail:
        sys.exit(1)


if __name__ == "__main__":
    main()
