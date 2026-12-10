#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v7.0 用户协作协议（四条规则的可执行部分）。

规则① 防跑偏：big 判定大活 → brief 出大白话三要素简报 → 用户确认后才排链执行。
规则② 借专家脑：expertize template/check——隐藏工作、精准概念、专家级指令三项齐全。
规则③ 反向采访：interview——隐性标准/判断依据/不合格红线三类，一次只问一个，状态留痕。
规则④ 狂想+铁证：evidence check/render——精简点+量级提升点、3 条翻车反例且证据绑定到交付物实物（file:/contains:/sha256:，绝不执行任意命令）。

设计原则：
- 只做结构校验与状态管理，不替 agent 编造内容；缺证据一律非零退出，禁止空口完成。
- 与免确认/"只交X"共存：脚本产出默认内部数据，是否落纸由 agent 按用户显式指令决定。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

BIG_FORMS = {"word", "ppt", "excel", "pdf", "html", "code", "video",
             "image", "3d", "map", "audio", "chart"}
VAGUE_MARKERS = ["说不清", "讲不清", "不知道怎么", "你看着办", "看着办", "你定",
                 "大概", "差不多", "随便", "帮我弄一下", "搞一下", "看着弄"]
PLACEHOLDERS = ["待补充", "TBD", "TODO", "暂无", "待定", "N/A"]
CATEGORIES = ["隐性标准", "判断依据", "不合格红线"]
QUESTION_BANK = {
    "隐性标准": [
        "这份东西交到谁手里？他看到哪几点就会认为这次做成了？",
        "如果只能用一句话说明“这次合格”，这句话会是什么？",
    ],
    "判断依据": [
        "两种做法二选一时，你按什么拍板——成本、速度、还是能长期复用？",
        "有没有你心里已经默认、但还没说出来的取舍标准？",
    ],
    "不合格红线": [
        "出现什么情况你会判定这次白做了、必须重来？",
        "有没有哪类错误是绝对不能出现的，即使其他部分都做得好？",
    ],
}
STEP_FALLBACK = [
    "核准要什么成果、给谁看、什么算合格",
    "挑对口的免费技能并排序",
    "按调研→生产→加工→质检实际执行",
    "交付前逐条对照反例与证据验收",
]


def _load_json(path: str, required: bool = True) -> dict:
    if not path:
        return {}
    p = Path(path).expanduser()
    if not p.is_file():
        if required:
            raise ValueError(f"文件不存在: {p}")
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"读取 JSON 失败: {p} — {e}") from e
    if not isinstance(data, dict):
        raise ValueError(f"JSON 顶层必须是对象: {p}")
    return data


def _text(value) -> str:
    return str(value).strip() if value is not None else ""


def _strict_strings(value, field: str) -> list:
    """类型是硬校验：不因为坏数据静默放宽判定。"""
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise ValueError(f"{field} 必须是非空字符串数组")
    return [x.strip() for x in value]


def _has_placeholder(text: str) -> bool:
    return any(p.lower() in text.lower() for p in PLACEHOLDERS)


def _informational(text: str, min_chars: int = 8) -> bool:
    """空话检测：至少有足够的信息字符，且不是单一字符堆砌。"""
    chars = [c for c in text if c.isalnum()]
    if len(chars) < min_chars:
        return False
    return max(Counter(chars).values()) * 2 <= len(chars)


def is_big(card: dict, chain=None) -> dict:
    """大活判定：要产出实体交付物 / 多种形态 / 多技能链 / 有质量线。"""
    forms = _strict_strings(card.get("deliverable_forms"), "deliverable_forms")
    material = [f for f in forms if f in BIG_FORMS]
    reasons = []
    if len(forms) >= 2:
        reasons.append("多种交付形态: " + "/".join(forms))
    if material:
        reasons.append("实体交付物: " + "/".join(material))
    if chain and len(chain) >= 2:
        reasons.append("多技能链: " + "→".join(str(x) for x in chain))
    if _text(card.get("quality_bar")):
        reasons.append("有明确质量线")
    return {"big": bool(reasons), "reasons": reasons}


def vagueness(card: dict, user_text: str = "") -> dict:
    """需求模糊判定：说不清信号词 / 无领域无关键词 / 关键项缺三条以上。"""
    text = " ".join([_text(card.get("task")), user_text])
    markers = [m for m in VAGUE_MARKERS if m in text]
    missing = [k for k in ("domain", "audience", "constraints", "quality_bar")
               if not card.get(k)]
    vague = bool(markers) or (not _text(card.get("domain")) and not (card.get("keywords") or [])) or len(missing) >= 3
    return {"vague": bool(vague), "markers": markers, "missing": missing}


