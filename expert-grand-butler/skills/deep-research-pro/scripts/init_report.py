#!/usr/bin/env python3
"""init_report.py — deep-research 报告骨架生成器（报告落盘的**唯一写入入口**）

为什么文件名必须走脚本：输出约定 `deep-research-{YYYYMMDD}-{slug}.{md,html}`
属写盘铁律——日期要按真实当天算、slug 要从主题稳定推导（≤40 字符），
交给 LLM 手拼必然漂移（日期算错 / slug 超长 / 同名文件被静默覆盖）。

**副作用声明（R8）**：本脚本**不是只读工具**——它会建目录、写文件，这是它的职责。
需要"只看不写"时用 `--dry-run`：零写入，只打印将要生成的路径与内容摘要。
pure stdlib，零第三方依赖；重复运行结果一致（同名文件默认不覆盖，需覆盖显式加 `--force`）。

退出码：0 成功 ｜ 1 目标已存在且未加 --force ｜ 2 参数错误或模板缺失
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_ROOT / "assets"
DEFAULT_TEMPLATES = {"md": ASSETS_DIR / "report-template.md",
                     "html": ASSETS_DIR / "report-template.html"}
OUTPUT_SUBDIR = Path("outputs") / "deep-research"
FILE_PREFIX = "deep-research"
SLUG_MAX = 40


def emit_err(msg: str, hint: str) -> None:
    """stderr 统一中文错误口径：一句话原因 + 建议动作（错误追随越好，agent 越能自己修）。"""
    print(f"❌ {msg}\n   → {hint}", file=sys.stderr)


def build_slug(topic: str) -> str:
    """主题 → kebab-case 短码（≤40 字符，同主题恒定可复现）。

    **为什么不能用「ascii_part 是否非空」当信息保真的判据**（D-080，防后人改回有缺陷的实现）：
    中英混排主题（如 `RAG 在库里的分布盘点`）过 `re.sub(r"[^a-z0-9]+", "-", ...)` 后只剩 `rag`，
    `if ascii_part:` 判它为真就直接返回 `rag` —— 看起来"有 slug"，实则**中文语义整段丢失**，
    属静默降质。更糟的后果是**同名互撞**：`RAG 在库里的分布盘点` 与 `RAG 使用现状` 会算出同一个
    slug，同一天第二个任务必然撞上"目标已存在"（exit 1），报告根本出不来。
    故判据改为「**是否含非 ascii 字符**」：纯 ascii 走原文归一；含非 ascii 一律补 8 位稳定哈希
    （同主题恒定、不含个人信息）——有 ascii 片段时拼在前面保可读，没有则用 `topic-` 打头。
    """
    ascii_part = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")
    digest = hashlib.sha256(topic.encode("utf-8")).hexdigest()[:8]
    has_cjk = any(ord(c) > 127 for c in topic)
    if not has_cjk:
        slug = ascii_part[:SLUG_MAX].strip("-")
        return slug if slug else f"topic-{digest}"
    if ascii_part:
        return f"{ascii_part}-{digest}"[:SLUG_MAX].strip("-")
    return f"topic-{digest}"


def parse_date(raw: str) -> str:
    """接受 YYYY-MM-DD 或 today；返回紧凑格式 YYYYMMDD。算错日期属写盘事故，故严格校验。"""
    if raw in ("today", "", "now"):
        return date.today().strftime("%Y%m%d")
    try:
        return datetime.strptime(raw, "%Y-%m-%d").strftime("%Y%m%d")
    except ValueError:
        raise ValueError(f"--date 格式应为 YYYY-MM-DD 或 today，收到 {raw!r}")


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise OSError(f"模板读取失败 {path.name}：{exc}")


def render(template: str, mapping: dict) -> str:
    """把已知占位符换成真值；**未识别的占位符原样留下**，留给 agent 填、
    并由 `check_delivery.py` 判残留（这里替它擦干净等于掩盖缺口）。"""
    out = template
    for key, val in mapping.items():
        out = out.replace("{" + key + "}", str(val))
    return out


def target_paths(outdir: Path, stamp: str, slug: str, formats: list):
    """生成目标路径清单：`deep-research-{YYYYMMDD}-{slug}.{ext}`。"""
    return [(fmt, outdir / f"{FILE_PREFIX}-{stamp}-{slug}.{fmt}") for fmt in formats]


def run(args) -> int:
    topic = (args.topic or "").strip()
    if not topic:
        emit_err("缺 --topic", "补上 --topic \"<本次检索主题>\"；主题同时决定 slug 与文件名")
        return 2

    try:
        stamp = parse_date(args.date)
    except ValueError as exc:
        emit_err(str(exc), "示例：--date 2026-10-01 或省略（默认今天）")
        return 2

    formats = [f.strip().lower() for f in (args.format or "md,html").split(",") if f.strip()]
    unknown = [f for f in formats if f not in DEFAULT_TEMPLATES]
    if unknown:
        emit_err(f"未知 --format：{','.join(unknown)}",
                 "只支持 md / html，或省略（默认两者都出）")
        return 2

    tpl_dir = Path(args.templates).resolve() if args.templates else ASSETS_DIR
    templates = {f: tpl_dir / f"report-template.{f}" for f in formats}
    missing = [p.name for p in templates.values() if not p.is_file()]
    if missing:
        emit_err(f"模板缺失：{', '.join(missing)}（查找目录 {tpl_dir}）",
                 "确认 skill 包完整（assets/ 内含两个模板），或用 --templates 指定模板目录")
        return 2

    outdir = Path(args.dir).resolve() if args.dir else (Path.cwd() / OUTPUT_SUBDIR)
    slug = build_slug(topic)
    mapping = {"主题": topic,
               "YYYY-MM-DD": f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}",
               "范围描述": args.scope or topic}
    planned = target_paths(outdir, stamp, slug, formats)

    payload = {
        "topic": topic, "slug": slug, "date": stamp, "output_dir": str(outdir),
        "formats": formats, "files": [], "skipped": [], "dry_run": bool(args.dry_run),
    }

    # 写前判据（#21 接线前提）：先查目标态，已存在且未 --force → 退出码 1，不覆盖、不落半成品
    for fmt, path in planned:
        if path.exists() and not args.force:
            payload["skipped"].append({"format": fmt, "path": str(path),
                                       "reason": "目标已存在（加 --force 才覆盖）"})

    if args.dry_run:
        for fmt, path in planned:
            payload["files"].append({"format": fmt, "path": str(path), "written": False})
        _print(payload, as_json=args.json)
        return 0

    if payload["skipped"]:
        for item in payload["skipped"]:
            emit_err(f"目标已存在，未写入：{item['path']}",
                     "换一个 --topic / --date，或显式加 --force 覆盖（覆盖请先确认旧产出已无用）")
        return 1

    outdir.mkdir(parents=True, exist_ok=True)
    for fmt, path in planned:
        content = render(read_text(templates[fmt]), mapping)
        path.write_text(content, encoding="utf-8", newline="\n")
        payload["files"].append({"format": fmt, "path": str(path), "written": True})

    _print(payload, as_json=args.json)
    return 0


def _print(payload: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print("报告骨架：")
    print(f"  主题：{payload['topic']}")
    print(f"  slug：{payload['slug']}")
    print(f"  输出目录：{payload['output_dir']}")
    tag = "（--dry-run 未写入）" if payload["dry_run"] else ""
    for item in payload["files"]:
        state = "预览" if not item["written"] else "已写入"
        print(f"  [{state}] {item['path']}{tag}")
    for item in payload["skipped"]:
        print(f"  [跳过] {item['path']} — {item['reason']}")
    if payload["formats"]:
        print("  → 下一步：填占位符后跑 scripts/check_delivery.py")


def selftest() -> int:
    """正例/反例配对自测：写在临时夹具里，跑完不留任何文件。

    为什么脚本自带自测：校验类脚本自己也需要门禁——一个恒绿的自测会让其余检查全部失效。
    """
    import tempfile
    from contextlib import redirect_stdout

    cases = []

    def check_case(name: str, ok: bool, note: str = "") -> None:
        cases.append((name, ok, note))
        print(f"  [{'ok' if ok else 'FAIL'}] {name}" + (f" — {note}" if note else ""))

    def quiet_run(opts) -> int:
        """跑 run() 但吞掉它自己的输出——自测报告只该有 [ok]/[FAIL] 两行，中间不该夹杂业务 JSON。"""
        buf = io.StringIO()
        with redirect_stdout(buf):
            return run(opts)

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        tpl = base / "assets"
        tpl.mkdir(parents=True, exist_ok=True)
        (tpl / "report-template.md").write_text("# 《{主题}》\n日期 {YYYY-MM-DD}\n",
                                                encoding="utf-8", newline="\n")
        (tpl / "report-template.html").write_text("<h1>{主题}</h1>\n",
                                                 encoding="utf-8", newline="\n")
        outdir = base / "outputs" / "deep-research"

        def mk(extra):
            opts = {"topic": "测试主题", "json": True, "date": "2026-10-01",
                    "format": "md,html", "force": False, "dry_run": False,
                    "dir": str(outdir), "templates": str(tpl), "scope": ""}
            opts.update(extra)
            return argparse.Namespace(**opts)

        check_case("slug·ascii 主题", build_slug("Compare A and B") == "compare-a-and-b",
                   build_slug("Compare A and B"))
        check_case("slug·纯 ascii 不含哈希", build_slug("deep-research") == "deep-research",
                   build_slug("deep-research"))
        cn = build_slug("对比两份指南")
        check_case("slug·纯中文主题退化为稳定哈希", cn.startswith("topic-") and len(cn) == 14, cn)
        check_case("slug·同主题可复现", build_slug("对比两份指南") == cn)
        check_case("slug·长度 ≤40", len(build_slug("x" * 200)) <= SLUG_MAX)

        # D1 互撞反例（L11③：只跑一次会静默退化，故**常驻**自测）：
        # 两条共享英文前缀、语义不同的中英混排主题 → 必须得到不同 slug，
        # 否则同一天第二个任务会因"目标已存在"无法出报告。
        rag_a = build_slug("RAG 在库里的分布盘点")
        rag_b = build_slug("RAG 使用现状")
        check_case("D1·混排主题保留 ascii 片段且不互撞", rag_a != rag_b, f"{rag_a} vs {rag_b}")
        check_case("D1·混排 slug 带哈希后缀（非裸 rag）",
                   rag_a.startswith("rag-") and len(rag_a) > 4, rag_a)
        check_case("D1·混排 slug 稳定可复现", build_slug("RAG 在库里的分布盘点") == rag_a)
        check_case("D1·纯中文不互撞", build_slug("检索改造验收") != build_slug("检索改造复盘"),
                   f"{build_slug('检索改造验收')} vs {build_slug('检索改造复盘')}")

        check_case("date·紧凑格式", parse_date("2026-10-01") == "20261001")
        try:
            parse_date("10/01/2026")
            check_case("date·非法格式应报错", False)
        except ValueError:
            check_case("date·非法格式应报错", True)

        rc = quiet_run(mk({"dry_run": True}))
        check_case("dry-run 退出码 0", rc == 0, f"rc={rc}")
        check_case("dry-run 零写入", not outdir.exists(), f"outdir exists={outdir.exists()}")

        rc = quiet_run(mk({}))
        produced = sorted(p.name for p in outdir.glob("deep-research-*")) if outdir.exists() else []
        check_case("正式写入退出码 0", rc == 0, f"rc={rc}")
        check_case("双格式产出", len(produced) == 2, ",".join(produced))
        check_case("文件名前缀符合约定",
                   all(n.startswith("deep-research-20261001-") for n in produced), ",".join(produced))
        check_case("占位符已替换主题",
                   "测试主题" in (outdir / produced[0]).read_text(encoding="utf-8"),
                   produced[0] if produced else "")

        rc = quiet_run(mk({}))
        check_case("重跑退出码 1（不静默覆盖）", rc == 1, f"rc={rc}")
        rc = quiet_run(mk({"force": True}))
        check_case("--force 退出码 0", rc == 0, f"rc={rc}")

        rc = quiet_run(mk({"topic": "  ", "force": True}))
        check_case("空主题退出码 2", rc == 2, f"rc={rc}")
        rc = quiet_run(mk({"format": "pdf", "force": True}))
        check_case("未知 format 退出码 2", rc == 2, f"rc={rc}")
        rc = quiet_run(mk({"templates": str(base / "nope")}))
        check_case("模板缺失退出码 2", rc == 2, f"rc={rc}")

        # D1 端到端互撞验证（放在最后，避免提前建目录影响前面的 dry-run 断言）：
        # 两条共享英文前缀的中英混排主题，同一天同一目录各生成一次 → 都必须成功出报告。
        rc_a = quiet_run(mk({"topic": "RAG 在库里的分布盘点"}))
        rc_b = quiet_run(mk({"topic": "RAG 使用现状"}))
        rag_files = sorted(p.name for p in outdir.glob(f"deep-research-*-{build_slug('RAG 在库里的分布盘点')}.*")) \
            + sorted(p.name for p in outdir.glob(f"deep-research-*-{build_slug('RAG 使用现状')}.*"))
        check_case("D1·两混排主题各自落盘成功（不互撞）", rc_a == 0 and rc_b == 0, f"rc={rc_a},{rc_b}")
        check_case("D1·产出两份独立文件", len(set(rag_files)) == 4, ",".join(rag_files))

    n_ok = sum(1 for _, ok, _ in cases if ok)
    print(f"selftest: {n_ok}/{len(cases)} 通过")
    return 0 if n_ok == len(cases) else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="init_report.py",
        description="deep-research 报告骨架生成器：算日期/slug、建目录、填已知占位符落盘",
        epilog="示例：python scripts/init_report.py --topic \"对比 A 与 B\" --dry-run")
    ap.add_argument("--topic", required=False, help="检索主题（必填；决定 slug 与文件名）")
    ap.add_argument("--dir", help=f"输出目录，默认 <当前工作区>/{OUTPUT_SUBDIR.as_posix()}/")
    ap.add_argument("--date", default="today", help="日期 YYYY-MM-DD 或 today（默认 today）")
    ap.add_argument("--format", default="md,html", help="产出格式，逗号分隔：md,html（默认两者）")
    ap.add_argument("--scope", default="", help="范围描述（填入模板 {范围描述} 占位符）")
    ap.add_argument("--force", action="store_true", help="允许覆盖同名文件（默认不覆盖）")
    ap.add_argument("--dry-run", action="store_true", help="只打印将要生成的路径，不写任何文件")
    ap.add_argument("--templates", help="模板目录（默认 skill 包内 assets/）")
    ap.add_argument("--json", action="store_true", help="输出 JSON，便于机器消费")
    ap.add_argument("--self-test", dest="self_test", action="store_true",
                    help="跑内置正/反例自测（临时夹具，跑完不留文件）")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_test:
        return selftest()
    return run(args)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass  # waiver: DP-210 编码重配失败仅降级输出，语义不变
    sys.exit(main())
