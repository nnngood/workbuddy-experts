#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""纯技能调度决策：一个任务卡 → 一条技能链 + 四阶段覆盖自检 + 缺口补位建议。

v3.0 起本脚本【只调度技能，不调度专家】。agent 型专家没有标准通道调用其他专家
（spawn 团员是 team 型主理人专属、且只能调同包团员），所以"派专家"是做不到的承诺，
已从调度链路中彻底移除。专业判断类任务同样用技能链完成（调研技能 + 领域技能 + 质检技能）。

⚠️ 输出用途边界：
   派工单及其分值/统计是【内部调度参考】，默认不交付给用户。
   用户要材料/表格/成品时，必须真正执行第 3 步产出交付物，不能把派工单当完成。
   分值只用于内部排序，不写进给用户的交付物——判分侧无法复核，写了等于编造。

用法：
  python dispatch.py --card card.json
  python dispatch.py --task "写一份正式项目建议书" --forms word --task-type "正式方案类文档"
  python dispatch.py --task "评估这个项目该不该投资" --forms research --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from scan_skills import DATA_DIR  # noqa: E402
from match_skills import DEPRECATED_SKILLS, SELF_NAME  # noqa: E402
# 注意：DEPRECATED_SKILLS 必须在模块级可用——suggest_stage_skills() 也用它排除弃用技能。
# v4.0 只在 match_skills() 函数内 import，导致有阶段缺口时 NameError（真 bug，本轮修复）。

SKILL_INDEX = DATA_DIR / "skill_index.json"

# 交付形态词 → 说明任务本质是出件（内部参考：形态已由第1步判定，这里只做输出标注）
DELIVERABLE_SIGNALS = ["文档", "报告", "PPT", "ppt", "word", "excel", "表格", "视频",
                       "海报", "封面", "网页", "代码", "小程序", "图", "manifest", "清单"]


def load_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def match_skills(card: dict, top: int, relevant_out: dict = None) -> list:
    """复用 match_skills.py 的打分引擎，但要绕过它的 argparse。

    relevant_out（可选）：回填对口诊断——领域任务若"打分主力不对口"，必须显式暴露，
    不能静默让不对口技能当主力（领域闸门候选才是主力，见 SKILL.md 第 2.0 步）。
    """
    try:
        from match_skills import (  # noqa: E402
            load_index, build_df, load_usage, build_signature,
            score_skill, STOPWORDS, tier_of, sort_by_history, sort_by_popularity_safe,
            relevant_names_for_card,
        )
        # DEPRECATED_SKILLS / SELF_NAME 已在模块级 import（suggest_stage_skills 也要用）
        from scan_skills import tokenize  # noqa: E402
    except Exception as exc:
        return [{"error": f"技能引擎加载失败: {exc}"}]

    # 形态归一必须在打分前完成：dispatch 绕过 CLI，不归一会把 csv/docx 等别名
    # 直接喂给 FORM_SIGNALS[form] 导致 KeyError 崩溃（审核 T2 实测踩到）。
    if not isinstance(card, dict):
        return [{"error": f"任务卡必须是对象，实际为 {type(card).__name__}"}]
    card = dict(card)
    card["deliverable_forms"] = _norm_forms(card.get("deliverable_forms"))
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
    # 修复 v2.x 真 bug：原 dispatch 未设置 _type_tokens，导致类型分（10分）永远为 0。
    # match_skills.py 的 main 会设置它，但 dispatch 绕过 main 直接调 score_skill，漏了。
    card["_type_tokens"] = sorted(set(tokenize(card.get("task_type", ""))) - STOPWORDS)
    pool = [s for s in index["skills"]
            if s["name"] != "skill-auto-router" and s["name"] not in DEPRECATED_SKILLS]
    results = [score_skill(s, card, tokens, usage, df, max(1, index["count"]), signature, anchor)
               for s in pool]
    results = [r for r in results if r["score"] >= 15]
    results.sort(key=lambda r: (-r["score"], r["name"]))
    # 同档内按历史效能微调（已验证好用的优先），主分数/档位不变
    sort_by_history(results, usage)
    # v5.0 热度信号同档微调（真实使用量/stars/本机层级），不改主分数与档位
    # 必须传对口名单：弱相关高星技能绝不压过对口技能
    relevant = relevant_names_for_card(card, pool)
    sort_by_popularity_safe(results, usage, relevant)
    top_results = results[:top]
    for r in top_results:
        r.setdefault("tier", tier_of(r["score"]))
    # v6.0 随包可用性标注：给每个候选打 _bundled（装专家即拥有 vs 需用户另装）。
    # 只作可用性提示，不参与排序（排序仍走 v5 校准的 tier→对口→热度→历史→score）。
    try:
        from bundled_skills import mark_bundled  # noqa: E402
        mark_bundled(top_results)
    except Exception:  # noqa: BLE001
        for r in top_results:
            if isinstance(r, dict):
                r.setdefault("_bundled", -1)  # -1=名单不可用，显式可见，不静默当0

    # 领域任务主力不对口 → 显式暴露（有消费方：JSON 输出的 main_skill_relevance）。
    # 不改已校准打分，只把"打分主力 vs 对口名单"的不一致摆在明面，
    # 让调用方按 SKILL.md 第 2.0 步用 domain_skill_discovery 的候选当主力。
    if relevant_out is not None:
        main = top_results[0]["name"] if top_results else ""
        relevant_out.update({
            "has_domain_signal": relevant is not None,
            "relevant_count": len(relevant) if relevant else 0,
            "main_skill": main,
            "main_is_relevant": (relevant is not None and main in relevant),
            "relevant_skills": sorted(relevant)[:20] if relevant else [],
            "warning": (f"打分主力 `{main}` 不在领域对口名单中：领域任务应以 "
                        "domain_skill_discovery.py 的对口候选为主力，本表仅作排序参考"
                        if relevant is not None and main and main not in relevant else ""),
        })
    return top_results