def build_brief(card: dict, chain=None) -> dict:
    """大白话开工简报：核心目标 / 要解决的问题 / 分几步。不含任何内部打分数字。"""
    goal = _text(card.get("task")) or _text(card.get("task_type")) or "（目标未提取，请先确认）"
    parts = []
    audience = _text(card.get("audience"))
    if audience:
        parts.append(f"给{audience}用")
    domain = _text(card.get("domain"))
    if domain:
        parts.append(f"属于{domain}领域")
    constraints = _strict_strings(card.get("constraints"), "constraints")
    if constraints:
        parts.append("要求" + "、".join(constraints))
    quality = _text(card.get("quality_bar"))
    if quality:
        parts.append(f"质量线是{quality}")
    problem = "；".join(parts) if parts else "把这件事做成能直接用的成果，而不是停在建议"
    steps = [str(x) for x in chain] if chain else STEP_FALLBACK[:]
    return {
        "核心目标": goal,
        "要解决的问题": problem,
        "分几步": steps,
        "需要用户确认": is_big(card, chain)["big"],
        "量级提升提问": "有没有更精简、且能带来数量级提升的做法？（开工前先自问，不许照搬旧路）",
    }


def cmd_big(args) -> int:
    card = _load_json(args.card)
    chain = [c.strip() for c in args.chain.split(",") if c.strip()] if args.chain else None
    result = is_big(card, chain)
    result["vagueness"] = vagueness(card, args.user_text or "")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_brief(args) -> int:
    card = _load_json(args.card)
    chain = [c.strip() for c in args.chain.split(",") if c.strip()] if args.chain else None
    brief = build_brief(card, chain)
    if args.no_confirm:
        waiver = _text(args.waiver)
        if not waiver:
            raise ValueError("免确认必须带 --waiver 用户原话/无人值守说明，禁止凭空跳过确认")
        brief["需要用户确认"] = False
        brief["确认豁免"] = waiver
    if args.json:
        print(json.dumps(brief, ensure_ascii=False, indent=2))
    else:
        print(f"核心目标：{brief['核心目标']}")
        print(f"要解决的问题：{brief['要解决的问题']}")
        print("分几步：")
        for i, step in enumerate(brief["分几步"], 1):
            print(f"  {i}. {step}")
        print(f"等确认：{'是' if brief['需要用户确认'] else '否'}")
        print(f"自问：{brief['量级提升提问']}")
    return 0


def cmd_expertize(args) -> int:
    if args.template:
        print(json.dumps({
            "hidden_work": ["高手会做、但你没意识到的事（≥2 条）"],
            "concepts": ["这件事的精准概念/术语（≥2 条）"],
            "rewritten": "把原始需求重写成专家级指令（含上面的概念）",
        }, ensure_ascii=False, indent=2))
        return 0
    data = _load_json(args.file)
    errors = []
    try:
        hidden = _strict_strings(data.get("hidden_work"), "hidden_work")
        concepts = _strict_strings(data.get("concepts"), "concepts")
    except ValueError as e:
        print(json.dumps({"ok": False, "errors": [str(e)]}, ensure_ascii=False), file=sys.stderr)
        return 1
    rewritten = _text(data.get("rewritten"))
    if len(hidden) < 2:
        errors.append("hidden_work 少于 2 条：没讲清高手会做什么")
    if len(concepts) < 2:
        errors.append("concepts 少于 2 条：没给精准概念")
    if not _informational(rewritten, 8):
        errors.append("rewritten 是空话：没把需求重写成专家级指令")
    for label, items, minimum in (("hidden_work", hidden, 8), ("concepts", concepts, 2)):
        for item in items:
            if _has_placeholder(item):
                errors.append(f"{label} 含占位词: {item}")
            if not _informational(item, minimum):
                errors.append(f"{label} 是空话: {item}")
    if _has_placeholder(rewritten):
        errors.append("rewritten 含占位词")
    if concepts and rewritten and not any(c in rewritten for c in concepts):
        errors.append("rewritten 未使用给出的精准概念")
    ok = not errors
    print(json.dumps({"ok": ok, "errors": errors,
                      "hidden_work": hidden, "concepts": concepts},
                     ensure_ascii=False, indent=2))
    return 0 if ok else 1


def _new_state() -> dict:
    return {"asked": [], "answers": {}, "current": None,
            "current_category": None, "complete": False}


