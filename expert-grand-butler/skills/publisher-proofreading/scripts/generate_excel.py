# -*- coding: utf-8 -*-
"""生成审校意见 Excel（意见总表 / 差错率统计 / 三审三校台账）。

用法:
  python generate_excel.py --issues <issues.json> [--output <out.xlsx>]
数据源为 ISSUES JSON（见 references/output-spec.md）。依赖 openpyxl。
"""
import os, sys, json, argparse
from collections import OrderedDict
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

HDR_FILL = PatternFill("solid", fgColor="1F4E79")
HDR_FONT = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="微软雅黑", size=14, bold=True, color="1F4E79")
SUB_FONT = Font(name="微软雅黑", size=10, color="595959")
BODY_FONT = Font(name="微软雅黑", size=10, color="262626")
RULE_FILL = PatternFill("solid", fgColor="EAF1FB")
AI_FILL = PatternFill("solid", fgColor="F3EEFA")
MUST_FILL = PatternFill("solid", fgColor="FDE9E7")
ADV_FILL = PatternFill("solid", fgColor="FFF7E6")
REV_FILL = PatternFill("solid", fgColor="E7F4EC")
THIN = Side(style="thin", color="B8C4D6")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)


def section_of(idx, thresholds=(2, 21, 39, 59, 81)):
    names = ["引言", "4.1", "4.2", "4.3", "4.4", "4.5"]
    for i, t in enumerate(thresholds):
        if idx <= t:
            return names[i]
    return names[-1]


def style_header(ws, row, ncols, height=22):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HDR_FILL; cell.font = HDR_FONT; cell.alignment = CENTER; cell.border = BORDER
    ws.row_dimensions[row].height = height


def set_widths(ws, widths):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def fix_label(fix):
    return {"revise": "Word修订", "comment": "Word批注", "none": "清单记录"}.get(fix, str(fix))


