#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话目标锚（v5.0）：在同一对话框内锁住目标，防止目标及其分解过程飘逸。

核心信念（用户明确要求）：**上下文的读取是最直接、必不可少的方法**。
所以本脚本每次 check 都真实回读上下文文件（任务解析卡、工作区最新日志、
用户画像卡），用"回读到的当前状态"对比"锚"，而不是靠模型印象判断有没有跑偏。

四类漂移：
  - goal_drift     目标被替换（task 原文关键语义变了）
  - form_drift     成果形态漂移（word→html 等）
  - scope_drift    范围漂移（约束/质量线/受众变了）
  - chain_drift    分解链漂移（技能链成员/顺序变了，且无用户改口授权）

合法变更只有一种：用户当场显式改口 → amend --reason 记录原因后更新锚。
禁止"悄悄改锚当作没漂移"——所有 amend 留痕。

用法：
  python session_anchor.py anchor --card card.json --chain A,B,C --out anchor.json
  python session_anchor.py check --anchor anchor.json --cwd <工作区> --card-now card_now.json \
                                 --chain-now A,B,C --phase "生产"
  python session_anchor.py amend --anchor anchor.json --card-now card_now.json \
                                 --chain-now A,B,C --reason "用户当场改为HTML预览版"
  python session_anchor.py show --anchor anchor.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from match_skills import norm_forms, STOPWORDS, tokenize  # noqa: E402

FORM_ALIASES = {"表格": "excel", "文档": "word", "网页": "html", "幻灯片": "ppt"}


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _read_json(p, label: str, required: bool = False):
    path = Path(p) if p else None
    if not path or not path.is_file():
        if required:
            return None, f"❌ {label}不存在：{path}"
        return None, f"{label}不存在（非致命）"
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except (json.JSONDecodeError, OSError) as exc:
        return None, f"❌ {label}读取失败：{exc}"