def cmd_interview(args) -> int:
    state_path = Path(args.state).expanduser() if args.state else None
    state = _new_state()
    if state_path and state_path.is_file():
        state.update(_load_json(str(state_path), required=False))
    for key, default in _new_state().items():
        state.setdefault(key, default)
    if (not isinstance(state["asked"], list)
            or any(c not in CATEGORIES for c in state["asked"])):
        raise ValueError("采访状态 asked 字段非法：只能包含三类标准名")
    if not isinstance(state["answers"], dict):
        raise ValueError("采访状态 answers 字段必须是对象")
    if state["current"] is not None and not isinstance(state["current"], str):
        raise ValueError("采访状态 current 字段非法")
    card = _load_json(args.card, required=False)
    domain = _text(card.get("domain"))

    # 显式免确认：跳过采访但留痕。凭据必须是用户原话或无人值守环境说明
    if args.waiver is not None:
        waiver = _text(args.waiver)
        if not waiver:
            raise ValueError("--waiver 不能为空：跳过采访必须留凭据")
        state["waiver"] = waiver
        state["current"] = None
        state["current_category"] = None
        state["complete"] = True
        if state_path:
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"skipped": True, "waiver": waiver,
                          "question": "（已按免确认凭据跳过采访）", "category": None,
                          "complete": True, "asked": state["asked"]},
                         ensure_ascii=False, indent=2))
        return 0

    # 先把上一问的回答落账（有问必答才推进）
    if args.answer is not None:
        answer = _text(args.answer)
        if not answer:
            raise ValueError("--answer 不能为空：空回答不算采访完成")
        if state.get("current"):
            state["answers"][state["current"]] = answer
            state["current"] = None
            state["current_category"] = None

    if not state.get("current"):
        remaining = [c for c in CATEGORIES if c not in state["asked"]]
        if remaining:
            category = remaining[0]
            question = QUESTION_BANK[category][len([c for c in state["asked"] if c == category]) % len(QUESTION_BANK[category])]
            if domain:
                question = f"关于「{domain}」：{question}"
            state["current"] = question
            state["current_category"] = category
            state["asked"].append(category)
        else:
            state["complete"] = True
    # 全部问完且当前问题已答才算完成；问出最后一问时仍是 pending
    state["complete"] = (not [c for c in CATEGORIES if c not in state["asked"]]
                         and not state.get("current"))
    if state_path:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    out = {"question": state.get("current") or "（三类隐性标准已问完，可以开工）",
           "category": state.get("current_category"),
           "complete": bool(state["complete"]),
           "asked": state["asked"],
           "pending_answer": bool(state.get("current"))}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def _evidence_path(evidence: str):
    """取出证据指向的路径；用于绑定交付物清单。"""
    if evidence.startswith("file:"):
        return Path(evidence[5:].strip()).expanduser()
    for prefix in ("contains:", "sha256:"):
        if evidence.startswith(prefix):
            body = evidence[len(prefix):]
            if "::" in body:
                return Path(body.split("::", 1)[0].strip()).expanduser()
    return None


def _check_content_evidence(evidence: str) -> tuple:
    """声明式证据校验：只查交付物内容与哈希，绝不执行 JSON 里的任意命令。

    file:<path>              真实文件（且必须是文件，不是目录）
    contains:<path>::<text>  文件里确实含有该字样
    sha256:<path>::<hash>    文件内容的 SHA-256 与声明一致
    """
    if evidence.startswith("contains:"):
        body = evidence[9:]
        if "::" not in body:
            return False, "contains 证据格式错误：应为 contains:<路径>::<字样>"
        raw_path, needle = body.split("::", 1)
        p = Path(raw_path.strip()).expanduser()
        if not p.is_file():
            return False, f"contains 证据文件不存在: {p}"
        if not needle.strip():
            return False, "contains 证据字样为空"
        content = p.read_text(encoding="utf-8", errors="replace")
        if needle.strip() not in content:
            return False, f"contains 证据不成立：{p} 不含「{needle.strip()}」"
        return True, f"内容核实：{p.name} 含「{needle.strip()}」"
    if evidence.startswith("sha256:"):
        body = evidence[7:]
        if "::" not in body:
            return False, "sha256 证据格式错误：应为 sha256:<路径>::<哈希>"
        raw_path, digest = body.split("::", 1)
        p = Path(raw_path.strip()).expanduser()
        if not p.is_file():
            return False, f"sha256 证据文件不存在: {p}"
        actual = hashlib.sha256(p.read_bytes()).hexdigest()
        if actual.lower() != digest.strip().lower():
            return False, f"sha256 不匹配：声明={digest.strip()} 实际={actual}"
        return True, f"哈希核实：{p.name} sha256={actual}"
    return False, "未知证据格式"


