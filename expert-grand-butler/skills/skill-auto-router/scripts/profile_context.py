#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读取用户使用习惯与记忆规则，产出结构化的「用户画像卡」（零第三方依赖）。

数据来源（全部自动发现，不写死工作区路径）：
  1) 用户级强制记忆   ~/.workbuddy/user-*/MEMORY.md、~/.workbuddy/MEMORY.md
  2) 当前工作区日志   <cwd>/.workbuddy/memory/YYYY-MM-DD.md（按日期倒序）
  3) 项目级长期记忆   <cwd>/.workbuddy/memory/MEMORY.md
  4) 显式补充         --extra 指向的任意 md 文件

设计铁律（遵守用户「架构设计铁律」）：
  - **无硬顶、不静默截断**：所有发现的来源全部读取并列入 sources；
    截断只在用户显式给 --max-field-chars 时发生，且必须写入 truncated 标记。
  - **路径不写死**：用户目录从 Path.home() 发现，工作区从 --cwd / 环境变量 / 当前目录发现。
  - **只提取、不编造**：每条规则都带 source 指示来自哪一类文件；读不到就如实为空。

输出：
  stdout JSON（默认）或 --out 指定文件。画像卡供 dispatch.py / match_skills.py 内部使用，
  属于内部调度参考，默认不写进给用户的交付物。

用法：
  python profile_context.py
  python profile_context.py --cwd D:/workbuddycunchu/2026-11-24-22-52-15 --out user_profile.json
  python profile_context.py --compact     # 只看人读摘要
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = SCRIPT_DIR.parent / "data"
PROFILE_FILE = DATA_DIR / "user_profile.json"

# 标题关键词 → 归入画像卡字段。命中后其下正文（含列表）全部归到该字段。
SECTION_RULES = [
    ("hard_rules", ["强制记忆", "校准协议", "自我校准", "核查三问", "架构设计铁律", "架构铁律",
                    "强制】", "红线", "不可破", "纪律", "必须遵守", "禁止", "强制流程"]),
    ("preferences", ["协作偏好", "偏好", "使用习惯", "习惯", "沟通风格"]),
    ("current_focus", ["当前关注", "当前正在", "现在正在", "近期动态"]),
    ("next_step", ["下一站", "下一步", "下一个准确目的"]),
    ("domain_context", ["服务的目标", "服务目标", "业务目标", "产品路线", "目标"]),
    ("identity", ["我是谁", "身份", "用户身份", "我是", "我是干"]),
]

# 需要从全文中单独抓取的字段（不依赖标题结构）
INLINE_PATTERNS = {
    "user_name": [r"用户身份[:：]\s*([^\s，。,\n]+)"],
    "delivery_rhythm": [r"交付节奏[^\n]*", r"先\s*HTML[^\n]*"],
}

# 编号列表里的粗体标签（如 "6. **服务的目标** — ..."）常被整段归到上层标题，
# 这里按标签名单独抽取，避免「业务领域 / 下一站」丢失。按标签整行纳入，不截断。
LABEL_FIELD_RULES = [
    ("domain_context", ["服务的目标", "服务目标", "业务目标", "产品路线"]),
    ("next_step", ["下一站", "下一步"]),
    ("current_focus", ["我现在正在干什么", "当前正在", "目前在做"]),
    ("identity", ["我是谁", "用户身份"]),
]
LABEL_LINE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s*)?\*\*(.+?)\*\*\s*(?:[—–:\-]\s*)?(.*)$")

# 生成匹配信号时保留的高价值习惯词（只在同档排序中做小权重加成，不进领域语义分）
# 只放【通用协作习惯】词，绝不写死某个项目/领域的业务词。
# 业务领域由 domain_context 字段动态带入，不进 SIGNAL_KEYWORDS——否则画像脚本
# 会变成"给车姑姑定制的硬编码"，换用户/换项目即失效（审查代理指出，已修）。
SIGNAL_KEYWORDS = [
    "表格", "清单", "结构化", "白话", "先给结论", "简洁", "截图", "根因", "核实", "查证",
    "不凭印象", "不盲目", "第五关", "审查", "回归", "质检", "自检", "反向验证", "行为模拟",
    "双无上下文", "HTML", "Word", "PPT", "预览", "正式版", "双版本", "呈报", "可验证",
    "完整", "不偷懒", "不遗漏", "傻瓜式", "非专业用户", "阶段推进", "自主完成", "真机",
]


