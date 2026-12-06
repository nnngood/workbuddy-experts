#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一调度决策：一个任务卡，同时给出「调哪位专家 + 调哪些技能 + 什么顺序」。

这是大掌柜的入口脚本。它把两个独立索引（scan_skills / scan_experts）合并成
一份「派工单」，解决原系统只会派技能、不会派专家的缺口。

⚠️ 输出用途边界（2026-12-06 审核反馈）：
   派工单及其分值/统计是【内部调度参考】，默认不交付给用户。
   用户要材料/表格/成品时，必须真正执行第 3 步产出交付物，不能把派工单当完成。
   分值只用于内部排序，不写进给用户的交付物——判分侧无法复核，写了等于编造。

决策逻辑（专家 vs 技能）：
  1. 任务本质是「换个视角/专业判断/多角色协作」→ 优先派专家（Team 型优先级更高）
  2. 任务本质是「产出具体交付物」→ 优先派技能链，专家仅作视角建议
  3. 两者可叠加：Team 型专家负责组织，技能链负责执行

用法：
  python dispatch.py --card card.json
  python dispatch.py --task "写一份正式项目建议书" --forms word --type "正式方案类文档"
  python dispatch.py --task "微信小程序上线前体检" --forms html --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from scan_experts import INDEX_FILE as EXPERT_INDEX, search as search_experts  # noqa: E402
from scan_skills import DATA_DIR  # noqa: E402

SKILL_INDEX = DATA_DIR / "skill_index.json"

# 任务本质判定：命中这些词说明用户要的是「专业判断/角色协作」而非单纯出件
EXPERT_FIRST_SIGNALS = [
    "专家", "帮我判断", "参谋", "顾问", "审视", "把关", "评审", "值不值",
    "该不该", "投资", "估值", "融资", "战略", "团队", "协作", "多角色",
    "分工", "模拟", "辩论", "教练", "指导", "复盘", "诊断", "体检", "审计",
]
TEAM_SIGNALS = ["团队", "协作", "多角色", "分工", "并行", "全流程", "从0到1", "交付团队"]

# 有明确交付形态词 → 技能优先（出件导向）
DELIVERABLE_SIGNALS = ["文档", "报告", "PPT", "ppt", "word", "excel", "表格", "视频",
                       "海报", "封面", "网页", "代码", "小程序", "图", "manifest", "清单"]


def load_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def decide_mode(task: str, explicit: str = "") -> str:
    if explicit in ("expert", "skill", "hybrid"):
        return explicit
    t = task or ""
    if any(k in t for k in TEAM_SIGNALS):
        return "hybrid"
    expert_hits = sum(1 for k in EXPERT_FIRST_SIGNALS if k in t)
    deliverable_hits = sum(1 for k in DELIVERABLE_SIGNALS if k in t)
    if expert_hits >= 2 and expert_hits > deliverable_hits:
        return "expert"
    if deliverable_hits >= 2:
        return "skill"
    if expert_hits >= 1:
        return "hybrid"
    return "skill"


def match_skills(card: dict, top: int) -> list:
    """复用 match_skills.py 的打分引擎，但要绕过它的 argparse。"""
    try:
        from match_skills import (  # noqa: E402
            load_index, build_df, load_usage, build_signature,
            score_skill, STOPWORDS, TIER_RULES, build_chain, norm_forms,
        )
        from scan_skills import tokenize  # noqa: E402
    except Exception as exc:
        return [{"error": f"技能引擎加载失败: {exc}"}]

    # 形态归一必须在打分前完成：dispatch 绕过 CLI，不归一会把 csv/docx 等别名
    # 直接喂给 FORM_SIGNALS[form] 导致 KeyError 崩溃（审核 T2 实测踩到）。
    card = dict(card)
    card["deliverable_forms"] = norm_forms(card.get("deliverable_forms"))
    index = load_index(Path.cwd())
    df = build_df(index)
    usage = load_usage()
    task_text = " ".join([
        card.get("task", ""),
        card.get("domain", ""),
        " ".join(card.get("keywords") or []),
        card.get("task_type", ""),
    ])
    tokens = set(tokenize(task_text)) - STOPWORDS
    signature, anchor = build_signature(tokens, df, max(1, index["count"]))
    pool = [s for s in index["skills"] if s["name"] != "skill-auto-router"]
    results = [score_skill(s, card, tokens, usage, df, max(1, index["count"]), signature, anchor)
               for s in pool]
    results = [r for r in results if r["score"] >= 15]
    results.sort(key=lambda r: (-r["score"], r["name"]))
    return results[:top]


