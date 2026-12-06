#!/usr/bin/env python3
"""check_learnings.py — deep-research 学习条目校验（**只读**工具）

为什么它存在：phase 10「写学习条目」此前只有正文声明 + 人肉勾选的自检清单第 7 项，
执行点与调用方双缺 → 两年下来零条目。**校验存在 ≠ 校验被调用**，本脚本就是那条被调用的校验。

**副作用声明（R8 / DP-219）**：**全程只读**——不改、不新建、不删除任何文件（连目录都不建），
结果只走 stdout/stderr。想确认"当前有没有条目、格式对不对"直接跑本命令即可，它不会碰任何东西。

退出码：0 通过 ｜ 1 有 ERROR（`--strict` 下 WARN 也计失败）｜ 2 用法或文件错误
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FILE = SKILL_ROOT / "state" / "learnings.md"
REQUIRED_FIELDS = ("触发 Query", "歧义/坑点", "消解方式", "可复用映射",
                   "结果质量", "下次建议", "校验")
ENTRY_HEAD = re.compile(r"^###\s*\[?(\d{4}-\d{2}-\d{2})\]?\s*(.*)$")
FIELD_LINE = re.compile(r"^[-*]\s*([^：:]{2,16})\s*[：:]\s*(.*)$")
DEDUP_THRESHOLD = 30

# 隐私正则（learnings 只记方法学，不记隐私原文——这几条是最后一道网）
PRIVACY_PATTERNS = [
    ("身份证", re.compile(r"\b\d{17}[\dXx]\b")),
    ("手机号", re.compile(r"\b1[3-9]\d{9}\b")),
    ("邮箱", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")),
    ("个人绝对目录", re.compile(r"(?:[A-Za-z]:[\\/]|[\\/])(?:Users|home|Documents)[\\/][^\s，。）)]+",
                             re.IGNORECASE)),
]

SEV_ERROR, SEV_WARN = "ERROR", "WARN"


class Finding(dict):
    def __init__(self, severity: str, code: str, message: str, hint: str = ""):
        super().__init__(severity=severity, code=code, message=message, hint=hint)


def strip_fenced(text: str) -> str:
    """剔除围栏代码块——否则「条目模板示例」会被误判成一条真实条目。"""
    out, in_fence = [], False
    for line in text.splitlines():
        s = line.lstrip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            out.append("")
            continue
        out.append("" if in_fence else line)
    return "\n".join(out)


def parse_entries(text: str):
    """切分条目：`### [YYYY-MM-DD] 主题` 起，至下一个同级标题止。"""
    entries, cur = [], None
    for line in strip_fenced(text).splitlines():
        m = ENTRY_HEAD.match(line.strip())
        if m:
            if cur:
                entries.append(cur)
            cur = {"date": m.group(1), "topic": m.group(2).strip(),
                   "fields": {}, "lineno": 0, "raw": []}
            continue
        if line.startswith("### ") or line.startswith("## "):
            if cur:
                entries.append(cur)
                cur = None
            continue
        if cur is None:
            continue
        cur["raw"].append(line)
        fm = FIELD_LINE.match(line.strip())
        if fm:
            cur["fields"][fm.group(1).strip()] = fm.group(2).strip()
    if cur:
        entries.append(cur)
    return entries


def check_entry_fields(entries, text: str):
    """七字段齐全——缺任一字段说明这条精华以后仍无法被复用。"""
    out = []
    for e in entries:
        missing = [f for f in REQUIRED_FIELDS if f not in e["fields"]]
        if missing:
            out.append(Finding(SEV_ERROR, "L1",
                               f"条目 `{e['date']} {e['topic']}` 缺字段：{'/'.join(missing)}",
                               "按 references/learnings-loop.md 第二节的七字段模板补全"))
        empty = [f for f in REQUIRED_FIELDS
                 if f in e["fields"] and not e["fields"][f].strip(" <>：:")]
        if empty and not missing:
            out.append(Finding(SEV_WARN, "L2",
                               f"条目 `{e['date']} {e['topic']}` 字段为空：{'/'.join(empty)}",
                               "空字段等同于没写；写不出就明写「无」，不要留空位"))
    return out


def check_entry_dates(entries, text: str):
    """日期必须能解析——经验条目的时间性是「先验是否还新鲜」的唯一依据。"""
    out = []
    for e in entries:
        try:
            datetime.strptime(e["date"], "%Y-%m-%d")
        except ValueError:
            out.append(Finding(SEV_ERROR, "D1",
                               f"条目日期不可解析：{e['date']}",
                               "格式须为 YYYY-MM-DD；不确定就写今天的真实日期"))
    return out


def check_privacy(entries, text: str):
    """隐私原文扫描：身份证 / 手机号 / 邮箱 / 个人绝对目录 → ERROR。"""
    out = []
    body = strip_fenced(text)
    for name, pat in PRIVACY_PATTERNS:
        for m in pat.finditer(body):
            line_no = body[:m.start()].count("\n") + 1
            out.append(Finding(SEV_ERROR, "V1",
                               f"第 {line_no} 行疑似隐私（{name}）：{m.group(0)[:24]}…",
                               "删掉原文，改写成抽象方法（如「某用户的个人目录」），learnings 只记方法学"))
    return out


def check_dedup_cadence(entries, text: str):
    """条数提醒：≥30 条就该回看去重一次（人肉纪律，机器只负责提醒，不替人删）。"""
    n = len(entries)
    if n >= DEDUP_THRESHOLD:
        return [Finding(SEV_WARN, "Q1",
                        f"条目已达 {n} 条（≥{DEDUP_THRESHOLD}）",
                        "做一次去重回看：高频的口语→规范映射反哺 user-context 的默认词表")]
    return []


def check_duplicate_topics(entries, text: str):
    """重复主题：同一 slug 反复出现通常是「每次都记同一件事」，说明先验没被真正吸收。"""
    seen, out = {}, []
    for e in entries:
        key = re.sub(r"\s+", "", e["topic"]).lower()
        if not key:
            continue
        seen[key] = seen.get(key, 0) + 1
    for key, n in seen.items():
        if n > 1:
            out.append(Finding(SEV_WARN, "Q2", f"重复主题 {n} 次：{key}",
                               "合并同类条目，或把稳定结论升级为通用规则而不是重复记流水"))
    return out


# 判据接线表（DP-216）：下列每个 check_* 都在 main() 中被 CHECKS 列表串起来调用，
# 不留「定义了没被调用」的死校验。签名统一 (entries, text) 便于批量调。
CHECKS = [
    ("七字段齐全", check_entry_fields),
    ("日期可解析", check_entry_dates),
    ("隐私扫描", check_privacy),
    ("去重节奏", check_dedup_cadence),
    ("重复主题", check_duplicate_topics),
]


def scan(path: Path, strict: bool):
    if not path.is_file():
        return 2, [], (f"learnings 文件不存在：{path}",
                       "首次运行尚未产生条目属正常；要写条目先读 references/learnings-loop.md")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return 2, [], (f"读取失败：{exc}", "检查文件编码（应为 UTF-8）与读权限")

    entries = parse_entries(text)
    findings = []
    for label, fn in CHECKS:
        findings.extend(fn(entries, text))
    n_err = sum(1 for f in findings if f["severity"] == SEV_ERROR)
    n_warn = sum(1 for f in findings if f["severity"] == SEV_WARN)
    note = f"{len(entries)} 条：ERROR {n_err} / WARN {n_warn}"
    return (1 if (n_err or (strict and n_warn)) else 0), findings, note


def selftest() -> int:
    """正/反例配对自测：临时夹具，跑完不留文件。"""
    import tempfile
    cases = []

    def check_case(name: str, ok: bool, note: str = "") -> None:
        cases.append(ok)
        print(f"  [{'ok' if ok else 'FAIL'}] {name}" + (f" — {note}" if note else ""))

    with tempfile.TemporaryDirectory() as td:
        good = Path(td) / "learnings.md"
        good.write_text(
            "### [2026-10-01] 对比两份指南\n"
            "- 触发 Query：对比 A 和 B 有什么不同\n"
            "- 歧义/坑点：用户说的「那份指南」指代不明\n"
            "- 消解方式：先 Glob 定两套文件，再按维度拆\n"
            "- 可复用映射：那份指南 → A 指南（2025 版）\n"
            "- 结果质量：命中，边界条款需回原文核\n"
            "- 下次建议：先让用户点名版本号再检索\n"
            "- 校验：check_learnings 退出码 0\n", encoding="utf-8", newline="\n")
        entries = parse_entries(good.read_text(encoding="utf-8"))
        check_case("解析出 1 条条目", len(entries) == 1, str(len(entries)))
        code, findings, note = scan(good, strict=True)
        check_case("合规条目退出码 0", code == 0, note)
        check_case("七字段齐全不误报", not check_entry_fields(entries, ""))

        fenced = Path(td) / "fenced.md"
        fenced.write_text(
            "> 模板：\n```\n### [YYYY-MM-DD] <主题>\n- 触发 Query：<用户原话>\n```\n",
            encoding="utf-8", newline="\n")
        check_case("围栏里的模板示例不算条目", parse_entries(fenced.read_text(encoding="utf-8")) == [])

        bad = Path(td) / "bad.md"
        bad.write_text(
            "### [2026-13-45] 缺字段且带隐私\n"
            "- 触发 Query：查一下这个人的记录\n"
            "- 歧义/坑点：手机号 13800138000，邮箱 jack@example.com\n"
            "- 消解方式：见 C:/Users/somebody/Documents/notes\n"
            "### [2026-10-01] 重复主题\n"
            "- 触发 Query：x\n- 歧义/坑点：y\n- 消解方式：z\n- 可复用映射：w\n"
            "- 结果质量：v\n- 下次建议：u\n- 校验：t\n", encoding="utf-8", newline="\n")
        code, findings, note = scan(bad, strict=False)
        codes = {f["code"] for f in findings if f["severity"] == SEV_ERROR}
        warn_codes = {f["code"] for f in findings if f["severity"] == SEV_WARN}
        check_case("脏条目退出码 1", code == 1, note)
        check_case("缺字段被抓", "L1" in codes, ",".join(sorted(codes)))
        check_case("日期不可解析被抓", "D1" in codes)
        check_case("手机号/邮箱/绝对目录被抓", sum(1 for f in findings if f["code"] == "V1") >= 3, note)

        dup = Path(td) / "dup.md"
        body = "".join(
            f"### [2026-10-0{i}] 同一主题\n- 触发 Query：a\n- 歧义/坑点：b\n- 消解方式：c\n"
            f"- 可复用映射：d\n- 结果质量：e\n- 下次建议：f\n- 校验：g\n" for i in (1, 2))
        dup.write_text(body, encoding="utf-8", newline="\n")
        check_case("重复主题被抓（WARN）",
                   any(f["code"] == "Q2" for f in check_duplicate_topics(
                       parse_entries(dup.read_text(encoding="utf-8")), "")))
        check_case("重复条目用 --strict 会失败", scan(dup, strict=True)[0] == 1)

        many = Path(td) / "many.md"
        many.write_text("".join(
            f"### [2026-10-01] 主题{i}\n- 触发 Query：a\n- 歧义/坑点：b\n- 消解方式：c\n"
            f"- 可复用映射：d\n- 结果质量：e\n- 下次建议：f\n- 校验：g\n"
            for i in range(DEDUP_THRESHOLD + 1)), encoding="utf-8", newline="\n")
        check_case("≥30 条触发去重提醒",
                   any(f["code"] == "Q1" for f in check_dedup_cadence(
                       parse_entries(many.read_text(encoding="utf-8")), "")))

        code, _, note = scan(Path(td) / "nope.md", strict=False)
        check_case("文件不存在 → 退出码 2", code == 2, note)

    n_ok = sum(1 for c in cases if c)
    print(f"selftest: {n_ok}/{len(cases)} 通过")
    return 0 if n_ok == len(cases) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="check_learnings.py",
        description="deep-research 学习条目校验（只读）：七字段 / 日期 / 隐私 / 重复主题",
        epilog="退出码 0 通过 ｜ 1 有 ERROR（--strict 下 WARN 也计）｜ 2 用法或文件错误")
    ap.add_argument("--file", help=f"learnings 文件，默认 <skill>/state/learnings.md")
    ap.add_argument("--strict", action="store_true", help="WARN 也计失败")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--self-test", dest="self_test", action="store_true", help="跑内置正/反例自测")
    args = ap.parse_args(argv)

    if args.self_test:
        return selftest()

    target = Path(args.file).resolve() if args.file else DEFAULT_FILE
    code, findings, info = scan(target, args.strict)

    if isinstance(info, tuple):
        note, hint = info
        payload = {"target": str(target), "note": note, "hint": hint, "findings": []}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"学习条目校验：{target}\n  {note}\n  → {hint}")
        return code

    if args.json:
        print(json.dumps({"target": str(target), "note": info, "findings": findings},
                         ensure_ascii=False, indent=2))
        return code

    print(f"学习条目校验：{target}")
    print(f"  {info}")
    if not findings:
        print("  ✅ 条目格式与隐私均通过")
        return code
    for f in findings:
        print(f"  [{f['severity']}] {f['code']} {f['message']}")
        if f["hint"]:
            print(f"          → {f['hint']}")
    return code


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass  # waiver: DP-210 编码重配失败仅降级输出，语义不变
    sys.exit(main())