def read_text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return ""


def discover_user_memory() -> list:
    """发现用户级记忆文件：user-*/MEMORY.md + ~/.workbuddy/MEMORY.md，全部纳入。"""
    home = Path.home()
    base = home / ".workbuddy"
    found = []
    if base.is_dir():
        for p in sorted(base.glob("user-*/MEMORY.md")):
            found.append(p)
        direct = base / "MEMORY.md"
        if direct.is_file() and direct not in found:
            found.append(direct)
    return found


def discover_workspace(s: str | None) -> tuple:
    """工作区解析优先级：--cwd > 会话变量 > 当前目录。返回 (workspace, logs, project_mem)。"""
    raw = s or os.environ.get("WORKBUDDY_WORKSPACE") or os.environ.get("WORKBUDDY_CWD")
    ws = Path(raw).resolve() if raw else Path.cwd().resolve()
    mem = ws / ".workbuddy" / "memory"
    logs, project = [], []
    if mem.is_dir():
        logs = sorted(
            [p for p in mem.glob("*.md") if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.md", p.name)],
            reverse=True,
        )
        pm = mem / "MEMORY.md"
        if pm.is_file():
            project = [pm]
    return ws, logs, project


def _clean(line: str) -> str:
    """去掉 markdown 列表/引用/加粗噪声，保留可读文本。"""
    t = line.strip()
    t = re.sub(r"^(?:[-*+]\s+|>\s+|\d+[.)]\s+)", "", t)
    t = t.replace("**", "").replace("`", "")
    return t.strip()


def parse_sections(text: str) -> dict:
    """按标题切段，把每段正文归入画像卡字段。保留全部内容，不截断。"""
    out = {k: [] for k, _ in SECTION_RULES}
    current = None
    buf = []
    for line in text.splitlines():
        m = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", line)
        if m:
            if current and buf:
                out[current].append(buf)
            heading = m.group(1)
            current = None
            for key, words in SECTION_RULES:
                if any(w in heading for w in words):
                    current = key
                    break
            buf = []
            continue
        if current:
            if line.strip():
                buf.append(line)
            elif buf:
                out[current].append(buf)
                buf = []
    if current and buf:
        out[current].append(buf)

    # 每段内的列表项/段落行逐条落卡，去掉空行与纯标题
    result = {}
    for key, blocks in out.items():
        items = []
        for block in blocks:
            for line in block:
                c = _clean(line)
                if c and not c.startswith("#") and len(c) > 1 and c not in items:
                    items.append(c)
        result[key] = items
    return result


def parse_inline(text: str) -> dict:
    out = {}
    for field, pats in INLINE_PATTERNS.items():
        hits = []
        for pat in pats:
            for m in re.finditer(pat, text):
                # 捕获组字段（如 user_name）取 group(1)，避免把标签前缀写进值
                raw = m.group(1) if m.lastindex else m.group(0)
                v = _clean(raw)
                if v and v not in hits:
                    hits.append(v)
        out[field] = hits

    # 粗体标签行：把嵌在别的章节里的「服务的目标/下一站」等单独捞出来
    for line in text.splitlines():
        m = LABEL_LINE.match(line)
        if not m:
            continue
        label, tail = m.group(1).strip(), _clean(m.group(2))
        for field, words in LABEL_FIELD_RULES:
            if any(w in label for w in words):
                item = f"{label}：{tail}" if tail else label
                if item not in out.setdefault(field, []):
                    out[field].append(item)
                break
    return out


def build_signals(profile: dict) -> list:
    """从画像卡文本中抽取对技能匹配有价值的习惯词（去重、保序）。"""
    parts = []
    for k in ("hard_rules", "preferences", "current_focus", "domain_context", "delivery_rhythm"):
        v = profile.get(k, [])
        if isinstance(v, list):
            parts.extend(str(x) for x in v)
        else:
            parts.append(str(v or ""))
    blob = " ".join(parts)
    return [kw for kw in SIGNAL_KEYWORDS if kw.lower() in blob.lower()]


def truncate_field(value, limit: int):
    """仅在用户显式要求时限幅，并显式标记 truncated（绝不静默）。"""
    if limit <= 0:
        return value, False
    if isinstance(value, str):
        return (value[:limit], True) if len(value) > limit else (value, False)
    if isinstance(value, list):
        kept, cut = [], False
        for v in value:
            if len(kept) >= limit:
                cut = True
                break
            kept.append(v)
        return kept, cut
    return value, False


def main() -> int:
    ap = argparse.ArgumentParser(description="读取用户习惯与记忆规则，产出结构化用户画像卡")
    ap.add_argument("--cwd", help="当前工作区路径（默认环境变量或当前目录）")
    ap.add_argument("--extra", action="append", default=[], help="追加一个 md 文件作为画像来源")
    ap.add_argument("--out", help="画像卡 JSON 输出路径")
    ap.add_argument("--max-field-chars", type=int, default=0,
                    help="显式限幅（0=不限幅，默认不限幅；限幅时必须显式标记 truncated）")
    ap.add_argument("--compact", action="store_true", help="打印人读摘要而非 JSON")
    args = ap.parse_args()

    ws, logs, project_mem = discover_workspace(args.cwd)
    user_mem = discover_user_memory()
    extras = []
    for raw in args.extra:
        p = Path(raw).resolve()
        if p.is_file():
            extras.append(p)
        else:
            # 显式拒绝，不静默丢弃（架构铁律：降级必须可见）
            print(f"⚠️ --extra 文件不存在，已忽略：{p}", file=sys.stderr)
    all_sources = user_mem + logs + project_mem + extras

    merged = {k: [] for k, _ in SECTION_RULES}
    inline_all = {k: [] for k in INLINE_PATTERNS}
    read = []
    for p in all_sources:
        text = read_text(p)
        if not text:
            continue
        read.append(str(p))
        parsed = parse_sections(text)
        for key in merged:
            for item in parsed.get(key, []):
                if item not in merged[key]:
                    merged[key].append(item)
        inline = parse_inline(text)
        for key, vals in inline.items():
            bucket = inline_all.setdefault(key, [])
            for v in vals:
                if v not in bucket:
                    bucket.append(v)
            # 标签级抽取的字段合并进主字段（保留整行，不截断）
            if key in merged:
                for v in vals:
                    if v not in merged[key]:
                        merged[key].append(v)

    # 工作区日志本身就代表"当前在干什么"，整段入域上下文（按日期倒序，最新在前）
    for p in logs:
        text = read_text(p)
        if not text:
            continue
        for line in text.splitlines():
            c = _clean(line)
            if c.startswith("#") or not c:
                continue
            if c.startswith(("用户", "当前", "结论", "经验", "下一站", "阻塞", "修复", "关键")) \
                    and c not in merged["current_focus"]:
                merged["current_focus"].append(c)

    profile = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "workspace": str(ws),
        "sources": read,
        "source_counts": {"user_memory": len(user_mem), "workspace_logs": len(logs),
                          "project_memory": len(project_mem), "extra": len(extras)},
        "identity": merged["identity"],
        "user_name": (inline_all.get("user_name") or [""])[0],
        "hard_rules": merged["hard_rules"],
        "preferences": merged["preferences"],
        "current_focus": merged["current_focus"],
        "next_step": merged["next_step"],
        "domain_context": merged["domain_context"],
        "delivery_rhythm": inline_all.get("delivery_rhythm", []),
        "signals": build_signals(merged | {"delivery_rhythm": inline_all["delivery_rhythm"]}),
        "truncated": False,
    }

    if args.max_field_chars > 0:
        for key in ("hard_rules", "preferences", "current_focus", "next_step", "domain_context"):
            val, cut = truncate_field(profile[key], args.max_field_chars)
            profile[key] = val
            profile["truncated"] = profile["truncated"] or cut

    payload = json.dumps(profile, ensure_ascii=False, indent=2)
    if args.out:
        p = Path(args.out).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(payload, encoding="utf-8")
    if args.compact:
        print(f"工作区：{profile['workspace']}")
        print(f"来源：{len(read)} 个（用户记忆 {len(user_mem)} / 工作区日志 {len(logs)} / 项目记忆 {len(project_mem)} / 补充 {len(extras)}）")
        for key, label in [("hard_rules", "硬规则"), ("preferences", "协作偏好"),
                           ("current_focus", "当前关注"), ("next_step", "下一站"),
                           ("domain_context", "业务领域"), ("signals", "匹配信号")]:
            vals = profile[key]
            print(f"\n[{label}] {len(vals)} 条")
            for v in vals[:6]:
                print(f"  - {v[:100]}")
            if len(vals) > 6:
                print(f"  ... 其余 {len(vals) - 6} 条已保留在 JSON 中（未截断）")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