def _norm_forms(forms) -> list:
    """形态归一（与 match_skills.norm_forms 同源，避免循环导入）。"""
    try:
        from match_skills import norm_forms  # noqa: E402
        return norm_forms(forms)
    except Exception:
        alias = {"doc": "word", "docx": "word", "文档": "word", "word": "word",
                 "pptx": "ppt", "演示": "ppt", "幻灯片": "ppt", "slide": "ppt",
                 "xls": "excel", "xlsx": "excel", "表格": "excel", "csv": "excel",
                 "网页": "html", "网站": "html", "web": "html", "html": "html",
                 "调研": "research", "研究报告": "research"}
        out = []
        for x in (forms or []):
            key = str(x).strip().lower()
            out.append(alias.get(key, key))
        return list(dict.fromkeys(out))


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
    available -= DEPRECATED_SKILLS  # 弃用技能不得作为补位建议
    found = [n for n in STAGE_PREFERRED.get(stage, []) if n in available][:limit]
    if len(found) >= limit:
        return found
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


def render(card: dict, skills: list, relevance_diag: dict = None) -> str:
    lines = [
        "# 大掌柜派工单（内部调度参考 · 默认不交付给用户）",
        "",
        f"- 任务：{card.get('task', '')}",
        f"- 交付形态：{', '.join(card.get('deliverable_forms') or []) or '未指定'}",
        "",
        "> 本派工单只含技能，不含专家（agent 型专家无法调用其他专家）。"
        "分值/统计/零命中只用于内部排序，**不得写进给用户的交付物**；"
        "用户要材料/表格/成品时必须真正执行第 3 步产出，不能停在派工单。",
        "",
        "## 一、建议调用的技能链",
        "",
    ]
    # 过滤引擎错误对象：不能让 {"error": ...} 流到 stage_coverage 造成 KeyError
    skills = [s for s in skills if isinstance(s, dict) and "name" in s and "error" not in s]
    if not skills:
        lines.append("_本机技能索引未命中，需走推荐市场/开放生态检索。_")
    for i, s in enumerate(skills, 1):
        tag = "【主力】" if i == 1 else ""
        b = s.get("_bundled", -1)
        btag = "【随包自带】" if b == 1 else ("【需另装】" if b == 0 else "【可用性未知】")
        lines.append(f"{i}. {tag} `{s['name']}` — {s.get('tier', '')} {btag}")
    if relevance_diag and relevance_diag.get("warning"):
        lines += ["", f"> ⚠️ {relevance_diag['warning']}"]
    cov = stage_coverage(skills)
    lines += ["", "## 二、四阶段覆盖自检（内部）", ""]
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
        "## 三、执行顺序",
        "",
        "1. 按技能链顺序执行，第 1 位是主力；四阶段逐环推进，缺的阶段补最接近技能。",
        "2. 交付前必须过质检环节（若技能链末尾无质检技能，手动补 `verify-before-claim` 或 `webapp-testing`）。",
        "3. **真正产出用户要的材料/表格/文件**——派工单不是交付物。",
        "4. 交付后真实调用 `record_usage.py` 记账；没调用就不许声称已记录。",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="大掌柜纯技能调度：技能链 + 四阶段自检")
    ap.add_argument("--card", help="任务解析卡 JSON 路径")
    ap.add_argument("--task", help="任务原话")
    ap.add_argument("--task-type", dest="task_type", default="", help="任务类型")
    ap.add_argument("--forms", default="", help="交付形态，逗号分隔")
    ap.add_argument("--domain", default="", help="领域")
    ap.add_argument("--keywords", default="", help="关键词，逗号分隔")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.card:
        p = Path(args.card)
        if not p.is_file():
            print(f"❌ 任务解析卡文件不存在：{p}", file=sys.stderr)
            return 2
        try:
            card = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"❌ 任务解析卡不是合法 JSON：{p} — {exc}", file=sys.stderr)
            return 2
        if not isinstance(card, dict):
            print(f"❌ 任务解析卡必须是 JSON 对象：{p}", file=sys.stderr)
            return 2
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
    # 归一形态写回主卡：让派工单/JSON 显示实际参与打分的形态，而非 csv/docx 等别名
    card["deliverable_forms"] = _norm_forms(card.get("deliverable_forms"))

    relevance_diag = {}
    skills = match_skills(card, args.top, relevant_out=relevance_diag)

    if args.json:
        skills = [s for s in skills if isinstance(s, dict) and "name" in s and "error" not in s]
        cov = stage_coverage(skills)
        gaps = [s for s in STAGES if not cov[s]]
        print(json.dumps({
            "_internal_use_only": "派工单与分值仅供内部调度，不得写进给用户的交付物；本调度只含技能，不含专家",
            "card": card, "skills": skills,
            "stage_coverage": cov,
            "stage_gaps": gaps,
            "stage_suggestions": {s: suggest_stage_skills(s) for s in gaps},
            "main_skill_relevance": relevance_diag,  # v5.0：主力不对口时显式警示
        }, ensure_ascii=False, indent=2))
        return 0
    print(render(card, skills, relevance_diag))
    return 0


if __name__ == "__main__":
    sys.exit(main())