def _read_text(p) -> str:
    path = Path(p) if p else None
    if not path or not path.is_file():
        return ""
    try:
        # 非 UTF-8 文件（旧日志/GBK）不能让目标校验崩掉——replace 保留可读部分
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _latest_log(cwd: Path) -> Path | None:
    mem = cwd / ".workbuddy" / "memory"
    if not mem.is_dir():
        return None
    logs = sorted(mem.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    return logs[0] if logs else None


def _read_context(cwd: Path, anchor: dict) -> dict:
    """真实回读上下文——这是防漂移的直接手段，不能省。"""
    read = []
    log = _latest_log(cwd)
    log_text = _read_text(log) if log else ""
    if log:
        read.append({"kind": "workspace_log", "path": str(log), "chars": len(log_text)})

    profile_path = Path(anchor.get("profile_path") or "")
    profile_text = _read_text(profile_path) if profile_path else ""
    if profile_path and profile_path.is_file():
        read.append({"kind": "profile", "path": str(profile_path), "chars": len(profile_text)})

    # 上下文回读必须"有内容"才算数：空日志、空画像不构成有效上下文。
    # 审查发现：profile-only 或空日志仍报 ok —— 那是"读了但没读到东西"，不能宣称已校验。
    substantive = any(x["kind"] == "workspace_log" and x["chars"] > 0 for x in read)
    return {"read": read, "log_text": log_text, "profile_text": profile_text,
            "log_tail": log_text[-1200:], "substantive": substantive}


def _norm_task(text: str) -> set:
    toks = set(tokenize(text or "")) - STOPWORDS
    return {t for t in toks if len(t) >= 2}


def _similarity(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _card_fields(card: dict) -> dict:
    card = card if isinstance(card, dict) else {}
    forms = norm_forms(card.get("deliverable_forms") or [])
    return {
        "task": str(card.get("task") or ""),
        "task_type": str(card.get("task_type") or ""),
        "domain": str(card.get("domain") or ""),
        "forms": forms,
        "audience": str(card.get("audience") or ""),
        "constraints": [str(x) for x in (card.get("constraints") or [])],
        "quality_bar": str(card.get("quality_bar") or ""),
    }


def _chain_list(raw) -> list:
    if isinstance(raw, str):
        return [x.strip() for x in re.split(r"[,\s、→>]+", raw) if x.strip()]
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    return []


def cmd_anchor(args) -> int:
    card, err = _read_json(args.card, "任务解析卡", required=True)
    if err:
        print(f"❌ {err}", file=sys.stderr)
        return 2
    fields = _card_fields(card)
    if not fields["task"]:
        print("❌ 任务解析卡缺 task，无法锚定", file=sys.stderr)
        return 2
    anchor = {
        "version": "1.0",
        "anchored_at": _now(),
        "fields": fields,
        "chain": _chain_list(args.chain),
        "profile_path": str(Path(args.profile).resolve()) if args.profile else "",
        "amendments": [],
        "context_read": [],
        "_note": "目标锚：同对话框内每个阶段回读上下文校验；仅用户当场改口可 amend 留痕更新。",
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(anchor, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ 目标已锚定 → {out}")
    print(f"   目标：{fields['task'][:80]}")
    print(f"   形态：{fields['forms'] or '（未指定）'} | 链：{anchor['chain'] or '（未排）'}")
    return 0


def detect_drift(anchor: dict, card_now: dict, chain_now: list) -> list:
    base = anchor.get("fields") or {}
    cur = _card_fields(card_now)
    drifts = []

    sim = _similarity(_norm_task(base.get("task", "")), _norm_task(cur["task"]))
    if sim < 0.6:
        drifts.append({"type": "goal_drift", "severity": "高",
                       "detail": f"任务语义相似度 {sim:.2f} < 0.60",
                       "base": base.get("task", "")[:80], "now": cur["task"][:80]})

    base_forms, cur_forms = set(base.get("forms") or []), set(cur["forms"])
    if base_forms and base_forms != cur_forms:
        drifts.append({"type": "form_drift", "severity": "高",
                       "detail": f"形态从 {sorted(base_forms)} 变为 {sorted(cur_forms)}",
                       "base": sorted(base_forms), "now": sorted(cur_forms)})

    scope_keys = ("audience", "constraints", "quality_bar", "task_type", "domain")
    scope_diff = {k: {"base": base.get(k), "now": cur[k]}
                  for k in scope_keys if base.get(k) != cur[k]}
    if scope_diff:
        drifts.append({"type": "scope_drift", "severity": "中",
                       "detail": f"范围/受众/质量线变化：{list(scope_diff)}", "diff": scope_diff})

    base_chain, cur_chain = anchor.get("chain") or [], chain_now or []
    # 审查修复：原来"空链绕过"——base 有链、now 传空时不判漂移。
    # 现在只要 base 有链，now 与之不同（包括空）就判 chain_drift。
    if base_chain and base_chain != cur_chain:
        drifts.append({"type": "chain_drift", "severity": "高",
                       "detail": "技能链成员或顺序变化（含被清空）", "base": base_chain, "now": cur_chain})

    return drifts


# 上下文信号：日志尾部出现"改做别的"的强信号时，提示人工复核（不是硬漂移，避免误报）。
# 这让回读的日志内容真正参与判定，而不只是"读了打印出来"。
_CONTEXT_SWITCH_PAT = re.compile(r"(下一站|改为|改成|改做|换成|调整为|终止|暂停|不做了|取消)")


def context_signals(anchor: dict, log_text: str) -> list:
    sigs = []
    if not log_text:
        return sigs
    tail = log_text[-1200:]
    if not _CONTEXT_SWITCH_PAT.search(tail):
        return sigs
    base_task = (anchor.get("fields") or {}).get("task", "")
    # 日志出现方向切换词，但当前目标仍在锚里 → 需人工确认是哪边新
    sigs.append({"type": "context_goal_signal", "severity": "提示",
                 "detail": "工作区日志出现目标/方向切换词，请确认是否已获用户改口授权",
                 "anchored_task": base_task[:80],
                 "log_excerpt": tail[-200:]})
    return sigs


def cmd_check(args) -> int:
    anchor, err = _read_json(args.anchor, "目标锚", required=True)
    if err:
        print(f"❌ {err}", file=sys.stderr)
        return 2
    card_now, err2 = _read_json(args.card_now, "当前任务解析卡", required=True)
    if err2:
        print(f"❌ {err2}", file=sys.stderr)
        return 2

    cwd = Path(args.cwd).resolve() if args.cwd else Path.cwd()
    ctx = _read_context(cwd, anchor)
    chain_now = _chain_list(args.chain_now)
    drifts = detect_drift(anchor, card_now, chain_now)
    signals = context_signals(anchor, ctx["log_text"])

    # 上下文读取是硬要求：必须读到"非空的工作区日志"才算有效上下文。
    # 空日志 / 只有画像 / 什么都没读到 → insufficient_context，禁止宣称"已校验无漂移"。
    context_ok = ctx["substantive"]
    if drifts:
        verdict = "drift"
    elif not context_ok:
        verdict = "insufficient_context"
    else:
        verdict = "ok"

    payload = {
        "phase": args.phase or "（未指定阶段）",
        "checked_at": _now(),
        "verdict": verdict,
        "context_read": ctx["read"],
        "context_ok": context_ok,
        "context_note": "未读到非空工作区日志，不得宣称已校验" if not context_ok else "已回读有效上下文",
        "drifts": drifts,
        "context_signals": signals,
        "chain_now": chain_now,
        "log_tail": ctx["log_tail"],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"[{payload['phase']}] 目标一致性校验：{verdict}")
        print(f"  上下文回读：{len(ctx['read'])} 处" +
              ("（" + "、".join(x["kind"] for x in ctx["read"]) + "）" if ctx["read"] else " —— 无法读取，禁止宣称无漂移"))
        if not context_ok:
            print("  ⚠️ 未读到非空工作区日志——本次校验不成立，须先补上下文")
        if not drifts:
            print("  ✅ 未发现目标/形态/范围/链路漂移")
        for d in drifts:
            print(f"  ⚠️ [{d['severity']}] {d['type']}: {d['detail']}")
        for s in signals:
            print(f"  ℹ️ [{s['severity']}] {s['type']}: {s['detail']}")
    # drift=1（须处理）、insufficient_context=3（校验不成立）、ok=0
    return 1 if verdict == "drift" else (3 if verdict == "insufficient_context" else 0)


def cmd_amend(args) -> int:
    anchor, err = _read_json(args.anchor, "目标锚", required=True)
    if err:
        print(f"❌ {err}", file=sys.stderr)
        return 2
    if not args.reason or not args.reason.strip():
        print("❌ 改锚必须给出 --reason（用户当场改口的原话或依据）", file=sys.stderr)
        return 2
    card_now, err2 = _read_json(args.card_now, "当前任务解析卡", required=True)
    if err2:
        print(f"❌ {err2}", file=sys.stderr)
        return 2

    before = anchor.get("fields") or {}
    before_chain = anchor.get("chain") or []
    after = _card_fields(card_now)
    after_chain = _chain_list(args.chain_now)
    anchor.setdefault("amendments", []).append({
        "at": _now(), "reason": args.reason.strip(),
        "before": {"fields": before, "chain": before_chain},
    })
    anchor["fields"] = after
    anchor["chain"] = after_chain
    Path(args.anchor).write_text(json.dumps(anchor, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ 目标锚已按用户改口更新（留痕 {len(anchor['amendments'])} 条）：{args.reason.strip()}")
    return 0


def cmd_show(args) -> int:
    anchor, err = _read_json(args.anchor, "目标锚", required=True)
    if err:
        print(f"❌ {err}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(anchor, ensure_ascii=False, indent=2))
    else:
        f = anchor.get("fields") or {}
        print(f"锚定时间：{anchor.get('anchored_at')}")
        print(f"目标：{f.get('task', '')}")
        print(f"形态：{f.get('forms')} | 领域：{f.get('domain')}")
        print(f"链：{anchor.get('chain')}")
        print(f"改锚记录：{len(anchor.get('amendments') or [])} 条")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="会话目标锚：锁目标 + 回读上下文 + 防四类漂移")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("anchor", help="锚定目标")
    a.add_argument("--card", required=True)
    a.add_argument("--chain", default="")
    a.add_argument("--profile", default="")
    a.add_argument("--out", required=True)
    a.set_defaults(func=cmd_anchor)

    c = sub.add_parser("check", help="回读上下文并校验漂移")
    c.add_argument("--anchor", required=True)
    c.add_argument("--cwd", default="")
    c.add_argument("--card-now", required=True)
    c.add_argument("--chain-now", default="")
    c.add_argument("--phase", default="")
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=cmd_check)

    m = sub.add_parser("amend", help="用户当场改口的合法更新（留痕）")
    m.add_argument("--anchor", required=True)
    m.add_argument("--card-now", required=True)
    m.add_argument("--chain-now", default="")
    m.add_argument("--reason", required=True)
    m.set_defaults(func=cmd_amend)

    s = sub.add_parser("show", help="查看目标锚")
    s.add_argument("--anchor", required=True)
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_show)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
