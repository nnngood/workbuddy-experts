#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨行业/领域「最优技能」发现器（零第三方依赖）。

解决的问题：原调度只在「用户说得出任务」时打分，缺少主动按领域挑选最优技能的通道。
本脚本给定领域/任务，做两件事：
  1) 本机层：复用 match_skills 的已校准打分引擎，从全量技能索引里挑该领域最优候选；
     —— 不重写打分公式，避免破坏 v3.0 已标定的阈值。
  2) 外部层：从 references/github-skill-landscape.md 的「薄弱方向」表按领域标签匹配，
     生成定向外检查询词；本机已有同能力技能时不建议外检。

准入提示（写进输出，供 agent 遵守，不替用户做付费决定）：
  - 只推免费、已验证；付费/需 API Key 的一律不推荐；
  - 外部技能必须逐字读 SKILL.md + 真实任务实测进主选档后才正式采用；
  - 用户已弃用的技能不得因分高重新推荐。

输出为【内部调度参考】，默认不写进给用户的交付物。

用法：
  python domain_skill_discovery.py --domain 电动车零售 --task "做一份进销存经营报表"
  python domain_skill_discovery.py --domain SEO --forms word,ppt --json
  python domain_skill_discovery.py --domain 二手车估值 --profile user_profile.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from match_skills import (  # noqa: E402
    load_index, build_df, load_usage, build_signature, score_skill,
    STOPWORDS, tier_of, norm_forms, FORM_SIGNALS, DEPRECATED_SKILLS,
)
from scan_skills import tokenize  # noqa: E402

LANDSCAPE_FILE = SKILL_DIR / "references" / "github-skill-landscape.md"
SELF_NAME = "skill-auto-router"

# 领域/任务 → 能力标签 + 外检方向词。
# 这是发现器的「能力闸门」：只用通用打分会靠"站点/图表"这类泛词把无关技能打成主选
# （实测 SEO 任务把"扒用友数据字典"打成主选），必须先钉死"这件事到底要什么能力"。
# 不重写打分公式（用户已明确批评盲调权重），这里只做准入过滤与定向外检。
CAPABILITY_MAP = [
    # (触发词, 身份标签[高区分度,只看技能名/展示名/分类], 外检方向词)
    (["进销存", "经营报表", "台账", "对账", "统计", "表格", "excel", "csv", "数据汇总"],
     ["sheet", "sheetagent", "xlsx", "csv", "spreadsheet", "data-query", "table"],
     "spreadsheet inventory reporting"),
    (["建议书", "方案书", "白皮书", "标书", "word", "文档", "写作"],
     ["docx", "word", "writer", "docx", "document", "doc-coauthoring"],
     "professional document writing"),
    (["ppt", "汇报", "演示", "路演", "幻灯片", "课件"],
     ["pptx", "ppt", "slides", "presentation", "slide"], "presentation slides"),
    (["seo", "geo", "搜索优化", "排名优化", "搜索引擎"],
     ["seo", "geo-opt", "seo-skills", "search-optimizer"], "seo geo optimization"),
    (["短视频", "口播", "抖音", "视频号", "分镜"],
     ["video", "videogen", "口播", "短视频", "remotion"], "short video copywriting"),
    (["估值", "投资", "融资", "bp", "商业计划", "尽调"],
     ["valuation", "invest", "valuation", "startup-idea", "bp-review"], "startup investment evaluation"),
    (["网站", "网页", "原型", "看板", "dashboard"],
     ["html", "frontend", "prototype", "dashboard", "web-development"], "frontend prototype dashboard"),
    (["调研", "行业研究", "竞品", "检索", "情报"],
     ["research", "tavily", "search", "arxiv", "multi-search"], "deep research investigation"),
    (["设计", "ui", "界面", "海报", "封面", "视觉"],
     ["design", "designer", "cover", "poster", "ui-ux"], "design system ui"),
    (["代码", "开发", "调试", "重构", "部署", "接口"],
     ["code", "surgeon", "debug", "developer", "cloudbase"], "production engineering code"),
]