# 四阶段能力覆盖：一个技能可覆盖多阶段；这是内部自检，防止链路被精简成「生产→质检」两节点。
STAGE_HINTS = {
    "调研": ["research", "search", "query", "discover", "investigate", "find", "scan",
             "inspect", "fetch", "crawl", "bib", "arxiv", "knowledge", "tavily", "ima"],
    "生产": ["write", "writer", "create", "generate", "build", "develop", "doc", "docx",
             "ppt", "pptx", "sheet", "code", "image", "video", "compose", "xmind", "page", "web"],
    "加工": ["format", "typeset", "convert", "polish", "distill", "refine", "style",
             "beautify", "transform", "edit", "outline", "layout", "translate", "md-to"],
    # 注意：不放泛化的 "check"——会误命中 buddy-gas-station-checkin（加油站签到）
    "质检": ["verify", "proofread", "testing", "qc", "acceptance", "validate",
             "discernment", "audit", "preflight"],
}
STAGES = ["调研", "生产", "加工", "质检"]
# 补位优先名单：关键词匹配只是兜底，通用质检/加工技能应优先于碰巧含关键词的边缘技能。
STAGE_PREFERRED = {
    "调研": ["deep-research-pro", "tavily-search", "multi-search-engine", "data-query", "wechat-article-search"],
    "生产": ["workbuddy-docx", "workbuddy-pptx", "workbuddy-sheetagent", "general-writer", "web-development"],
    "加工": ["content-distiller", "zh-md-to-docx", "format-extract", "doc-typeset", "html-to-doc"],
    "质检": ["verify-before-claim", "publisher-proofreading", "discernment-nudge", "webapp-testing", "verification-before-completion"],
}


def stage_coverage(skills: list) -> dict:
    """返回每个阶段由哪些技能承担（内部自检，不外泄分值）。"""
    covered = {s: [] for s in STAGES}
    for item in skills:
        name = item["name"].lower()
        hit = [stage for stage in STAGES if any(k in name for k in STAGE_HINTS[stage])]
        for stage in hit or ["生产"]:
            covered[stage].append(item["name"])
    return covered


def suggest_stage_skills(stage: str, limit: int = 3) -> list:
    """某阶段缺技能时，从本机索引里给出可补位的技能名（内部建议，不外泄分值）。"""
    idx = load_json(SKILL_INDEX) or {"skills": []}
    available = {s.get("name", "") for s in idx.get("skills", []) if isinstance(s, dict)}
    available.discard("skill-auto-router")
    # 先取通用优先名单里本机实存的
    found = [n for n in STAGE_PREFERRED.get(stage, []) if n in available][:limit]
    if len(found) >= limit:
        return found
    # 再用收紧后的关键词补齐
    hints = STAGE_HINTS.get(stage, [])
    for s in idx.get("skills", []):
        name = s.get("name", "")
        if name == "skill-auto-router" or name in found:
            continue
        if any(k in name.lower() for k in hints):
            found.append(name)
        if len(found) >= limit:
            break
    return found