def _check_evidence(data: dict) -> tuple:
    errors = []
    deliverables = _strict_strings(data.get("deliverables"), "deliverables")
    if not deliverables:
        errors.append("deliverables 为空：没有交付物可核")
    for d in deliverables:
        if not Path(d).expanduser().is_file():
            errors.append(f"交付物不存在或不是文件: {d}")
    allowed = {Path(d).expanduser().resolve() for d in deliverables}
    plan = data.get("plan") or {}
    for key, label in (("simpler", "精简点"), ("leap", "量级提升点")):
        value = _text(plan.get(key)) if isinstance(plan, dict) else ""
        if not _informational(value, 6) or _has_placeholder(value):
            errors.append(f"plan.{key}（{label}）缺失或空话")
    cases = data.get("failure_cases") or []
    evidence_checks = []
    if not isinstance(cases, list) or len(cases) < 3:
        errors.append("failure_cases 少于 3 条：必须列 3 个翻车反例")
        cases = []
    else:
        cases = cases[:3]
        for i, case in enumerate(cases, 1):
            if not isinstance(case, dict):
                errors.append(f"反例{i} 不是对象")
                continue
            for key in ("case", "evidence", "verify"):
                value = _text(case.get(key))
                if not _informational(value, 6) or _has_placeholder(value):
                    errors.append(f"反例{i}.{key} 缺失或空话")
            evidence = _text(case.get("evidence"))
            evidence_path = _evidence_path(evidence)
            if evidence_path is not None and evidence_path.resolve() not in allowed:
                errors.append(f"反例{i} 证据未绑定交付物清单: {evidence_path}")
            if evidence.startswith("file:"):
                target = Path(evidence[5:].strip()).expanduser()
                ok, detail = (True, f"文件核实：{target}") if target.is_file() else (
                    False, f"证据指向的文件不存在: {target}")
            elif evidence.startswith(("contains:", "sha256:")):
                ok, detail = _check_content_evidence(evidence)
            else:
                ok, detail = False, "证据必须标注 file:/contains:/sha256: 并指向真实交付物"
            evidence_checks.append({"case": i, "evidence": evidence, "ok": ok, "detail": detail})
            if not ok:
                errors.append(f"反例{i} 证据未通过: {detail}")
    claim = _text(data.get("claim"))
    if not _informational(claim, 6) or _has_placeholder(claim):
        errors.append("claim 缺失或空话：不许空口说完成")
    return errors, deliverables, cases, plan, evidence_checks


def cmd_evidence(args) -> int:
    data = _load_json(args.file)
    errors, deliverables, cases, plan, evidence_checks = _check_evidence(data)
    if args.check:
        print(json.dumps({"ok": not errors, "errors": errors,
                          "case_count": len(cases),
                          "evidence_checks": evidence_checks},
                         ensure_ascii=False, indent=2))
        return 0 if not errors else 1
    if errors:
        print("铁证校验未通过，禁止渲染“已完成”：", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    lines = ["### 方案取舍", f"- 精简点：{_text(plan.get('simpler'))}",
             f"- 量级提升点：{_text(plan.get('leap'))}", "",
             "### 交付铁证：3 个翻车反例与证据"]
    for i, case in enumerate(cases[:3], 1):
        lines.extend([f"{i}. **翻车反例**：{_text(case.get('case'))}",
                      f"   - 证据：{_text(case.get('evidence'))}",
                      f"   - 怎么验：{_text(case.get('verify'))}"])
    lines.extend(["", "### 交付物（已核实存在）"])
    for d in deliverables:
        p = Path(d).expanduser()
        lines.append(f"- `{p}`（{p.stat().st_size} 字节）")
    print("\n".join(lines))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="v7.0 用户协作协议：防跑偏/借专家脑/反向采访/狂想+铁证")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("big", help="判定是否大活（需简报确认）")
    p.add_argument("--card", required=True)
    p.add_argument("--chain", default="")
    p.add_argument("--user-text", default="")
    p.set_defaults(func=cmd_big)

    p = sub.add_parser("brief", help="生成大白话开工简报")
    p.add_argument("--card", required=True)
    p.add_argument("--chain", default="")
    p.add_argument("--no-confirm", action="store_true", help="用户显式免确认/无人值守")
    p.add_argument("--waiver", default="", help="免确认凭据：用户原话，必填于 --no-confirm")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("expertize", help="借专家脑：模板与三项完整性校验")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--template", action="store_true")
    group.add_argument("--file")
    p.set_defaults(func=cmd_expertize)

    p = sub.add_parser("interview", help="反向采访：一次只问一个问题")
    p.add_argument("--state", help="采访状态 JSON（记录已问与回答）")
    p.add_argument("--card", default="")
    p.add_argument("--answer", help="回答当前问题，推进下一问")
    p.add_argument("--waiver", default=None, help="显式免凭据：用户原话/无人值守说明，跳过采访并留痕")
    p.set_defaults(func=cmd_interview)

    p = sub.add_parser("evidence", help="狂想+铁证：校验/渲染反例与证据")
    p.add_argument("--file", required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="只校验，输出 JSON")
    group.add_argument("--render", action="store_true", help="校验通过后渲染用户可见段落")
    p.set_defaults(func=cmd_evidence)

    args = ap.parse_args()
    try:
        return args.func(args)
    except ValueError as e:
        print(f"delivery_contract: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
