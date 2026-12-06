#!/usr/bin/env python3
"""check_delivery.py — deep-research 交付自检（**只读**工具）

为什么它存在：交付规范里「条件块必须清理」是最易漏的一步（部位条款 / 证据表列数 /
占位符 / `[外]` 附 URL），此前只写在自检清单里靠人肉勾选，而这一项恰恰机器 100% 判得了
——按 DP-211「执行者做不做得到」判，它本就该交给脚本。

**副作用声明（R8 / DP-219）**：**全程只读**——不修改、不新建、不删除任何被检文件，
连输出目录都不创建；输出只走 stdout/stderr。
故意不设「自动修复」：自动删块会掩盖「检索结论本身缺失」这个信号，修订权留给 agent。

退出码：0 通过 ｜ 1 有 ERROR（`--strict` 下 WARN 也算失败）｜ 2 用法或路径错误
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# ───────── 判据常量（每条判据都注明它替人拦住的是什么） ─────────
# 占位符：模板里的 `{中文档位}` 与 `{YYYY-MM-DD}/{N}/{M}` 一类。CSS 的 `{...}` 不在匹配域，
# 故第一类要求含中文、第二类要求全大写/全大写+连字符，避免把合法内容误判成未填的坑。
PH_CN = re.compile(r"\{[^{}\n]*[一-鿿][^{}\n]*\}")
PH_UPPER = re.compile(r"\{(?:[A-Z][A-Z0-9_-]*|YYYY-MM-DD|YYYYMMDD)\}")
RESIDUAL_LINKS = ("[[wikilink]]", "[[文件A]]", "[[文件B]]", "[[概念页]]",
                  'href="#"', "https://example.com", "TODO:")
# 旧名检测器：下列字符串是**被扫描对象本体**（历史别名），不是本 skill 的品牌残留。
OLD_NAMES = ("深度搜索", "deep-search", "deep_search", "Deep-Search", "DEEP-SEARCH")
NAME_REPORT_MARK = ("深度检索报告", "deep-research-report")
FILENAME_RE = re.compile(r"^deep-research-\d{8}-[a-z0-9-]+\.(md|html)$")
REQUIRED_MD_SECTIONS = ("范围", "核心结论", "关键要点", "证据清单", "来源分区")
URL_RE = re.compile(r"https?://[^\s)\]|>\"]+")
EXT_MARK = "[外]"
SOURCE_TARGET = (15, 30)      # 软指标：唯一来源数目标区间（外部检索）

SEV_ERROR, SEV_WARN = "ERROR", "WARN"


class Finding(dict):
    def __init__(self, severity: str, code: str, message: str, path: str = "", hint: str = ""):
        super().__init__(severity=severity, code=code, message=message, path=path, hint=hint)


def iter_files(target: Path):
    """展开待检目标：目录 → 递归取 .md/.html；单文件 → 原样返回。"""
    if target.is_file():
        return [target]
    if not target.is_dir():
        return None
    out = []
    for ext in (".md", ".html"):
        out.extend(sorted(target.rglob(f"*{ext}")))
    return out


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return f"__READ_ERROR__{exc}"


def check_placeholders(text: str, path: Path):
    """未替换的占位符 / 示例链接 → ERROR。这是「模板没擦干净」的唯一机器信号。"""
    out = []
    for pat, note in ((PH_CN, "中文档位"), (PH_UPPER, "大写档位")):
        for m in pat.finditer(text):
            snap = text[max(0, m.start() - 20):m.end() + 20].replace("\n", " ")
            # 代码块 / 示例域豁免：段的」正在教人写模板，里面的 {...} 是说明不是残留
            if m.group(0).strip("{}").isupper() and "模板" in snap:
                continue
            out.append(Finding(SEV_ERROR, "P1", f"占位符残留（{note}）：{m.group(0)}",
                               str(path), "把该档位换成真值；换不出真值说明这块结论本身没查到 → 降级为未覆盖"))
    for tok in RESIDUAL_LINKS:
        if tok in text:
            out.append(Finding(SEV_ERROR, "P2", f"示例链接残留：{tok}", str(path),
                               "替换为真实 wikilink / URL；外链必须点得开"))
    return out


def _table_rows(text: str):
    """抽出表格：md 表按 `|` 行；html 表按 <tr> 内的 <th>/<td>。返回 [(行数, 单元格文本列表)]。"""
    rows = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|") and s.count("|") >= 3:
            cells = [c.strip() for c in s.strip("|").split("|")]
            if not re.match(r"^[:=\-\s|]+$", line.replace("|", "")):
                rows.append(("md", cells))
    for tbl in re.findall(r"<table.*?</table>", text, re.S | re.I):
        for tr in re.findall(r"<tr.*?</tr>", tbl, re.S | re.I):
            cells = [re.sub(r"<[^>]+>", "", c).strip()
                     for c in re.findall(r"<t[hd].*?</t[hd]>", tr, re.S | re.I)]
            if cells:
                rows.append(("html", cells))
    return rows


def check_evidence_columns(text: str, path: Path):
    """证据表列数：未启用进阶模块必须 4 列；5 列必须配「口径与来源」块。"""
    out = []
    has_block = ("口径与来源" in text) or ("口径" in text and "数据状态" in text)
    for kind, cells in _table_rows(text):
        head = "".join(cells)
        if "结论摘要" not in head and "支撑" not in head:
            continue
        n = len(cells)
        if n not in (4, 5):
            out.append(Finding(SEV_ERROR, "C1",
                               f"{kind} 证据表列数={n}（应为 4；启用口径时为 5）", str(path),
                               "表头与**每一行**同步增删 `口径` 列——只改表头会造成整表错位"))
        elif n == 5 and not has_block:
            out.append(Finding(SEV_ERROR, "C2",
                               "证据表有 5 列但缺「口径与来源」区块", str(path),
                               "补上该区块，或删掉 `口径` 列退回 4 列"))
        elif n == 4 and ("口径" in head):
            out.append(Finding(SEV_ERROR, "C3",
                               "表头含 `口径` 但整表只有 4 列", str(path),
                               "要么给每一行补口径值，要么连表头一起删掉该列"))
    return out


def check_external_urls(text: str, path: Path):
    """每条 `[外]` 结论必须能追到 URL——没有出处的外部主张 = 不可追溯。"""
    out = []
    for m in re.finditer(re.escape(EXT_MARK), text):
        window = text[max(0, m.start() - 240):m.start() + 240]
        if not URL_RE.search(window):
            line_no = text[:m.start()].count("\n") + 1
            out.append(Finding(SEV_ERROR, "E1",
                               f"第 {line_no} 行的外部结论附近没有 URL", str(path),
                               "补 URL；补不上就该结论改为「未覆盖」，别让它以结论形态存在"))
    return out


def check_source_count(text: str, path: Path):
    """唯一来源数软指标 15-30（只 WARN：够不够深是judgement，机器只报数量偏离）。"""
    if EXT_MARK not in text:
        return []
    urls = {u.rstrip(".,;") for u in URL_RE.findall(text)}
    n = len(urls)
    if n == 0:
        return [Finding(SEV_WARN, "S1", "标了外部结论但一个 URL 都没有", str(path),
                        "要么补 URL，要么去掉外部标记")]
    if n < SOURCE_TARGET[0]:
        return [Finding(SEV_WARN, "S2",
                        f"唯一来源 {n} 个，低于目标下限 {SOURCE_TARGET[0]}", str(path),
                        "补 2-3 组关键词变体再检一轮；确实检索不到就在「研究方法」里写明缺口")]
    return []


def check_old_names(text: str, path: Path):
    """旧名残留扫描（更名后的一致性兜底）。"""
    out = []
    for old in OLD_NAMES:
        for m in re.finditer(re.escape(old), text):
            line_no = text[:m.start()].count("\n") + 1
            out.append(Finding(SEV_ERROR, "N1",
                               f"第 {line_no} 行残留旧名：{old}", str(path),
                               "改为 deep-research / 「深度检索」；产出 tag 用 deep-research-report"))
    return out


def check_filename(text: str, path: Path):
    """文件名约定。看起来是本 skill 产出却不合规 → ERROR；无关文件 → WARN 不误伤。"""
    name = Path(path).name
    if FILENAME_RE.match(name):
        return []
    is_ours = any(mark in text for mark in NAME_REPORT_MARK)
    hint = ("用 scripts/init_report.py 重新生成，不要手改文件名——"
            "日期/slug 错了会让后续检索与归档找不到它")
    if is_ours:
        return [Finding(SEV_ERROR, "F1", f"文件名不符合约定：{name}", str(path), hint)]
    return [Finding(SEV_WARN, "F2", f"文件名不符合约定：{name}（非本 skill 产出特征，可能只是同目录文件）",
                    str(path), hint)]


def check_md_sections(text: str, path: Path):
    """md 底稿固定段落齐全（缺 `证据清单`/`来源分区` = 结论不可溯源）。"""
    if Path(path).suffix.lower() != ".md":
        return []
    missing = [s for s in REQUIRED_MD_SECTIONS if s not in text]
    if not missing:
        return []
    return [Finding(SEV_WARN, "M1", f"md 缺固定段落：{'/'.join(missing)}", str(path),
                    "按 delivery.md 第四节模板补齐；「仅整理不解释」模式可省关键要点，其余不可省")]


def check_research_block(text: str, path: Path):
    """纯内部检索却留着「研究方法」块 → 条件块没清理干净（最经典的一处漏网）。"""
    has_ext = EXT_MARK in text
    has_block = "研究方法" in text
    if has_block and not has_ext:
        return [Finding(SEV_WARN, "B1", "无外部检索却保留了「研究方法」区块", str(path),
                        "删掉该区块（它只在启用外部检索时存在）")]
    return []


# 判据接线表（DP-216）：下列每个 check_* 都在 main() 的这一行被串起来调用，
# 不存在「定义了却没被调用」的校验——校验存在 ≠ 校验被调用，故显式列在这里。
CHECKS = [
    ("占位符与示例链接", check_placeholders),
    ("证据表列数", check_evidence_columns),
    ("外部结论附 URL", check_external_urls),
    ("唯一来源数", check_source_count),
    ("旧名残留", check_old_names),
    ("文件名约定", check_filename),
    ("md 固定段落", check_md_sections),
    ("条件块清理", check_research_block),
]


def scan(target: Path, strict: bool):
    files = iter_files(target)
    if files is None:
        return 2, [], f"路径不存在：{target}"
    if not files:
        return 2, [], f"目录内没有 .md / .html 产出：{target}"
    findings = []
    for path in files:
        text = read_text(path)
        if text.startswith("__READ_ERROR__"):
            findings.append(Finding(SEV_ERROR, "R1", f"读取失败：{text}", str(path),
                                    "检查文件编码（应为 UTF-8）与读权限"))
            continue
        for label, fn in CHECKS:
            findings.extend(fn(text, path))
    n_err = sum(1 for f in findings if f["severity"] == SEV_ERROR)
    n_warn = sum(1 for f in findings if f["severity"] == SEV_WARN)
    code = 1 if (n_err or (strict and n_warn)) else 0
    return code, findings, f"{len(files)} 个文件：ERROR {n_err} / WARN {n_warn}"


def selftest() -> int:
    """正/反例配对自测：好产出应全绿，脏产出应恰中被 -1 的判据。临时夹具，跑完不留文件。"""
    import tempfile
    cases = []

    def check_case(name: str, ok: bool, note: str = "") -> None:
        cases.append(ok)
        print(f"  [{'ok' if ok else 'FAIL'}] {name}" + (f" — {note}" if note else ""))

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        good = root / "deep-research-20261001-demo.md"
        good.write_text(
            "---\ntags: [deep-research-report, status/review]\n---\n"
            "# 深度检索报告：《demo》\n## 范围\n## 核心结论\n"
            "- [外] 结论1 https://a.example.com/x\n"
            "## 关键要点\n## 证据清单\n| # | 结论摘要 | 支撑 | 来源 |\n|---|---|---|---|\n"
            "| 1 | x | [外] | https://a.example.com/x |\n"
            "## 来源分区\n### 公开信息\n", encoding="utf-8", newline="\n")

        code, findings, note = scan(good, strict=False)
        n_err = [f for f in findings if f["severity"] == SEV_ERROR]
        check_case("干净产出退出码 0", code == 0, note)
        check_case("干净产出零 ERROR", not n_err,
                   ";".join(f"{f['code']}:{f['message']}" for f in n_err))
        check_case("列数/外部 URL 判据对好产出不误报",
                   not [f for f in findings if f["code"] in ("C1", "C2", "E1")])
        check_case("软指标确实给出了 WARN（不是零输出）",
                   any(f["code"] == "S2" for f in findings), note)

        bad = root / "deep-research-20261001-bad.md"
        bad.write_text(
            "# 深度检索报告：《bad》\n"
            "- [外] 结论没有出处\n"
            "未替换：{主题} {YYYY-MM-DD} [[wikilink]] href=\"#\" 旧名 深度搜索\n"
            "| # | 结论摘要 | 支撑 | 口径 | 来源 |\n|---|---|---|---|---|\n| 1 | a | [内] | v1 | x |\n",
            encoding="utf-8", newline="\n")
        code, findings, _ = scan(bad, strict=False)
        codes = {f["code"] for f in findings if f["severity"] == SEV_ERROR}
        check_case("脏产出退出码 1", code == 1, f"rc={code}")
        check_case("占位符残留被抓", "P1" in codes and "P2" in codes, ",".join(sorted(codes)))
        check_case("无 URL 的外部结论被抓", "E1" in codes)
        check_case("5 列无口径块被抓", "C2" in codes)
        check_case("旧名残留被抓", "N1" in codes)

        check_case("文件名约定：非本产出只 WARN",
                   any(f["code"] == "F2" for f in check_filename("随便一段不是报告的话", "notes.txt")))
        check_case("文件名约定：本产出不合规则 ERROR",
                   any(f["code"] == "F1" for f in check_filename("深度检索报告", "abc.md")))

        code, findings, note = scan(root, strict=True)
        check_case("--strict 下 WARN 也计失败", code == 1, note)
        code, _, note = scan(root / "nonexistent", strict=False)
        check_case("路径不存在 → 退出码 2", code == 2, note)

    n_ok = sum(1 for c in cases if c)
    print(f"selftest: {n_ok}/{len(cases)} 通过")
    return 0 if n_ok == len(cases) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="check_delivery.py",
        description="deep-research 交付自检（只读）：占位符 / 条件块 / 外部 URL / 源数 / 旧名残留",
        epilog="退出码 0 通过 ｜ 1 有 ERROR（--strict 下 WARN 也计）｜ 2 用法或路径错误")
    ap.add_argument("target", nargs="?", help="产出文件或目录（默认 <工作区>/outputs/deep-research/）")
    ap.add_argument("--strict", action="store_true", help="WARN 也计失败（发布前用）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--self-test", dest="self_test", action="store_true", help="跑内置正/反例自测")
    args = ap.parse_args(argv)

    if args.self_test:
        return selftest()

    target = Path(args.target).resolve() if args.target else (Path.cwd() / "outputs" / "deep-research")
    code, findings, note = scan(target, args.strict)

    if args.json:
        print(json.dumps({"target": str(target), "note": note, "findings": findings},
                         ensure_ascii=False, indent=2))
        return code

    print(f"交付自检：{target}")
    print(f"  {note}")
    if not findings:
        print("  ✅ 无 ERROR / WARN——可以宣布交付完成")
        return code
    for f in findings:
        print(f"  [{f['severity']}] {f['code']} {Path(f['path']).name}：{f['message']}")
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