def render(card: dict, experts: list, skills: list, mode: str) -> str:
    mode_label = {"expert": "专家优先", "skill": "技能优先", "hybrid": "专家+技能混合"}[mode]
    lines = [
        "# 大掌柜派工单（内部调度参考 · 默认不交付给用户）",
        "",
        f"- 任务：{card.get('task', '')}",
        f"- 判定模式：**{mode_label}**",
        f"- 交付形态：{', '.join(card.get('deliverable_forms') or []) or '未指定'}",
        "",
        "> 提示：分值/统计/零命中只用于内部排序，**不得写进给用户的交付物**；"
        "用户要材料/表格/成品时必须真正执行第 3 步产出，不能停在派工单。",
        "",
        "## 一、建议召唤的专家",
        "",
    ]
    # 置信度门槛：低分专家不如不派，硬凑违反「绝不硬凑」铁律
    expert_floor = 40 if mode in ("expert", "hybrid") else 45
    strong = [e for e in experts if e["score"] >= expert_floor]
    if not strong:
        lines.append("_未命中高置信角色——按「绝不硬凑」原则，**本次不派专家**，直接走下方技能链。_")
        experts = []
    else:
        experts = strong
    for e in experts[:3]:
        lines.append(f"- **{e['displayName']}**（`{e['name']}`，{e['expertType']}）— 视角建议")
        lines.append(f"  - {e['description'][:120]}")
    lines += ["", "## 二、建议调用的技能链", ""]
    if not skills:
        lines.append("_本机技能索引未命中，需走推荐市场/开放生态检索。_")
    for i, s in enumerate(skills, 1):
        tag = "【主力】" if i == 1 else ""
        lines.append(f"{i}. {tag} `{s['name']}` — {s.get('tier', '')}")
    cov = stage_coverage(skills)
    lines += ["", "## 三、四阶段覆盖自检（内部）", ""]
    for stage in STAGES:
        who = cov[stage]
        if who:
            lines.append(f"- {stage}：{'、'.join(who)}")
        else:
            suggest = suggest_stage_skills(stage)
            hint = f"建议补：{'、'.join(suggest)}" if suggest else "本机索引无可用项，走外检通道"
            lines.append(f"- {stage}：⚠️ 未覆盖——{hint}；不得静默删阶段")
    lines += [
        "",
        "## 四、执行顺序",
        "",
        "1. 若上面有 Team 型专家 → 先召唤它做任务拆解与分工。",
        "2. 按技能链顺序执行，第 1 位是主力；四阶段逐环推进，缺的阶段补最接近技能。",
        "3. 交付前必须过质检环节（若技能链末尾无质检技能，手动补 `verify-before-claim` 或 `webapp-testing`）。",
        "4. **真正产出用户要的材料/表格/文件**——派工单不是交付物。",
        "5. 交付后真实调用 `record_usage.py` 记账；没调用就不许声称已记录。",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="大掌柜统一调度：专家 + 技能 派工单")
    ap.add_argument("--card", help="任务解析卡 JSON 路径")
    ap.add_argument("--task", help="任务原话")
    ap.add_argument("--task-type", dest="task_type", default="", help="任务类型")
    ap.add_argument("--forms", default="", help="交付形态，逗号分隔")
    ap.add_argument("--domain", default="", help="领域")
    ap.add_argument("--keywords", default="", help="关键词，逗号分隔")
    ap.add_argument("--mode", choices=["expert", "skill", "hybrid"], help="强制指定模式")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.card:
        card = json.loads(Path(args.card).read_text(encoding="utf-8"))
    else:
        card = {}
    card.setdefault("task", args.task or "")
    card.setdefault("task_type", args.task_type)
    card.setdefault("domain", args.domain)
    card.setdefault("keywords", [])
    card.setdefault("deliverable_forms", [])
    if args.forms:
        card["deliverable_forms"] = [x for x in re.split(r"[,\s、]+", args.forms) if x]
    if args.keywords:
        card["keywords"] = [x for x in re.split(r"[,\s、]+", args.keywords) if x]

    mode = decide_mode(card["task"], args.mode or "")
    query = " ".join(filter(None, [card["task"], card.get("domain", ""), " ".join(card["keywords"])]))

    ex_index = load_json(EXPERT_INDEX) or {"experts": []}
    hits = search_experts(ex_index, query, top=args.top * 3)
    # 意图优先重排：当任务是「评估/判断/投资」类时，命中评估类专家的加分，
    # 避免领域词（如「微信小程序」）盖过真正的任务意图。
    INTENT_EXPERT_HINTS = {
        "expert": ["评估", "判断", "投资", "评审", "咨询", "顾问", "审计", "诊断", "策略", "分析", "研究"],
        "skill": [],
        # 团队任务靠领域词匹配即可，不要再加意图词，否则「深度研究团队」会
        # 因为描述里全是「分析/研究」而挤掉真正对口的交付团队。
        "hybrid": [],
    }
    hints = INTENT_EXPERT_HINTS.get(mode, [])
    if hints or mode == "hybrid":
        boosted = []
        for h in hits:
            e = h[2]
            text = f"{e.get('displayName', '')} {e.get('description', '')}"
            boost = sum(1 for k in hints if k in text) * 25
            if mode == "hybrid" and e.get("expertType") == "team":
                boost += 45
            boosted.append((h[0] + boost, h[1], e))
        hits = boosted
        hits.sort(key=lambda x: (-x[0], -x[1], x[2]["name"]))

    # 技能优先模式：只保留明显相关的专家（分数 ≥ 45），否则清空，
    # 避免「写建议书」被推一个八竿子打不着的连接器专家。
    if mode == "skill":
        hits = [h for h in hits if h[0] >= 45]

    # 铁律：只用免费专家。命中付费/会员/VIP/需密钥标记的降权到末尾，
    # 除非用户明确要求付费方案（由调用方在 card 里标注 allow_paid）。
    if not card.get("allow_paid"):
        # 注意：不能写「订阅」——微信小程序「订阅消息」是免费功能，会误伤。
        # 只用明确指向费用的组合词。
        PAID_HINTS = ["vip会员", "vip 会员", "付费", "需购买", "需付费", "收费", "充值",
                      "收费版", "付费版", "需要 api key", "领取 api key", "订阅制"]
        kept = []
        for h in hits:
            text = f"{h[2].get('displayName', '')} {h[2].get('description', '')}".lower()
            if not any(k in text for k in PAID_HINTS):
                kept.append(h)
        hits = kept
    experts = [{"name": h[2]["name"], "displayName": h[2]["displayName"],
                "expertType": h[2]["expertType"], "market": h[2]["market"],
                "description": h[2]["description"], "score": h[0]} for h in hits]
    skills = match_skills(card, args.top)

    if args.json:
        cov = stage_coverage(skills)
        gaps = [s for s in STAGES if not cov[s]]
        print(json.dumps({
            "_internal_use_only": "派工单与分值仅供内部调度，不得写进给用户的交付物",
            "card": card, "mode": mode, "experts": experts, "skills": skills,
            "stage_coverage": cov,
            "stage_gaps": gaps,
            "stage_suggestions": {s: suggest_stage_skills(s) for s in gaps},
        }, ensure_ascii=False, indent=2))
        return 0
    print(render(card, experts, skills, mode))
    return 0


if __name__ == "__main__":
    sys.exit(main())