# 领域别名 → 生态基线里的薄弱方向关键词（仅用于生成定向外检词，不用于全量兜底）
DOMAIN_ALIASES = {
    "电商": ["电商", "短视频", "运营", "visual-copywriting", "ecommerce"],
    "短视频": ["短视频", "口播", "video", "ecommerce"],
    "seo": ["seo", "geo"],
    "geo": ["geo", "seo"],
    "设计": ["设计系统", "design", "ui"],
    "ui": ["ui", "设计系统", "design", "unslop"],
    "ux": ["ux", "产品工程", "product-engineer"],
    "产品": ["产品工程", "product-engineer", "ux"],
    "研究": ["研究工作流", "research", "ai-research"],
    "学术": ["研究工作流", "research", "papercraft"],
    "代码": ["100x-engineer", "bug", "product-engineer"],
    "调试": ["bug", "hunter", "100x-engineer"],
    "前端": ["design", "unslop", "impeccable", "ui"],
    "3d": ["3d", "纸艺", "papercraft"],
    "动画": ["papercraft", "动画", "video"],
    "技能": ["skill", "技能生态", "agnix", "skillhone"],
    "估值": ["金融", "research", "analysis"],
    "金融": ["金融", "research", "analysis"],
    "文档": ["文档", "word", "docx"],
    "ppt": ["ppt", "演示", "presentation"],
}


def capability_of(domain: str, task: str, forms: list) -> tuple:
    """返回 (身份标签列表, 外检方向词)。匹配领域+任务原话，不靠模糊语义猜。
    修掉原缺陷：泛词（报表/文档/统计）在技能描述里到处都是，用它做闸门等于没闸门
    （实测把前端代码生成技能判成"经营报表对口"）。改用高区分度身份标签，只看技能身份。"""
    hay = f"{domain or ''} {task or ''} {' '.join(forms or [])}".lower()
    tags, directions = [], []
    for triggers, caps, direction in CAPABILITY_MAP:
        if any(t.lower() in hay for t in triggers):
            tags.extend(caps)
            directions.append(direction)
    return list(dict.fromkeys(tags)), directions


def is_relevant(candidate: dict, tags: list) -> bool:
    """能力闸门：只看技能【身份】(name/display_name/category)，不看描述里的泛词提及。
    技能描述提到"报表"不代表它就是做报表的（cangjie 前端代码生成就是反例）。"""
    if not tags:
        # 无标签时不能把全部技能标"对口"（审查发现：104 个全标对口=无闸门）。
        # 也不能静默放行——显式返回 False，让 local_best 走"无法判定→外检"路径。
        return False
    hay = " ".join([
        candidate.get("name", ""),
        candidate.get("display_name", "") or "",
        candidate.get("category", "") or "",
    ]).lower()
    return any(t.lower() in hay for t in tags)

# 已弃用技能统一从 match_skills 导入（DEPRECATED_SKILLS），避免双份定义漂移。


def load_landscape_sections() -> list:
    """解析生态基线的「薄弱方向」表行，返回 [(方向名, 代表仓库, 补什么)]。"""
    if not LANDSCAPE_FILE.is_file():
        return []
    rows = []
    for line in LANDSCAPE_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 3:
            continue
        if cells[0].startswith("---") or cells[0] in ("优先级", "当期新星"):
            continue
        if not re.match(r"^(P[0-3]|[A-Za-z0-9_\-]+\/)", cells[0]):
            continue
        rows.append(cells)
    return rows