def build(data, out):
    issues = data["issues"]
    total = int(data.get("total_chars", 0))
    must = [i for i in issues if i["level"] == "必改"]
    must_score = round(sum(i["score"] for i in must), 2)
    rate = must_score / total * 10000 if total else 0
    notes = data.get("data_check_notes", [])
    policy = data.get("policy_check_note", "")

    wb = openpyxl.Workbook()
    # ---------- Sheet1 意见总表 ----------
    ws = wb.active; ws.title = "意见总表"
    ncol = 13
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncol)
    ws["A1"] = "%s 三审三校审校意见总表" % data.get("title", "书稿")
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 30
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncol)
    ws["A2"] = "审校方式：一次跑完（规则引擎 + 智能引擎）｜共 %d 条意见（必改 %d，建议 %d）｜规则层问题已在 Word 中直接修订，语义/结构问题以批注提示" % (
        len(issues), len(must), len(issues) - len(must))
    ws["A2"].font = SUB_FONT
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 20
    headers = ["编号", "引擎", "检查维度", "所在章节", "原文摘录", "问题描述", "修改建议", "依据", "计错值", "责任环节", "级别", "处理方式", "状态"]
    hdr_row = 3
    for c, h in enumerate(headers, 1):
        ws.cell(row=hdr_row, column=c, value=h)
    style_header(ws, hdr_row, len(headers), 26)
    row = hdr_row + 1
    for it in issues:
        vals = [it["id"], it["engine"], it["dimension"], section_of(it["para"]),
                it["quote"], it["issue"], it["suggestion"], it["basis"],
                it["score"], it["stage"], it["level"], fix_label(it.get("fix")), "待确认"]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=row, column=c, value=v)
            cell.font = BODY_FONT; cell.border = BORDER
            cell.alignment = CENTER if c in (1, 2, 3, 4, 9, 10, 11, 12, 13) else LEFT
            if c == 1:
                cell.fill = RULE_FILL if it["engine"] == "规则引擎" else AI_FILL
        lvl = ws.cell(row=row, column=11)
        lvl.fill = MUST_FILL if it["level"] == "必改" else ADV_FILL
        lvl.font = Font(name="微软雅黑", size=10, bold=True,
                        color="C0392B" if it["level"] == "必改" else "B9770E")
        fc = ws.cell(row=row, column=12)
        if it.get("fix") == "revise":
            fc.fill = REV_FILL
            fc.font = Font(name="微软雅黑", size=10, bold=True, color="1E7A3C")
        ws.row_dimensions[row].height = 46
        row += 1
    set_widths(ws, [8, 10, 12, 9, 32, 38, 32, 26, 8, 9, 8, 11, 9])
    ws.freeze_panes = "A4"
    ws.auto_filter.ref = "A3:%s%d" % (get_column_letter(ncol), row - 1)
    ws.sheet_view.zoomScale = 100

    # ---------- Sheet2 差错率统计 ----------
    ws2 = wb.create_sheet("差错率统计")
    ws2.merge_cells("A1:F1")
    ws2["A1"] = "差错率统计与质量评估（口径：《图书编校质量差错率计算方法》）"
    ws2["A1"].font = TITLE_FONT
    ws2["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws2.row_dimensions[1].height = 30
    info = [
        ("全书总字数", "%d 字" % total),
        ("必改意见数 / 总意见数", "%d / %d" % (len(must), len(issues))),
        ("必改项计错值合计", "%.1f" % must_score),
        ("编校差错率（近似）", "%.2f/10000（万分之 %.2f）" % (rate, rate)),
        ("质量判定", "差错率超过 1/10000 合格线" if rate > 1 else "合格"),
    ]
    r = 4
    ws2.merge_cells("A3:B3")
    ws2["A3"] = "一、总体结论"
    ws2["A3"].font = Font(name="微软雅黑", size=12, bold=True, color="1F4E79")
    for k, v in info:
        ws2.cell(row=r, column=1, value=k).font = BODY_FONT
        ws2.cell(row=r, column=1).border = BORDER
        ws2.cell(row=r, column=1).alignment = LEFT
        vc = ws2.cell(row=r, column=2, value=v)
        vc.font = Font(name="微软雅黑", size=11, bold=True,
                       color="C0392B" if ("超过" in v or "不合格" in v) else "1E7A3C")
        vc.border = BORDER; vc.alignment = LEFT
        ws2.row_dimensions[r].height = 24
        r += 1
    ws2.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
    ws2.cell(row=r, column=1, value="说明：依据《图书质量管理规定》第五条（不超过1/10000合格）与第十七条（1‱~5‱须30天内收回改正重印，超过5‱全部收回）。%s" % data.get("total_chars_note", "")).font = SUB_FONT
    ws2.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    ws2.row_dimensions[r].height = 42
    r += 3

    ws2.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    ws2.cell(row=r, column=1, value="二、按检查维度汇总（必改项）").font = Font(name="微软雅黑", size=12, bold=True, color="1F4E79")
    r += 1
    for c, h in enumerate(["检查维度", "意见数", "计错值合计", "典型问题", "责任环节", "优先级"], 1):
        ws2.cell(row=r, column=c, value=h)
    style_header(ws2, r, 6, 24)
    r += 1
    dim_map, dim_ex = OrderedDict(), OrderedDict()
    for it in must:
        dim_map.setdefault(it["dimension"], {"n": 0, "score": 0.0})
        dim_map[it["dimension"]]["n"] += 1
        dim_map[it["dimension"]]["score"] += it["score"]
        dim_ex.setdefault(it["dimension"], it["issue"][:26])
    for dim, d in dim_map.items():
        stages = sorted({i["stage"] for i in must if i["dimension"] == dim})
        vals = [dim, d["n"], d["score"], dim_ex[dim], "、".join(stages), "高" if d["score"] >= 2 else "中"]
        for c, v in enumerate(vals, 1):
            cell = ws2.cell(row=r, column=c, value=v)
            cell.font = BODY_FONT; cell.border = BORDER
            cell.alignment = CENTER if c in (1, 2, 3, 5, 6) else LEFT
        ws2.row_dimensions[r].height = 26
        r += 1
    ws2.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    ws2.cell(row=r, column=1, value="注：计错值按《图书编校质量差错率计算方法》逐类累计；语法/逻辑/知识性差错每处计 2，整段重复计 4。").font = SUB_FONT
    ws2.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    ws2.row_dimensions[r].height = 30
    r += 3

    ws2.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    ws2.cell(row=r, column=1, value="三、逐项修正后差错率变化路径").font = Font(name="微软雅黑", size=12, bold=True, color="1F4E79")
    r += 1
    for c, h in enumerate(["修正动作", "消除计错值", "剩余计错值", "预计差错率(‱)", "是否达 1‱ 合格线"], 1):
        ws2.cell(row=r, column=c, value=h)
    style_header(ws2, r, 5, 24)
    r += 1
    # 修正路径：按计错值从大到小聚类（由 SKILL 执行时在 JSON 中提供 fix_path，可选）
    fixes = data.get("fix_path") or []
    remain = must_score
    if fixes:
        for label, drop in fixes:
            remain = round(remain - drop, 2)
            rr = round(remain / total * 10000, 2) if total else 0
            ok = "已达标" if rr <= 1 else "未达标"
            for c, v in enumerate([label, drop, remain, rr, ok], 1):
                cell = ws2.cell(row=r, column=c, value=v)
                cell.font = BODY_FONT; cell.border = BORDER
                cell.alignment = CENTER if c != 1 else LEFT
            if ok == "已达标":
                ws2.cell(row=r, column=5).font = Font(name="微软雅黑", size=10, bold=True, color="1E7A3C")
            ws2.row_dimensions[r].height = 22
            r += 1
    ws2.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    ws2.cell(row=r, column=1, value="结论：必改项全部修正后差错率可降至 0（或达标线以下）。").font = Font(name="微软雅黑", size=10, bold=True, color="1F4E79")
    ws2.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    ws2.row_dimensions[r].height = 28
    r += 3

    ws2.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    ws2.cell(row=r, column=1, value="四、数据一致性校验与政治导向审查").font = Font(name="微软雅黑", size=12, bold=True, color="1F4E79")
    r += 1
    for n in notes:
        ws2.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        c = ws2.cell(row=r, column=1, value="✓ " + n)
        c.font = Font(name="微软雅黑", size=10, color="1E7A3C")
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws2.row_dimensions[r].height = 20
        r += 1
    if policy:
        ws2.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        c = ws2.cell(row=r, column=1, value="✓ " + policy)
        c.font = Font(name="微软雅黑", size=10, color="1E7A3C")
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws2.row_dimensions[r].height = 22
    set_widths(ws2, [36, 16, 14, 16, 26, 16])

    # ---------- Sheet3 三审三校台账 ----------
    ws3 = wb.create_sheet("三审三校台账")
    ws3.merge_cells("A1:I1")
    ws3["A1"] = "三审三校责任台账（按责任环节归集待办）"
    ws3["A1"].font = TITLE_FONT
    ws3["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws3.row_dimensions[1].height = 30
    stage_order = ["初审", "复审", "终审", "一校", "二校", "三校"]
    stage_headers = ["责任环节", "意见编号", "检查维度", "原文摘录", "问题描述", "修改建议", "计错值", "处理方式", "处理状态"]
    hr = 2
    for c, h in enumerate(stage_headers, 1):
        ws3.cell(row=hr, column=c, value=h)
    style_header(ws3, hr, len(stage_headers), 24)
    row = hr + 1
    stage_fill = {
        "初审": PatternFill("solid", fgColor="E8F0FE"), "复审": PatternFill("solid", fgColor="E6F4EA"),
        "终审": PatternFill("solid", fgColor="FEF7E0"), "一校": PatternFill("solid", fgColor="FDE9E7"),
        "二校": PatternFill("solid", fgColor="F3EEFA"), "三校": PatternFill("solid", fgColor="E0F2F1"),
    }
    for st in stage_order:
        items = [i for i in issues if i["stage"] == st]
        first = True
        for it in items:
            vals = [st if first else "", it["id"], it["dimension"], it["quote"],
                    it["issue"], it["suggestion"], it["score"], fix_label(it.get("fix")), "待处理"]
            for c, v in enumerate(vals, 1):
                cell = ws3.cell(row=row, column=c, value=v)
                cell.font = BODY_FONT; cell.border = BORDER
                cell.alignment = CENTER if c in (1, 2, 3, 7, 8, 9) else LEFT
                cell.fill = stage_fill[st]
            ws3.row_dimensions[row].height = 44
            row += 1
            first = False
    set_widths(ws3, [10, 9, 12, 30, 36, 30, 8, 11, 10])
    ws3.freeze_panes = "A3"
    wb.save(out)
    print("Excel 已生成: %s" % out)
    print("意见 %d | 必改 %d | 计错 %.1f | 差错率 %.2f‱" % (len(issues), len(must), must_score, rate))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issues", required=True)
    ap.add_argument("--output", default=None)
    args = ap.parse_args()
    with open(args.issues, encoding="utf-8") as f:
        data = json.load(f)
    if args.output:
        out = args.output
    else:
        out = os.path.join(data.get("output_dir", "."),
                           os.path.splitext(os.path.basename(data.get("title", "书稿")))[0] + "_审校意见.xlsx")
    build(data, out)


if __name__ == "__main__":
    main()