def external_queries(domain: str, task: str, forms: list, directions: list = None) -> list:
    """生成【定向】外检查询词：优先用能力方向 + 生态基线命中行；绝不列全量方向。
    修掉原兜底：领域无标签时 `if not tags` 会把基线所有方向倒出来，违背"只挑最优"。"""
    d = (domain or "").lower()
    # 词边界匹配：纯子串会让 "building" 命中 "ui"、"seoul" 命中 "seo"（审查发现）
    words = set(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", d))
    tags = set()
    for key, aliases in DOMAIN_ALIASES.items():
        if key in words or any((a in words) if a.isascii() else (a in d) for a in aliases):
            tags.update(aliases)
    rows = load_landscape_sections()
    queries = []

    # ① 能力方向词是第一优先（如 "spreadsheet inventory reporting SKILL.md"）
    for direction in (directions or []):
        q = f"{direction} SKILL.md agent skills".strip()
        if q not in queries:
            queries.append(q)

    # ② 生态基线里与领域标签命中的方向（最多补 2 条，不倒全量）
    for cells in rows:
        direction, repo, note = cells[0], cells[1], cells[2]
        hay = (direction + " " + repo + " " + note).lower()
        if tags and any(t in hay for t in tags):
            q = f"{domain} {note} {repo}".strip()
            if q not in queries:
                queries.append(q)
        if len(queries) >= 4:
            break

    # ③ 什么都没命中：只给一条通用定向查询，不列全部方向
    if not queries and (domain or task):
        queries.append(f"{domain or task} SKILL.md agent skills")
    return queries[:4]


def local_best(domain: str, task: str, forms: list, task_type: str, profile: dict,
               top: int, tags: list) -> dict:
    """复用已校准打分引擎挑本机最优候选；不重写公式。
    能力闸门：先按能力标签筛出真正对口的候选，不足 top 再用高分补充（内部标注弱相关）。"""
    try:
        index = load_index(Path.cwd())
    except Exception as exc:  # noqa: BLE001
        return {"error": f"技能索引加载失败: {exc}", "candidates": []}
    forms = norm_forms(forms)
    card = {
        "task": task or domain,
        "task_type": task_type or "",
        "domain": domain,
        "deliverable_forms": forms,
        "keywords": [],
    }
    df = build_df(index)
    n_docs = max(1, index["count"])
    text = " ".join([card["task"], domain, task_type])
    tokens = set(tokenize(text)) - STOPWORDS
    sig, anchor = build_signature(tokens, df, n_docs)
    card["_type_tokens"] = sorted(set(tokenize(task_type)) - STOPWORDS)
    usage = load_usage()  # 单次加载：审查发现原实现在 355 个技能的列表推导里重复读盘 355 次
    pool = [s for s in index["skills"]
            if s["name"] != SELF_NAME and s["name"] not in DEPRECATED_SKILLS]
    results = [score_skill(s, card, tokens, usage, df, n_docs, sig, anchor) for s in pool]
    results = [r for r in results if r["score"] >= 15]
    results.sort(key=lambda r: (-r["score"], r["name"]))
    # 补技能身份字段供能力闸门判定（score_skill 默认不返回 display_name）
    by_name = {s["name"]: s for s in pool}
    for r in results:
        src = by_name.get(r["name"], {})
        r["display_name"] = src.get("display_name", "")
        r["dir"] = src.get("dir", "")
    relevant = [r for r in results if is_relevant(r, tags)]
    weak = [r for r in results if not is_relevant(r, tags)]
    for r in relevant:
        r["_relevance"] = "对口"
    for r in weak:
        r["_relevance"] = "弱相关"

    # 「绝不硬凑」铁律：对口候选最高分低于备选线(22)时，本机无可用对口技能，
    # 主力留空并明确建议外检——不能把低分对口硬推主力，更不能拿高分弱相关冒充主力。
    # 阈值特意低于主调度的主选线(55)：领域探索阶段任务描述往往很泛（"经营报表"），
    # 本机最强技能天然只有 24-30 分，用 38 会把大量真实对口能力误判成"无对口"。
    best_relevant = relevant[0]["score"] if relevant else 0
    no_fit = (not tags) or best_relevant < 22
    if no_fit:
        reason = ("领域未能映射到任何能力标签，无法判定本机对口技能，不硬凑——"
                  "请补充更具体的任务描述或用下方定向外检词"
                  if not tags else
                  f"本机对口能力最高仅 {best_relevant} 分（备选线 22），无可用对口技能——"
                  "不用弱相关技能硬凑主力，改用下方定向外检词")
        return {"index_size": index["count"], "candidates": [],
                "relevant_count": 0, "capability_tags": tags,
                "no_local_fit": True, "reason": reason}

    # 能力对口优先，弱相关只在不足 top 时补位（且标注，绝不冒充主力）
    ordered = relevant + weak[:max(0, top - len(relevant))]
    return {"index_size": index["count"], "candidates": ordered[:top],
            "relevant_count": len(relevant), "capability_tags": tags,
            "no_local_fit": False}


def apply_profile_tiebreak(candidates: list, signals: list) -> list:
    """画像习惯只在同档内微调排序：同名技能信号词命中 +0.5（不改变档位/分数）。
    —— 不改已校准主权重，避免 v3.0 标定阈值漂移（用户已明确批评盲调权重）。"""
    if not signals or not candidates:
        return candidates
    sigset = {s.lower() for s in signals}
    for r in candidates:
        hay = (r.get("name", "") + " " + r.get("description", "")).lower()
        r["_profile_fit"] = sum(1 for s in sigset if s in hay)
    # 稳定排序：档位内按画像契合度降序，主键仍是分数
    candidates.sort(key=lambda r: (-r["score"], -r.get("_profile_fit", 0), r["name"]))
    for r in candidates:
        r.pop("_profile_fit", None)
    return candidates


def main() -> int:
    ap = argparse.ArgumentParser(description="跨行业/领域最优技能发现（内部调度参考）")
    ap.add_argument("--domain", default="", help="领域/行业（如 电动车零售、SEO、二手车估值）")
    ap.add_argument("--task", default="", help="任务原话（可选，细化领域）")
    ap.add_argument("--forms", default="", help="交付形态，逗号分隔")
    ap.add_argument("--type", dest="task_type", default="", help="任务类型（组合库键）")
    ap.add_argument("--profile", help="用户画像卡 JSON 路径（profile_context.py 产出）")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    forms = [f for f in re.split(r"[,\s、]+", args.forms) if f]
    profile = {}
    if args.profile and Path(args.profile).is_file():
        try:
            profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            profile = {}

    tags, directions = capability_of(args.domain, args.task, forms)
    local = local_best(args.domain, args.task, forms, args.task_type, profile, args.top, tags)
    if "candidates" in local:
        local["candidates"] = apply_profile_tiebreak(local["candidates"], profile.get("signals", []))
        for r in local["candidates"]:
            r["tier"] = tier_of(r["score"])

    ext = external_queries(args.domain, args.task, forms, directions)
    payload = {
        "_internal_use_only": "跨领域择优属内部调度参考；付费/未验证技能一律不推荐，不写进给用户的交付物",
        "domain": args.domain,
        "task": args.task,
        "deliverable_forms": norm_forms(forms),
        "local": local,
        "external_queries": ext,
        "admission": [
            "只推免费、已验证技能；付费/需 API Key 的不推荐",
            "外部技能安装前逐字读 SKILL.md + 入口脚本，确认无隐藏下载/外传",
            "装完重跑 scan_skills.py 并用真实任务 dispatch.py 进主选档（≥55）才正式采用",
            "用户已弃用的技能（如 investment-value-assessment）不得因分高重新推荐",
        ],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"# 跨领域择优：{args.domain or args.task or '（未指定）'}（内部参考）\n")
    cands = local.get("candidates", [])
    if local.get("no_local_fit"):
        print(f"⚠️ {local.get('reason', '本机无可用对口技能')}——直接走下方定向外检，不硬凑。\n")
    elif not cands:
        print("本机索引无命中候选，走外检通道。\n")
    else:
        print("## 本机最优候选（能力对口优先，同档内按画像契合微调）\n")
        for i, r in enumerate(cands, 1):
            tag = "【主力】" if i == 1 else ""
            rel = f"[{r.get('_relevance', '')}]" if r.get("_relevance") == "弱相关" else ""
            print(f"{i}. {tag} `{r['name']}` — {r.get('tier', '')}（{r['layer']}）{rel}")
    print("\n## 定向外检查询词（本机覆盖不足时才走）\n")
    for q in ext:
        print(f"- {q}")
    print("\n## 准入提示\n")
    for a in payload["admission"]:
        print(f"- {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
