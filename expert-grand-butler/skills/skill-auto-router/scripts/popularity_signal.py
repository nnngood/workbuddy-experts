#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""热度信号引擎（v5.0）：把「真实使用量 / GitHub stars / 本机安装层级」变成可核实的排序信号。

数据源诚实分层（不伪造平台数据）：
  1) WorkBuddy 真实使用量 —— 来自 usage_stats.json 的 skill_counts（本机真实调用次数）。可读取。
  2) GitHub stars —— 来自 popularity_index.json 的 repos（由 agent 用 MCP 实时查得后 --map-repo 注入，
     记录 source/checked_at/method）。可读取，但必须显式映射；未映射就报"未映射"，绝不猜测。
  3) WorkBuddy 平台安装量 —— 平台工具（search_and_install_skills）只返回 name/display_name/description，
     无安装量字段；本地缓存也无此数据。**平台安装量不可用（unavailable）**，显式标注，
     只用「本机安装层级 layer」作弱代理，且 label 永远写"本机层级（非平台安装量）"。

铁律：
  - 热度只是**同档内 tie-break**，绝不改主分数、绝不改档位（55/38/22 不动）。
  - 弱相关技能绝不因高 stars 上位：给了 relevant_names 时，同档内对口技能永远排在弱相关之前。
  - 无静默截断：任何限幅都带显式标记；缺文件/坏 JSON 显式报错且可降级，不崩。

用法：
  python popularity_signal.py report                          # 数据源可用性报告（显式标 unavailable）
  python popularity_signal.py map --skill X --repo o/r --stars 2322
  python popularity_signal.py seed-from-landscape             # 从生态基线抽取方向级仓库（仅外检参考，不打分）
  python popularity_signal.py bonus --skills A,B --json       # 查看每个技能的热度加成与来源
  python popularity_signal.py sort --results results.json --relevant-names A,B --json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from match_skills import DATA_DIR, load_usage, tier_of  # noqa: E402

INDEX_FILE = DATA_DIR / "popularity_index.json"
# TIER_ORDER 与 match_skills 的档位同源，避免双份定义漂移（审查发现重复定义）
TIER_ORDER = {"主选": 0, "辅选": 1, "备选": 2, "参考": 3}

# 平台工具实测只返回 name/display_name/description —— 安装量不可得。这是事实，不是缺口掩盖。
AVAILABILITY = {
    "workbuddy_usage": {
        "available": True,
        "source": "usage_stats.json:skill_counts",
        "note": "本机真实调用次数（v4.0 记账脚本沉淀）",
    },
    "github_stars": {
        "available": True,
        "source": "mcp__github__search_repositories:stargazers_count",
        "note": "须由 agent 实时查询后经 map 子命令注入；未映射的技能不参与 stars 加成",
    },
    "workbuddy_install_count": {
        "available": False,
        "source": None,
        "note": "平台搜索工具仅返回 name/display_name/description，无安装量字段；"
                "本地缓存亦无此项。用本机安装层级作弱代理，明确标注非平台安装量。",
    },
}

def _load_index() -> dict:
    base = {"version": "1.0", "updated_at": None, "repos": {}, "direction_repos": [],
            "availability": AVAILABILITY}
    if not INDEX_FILE.is_file():
        return base
    try:
        data = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"[popularity] 索引损坏，回退空索引：{exc}", file=sys.stderr)
        return base
    if not isinstance(data, dict):
        return base
    for k, v in base.items():
        data.setdefault(k, v)
    if not isinstance(data.get("repos"), dict):
        data["repos"] = {}
    return data


def _save_index(data: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    data["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    data["availability"] = AVAILABILITY
    INDEX_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_stars_map() -> dict:
    """技能名 -> {repo, stars, source, checked_at, method}；只认显式映射，绝不猜。"""
    raw = _load_index().get("repos") or {}
    out = {}
    for name, rec in raw.items():
        if not isinstance(rec, dict):
            continue
        stars = rec.get("stars")
        if isinstance(stars, bool) or not isinstance(stars, (int, float)) or stars < 0:
            continue
        out[name] = {
            "repo": str(rec.get("repo") or ""),
            "stars": int(stars),
            "source": str(rec.get("source") or "unspecified"),
            "checked_at": str(rec.get("checked_at") or "unknown"),
            "method": str(rec.get("method") or "unspecified"),
        }
    return out


def install_layer_map() -> dict:
    """本机安装层级（弱代理，非平台安装量）。从技能索引读，缺文件返回空并显式标注。"""
    from match_skills import load_index  # noqa: E402
    try:
        idx = load_index(Path.cwd())
    except Exception as exc:  # noqa: BLE001
        print(f"[popularity] 技能索引读取失败，安装层级代理不可用：{exc}", file=sys.stderr)
        return {}
    out = {}
    for s in (idx.get("skills") or []):
        if isinstance(s, dict) and s.get("name"):
            out[s["name"]] = s.get("layer") or "unknown"
    return out


# 各信号的最大加成：stars 上限略低于"本机真实使用量"，体现"自己用过且成功 > 别人点赞"。
_USAGE_CAP = 1.5
_STARS_CAP = 1.2
_LAYER_CAP = 0.3
_TOTAL_CAP = 3.0
_LAYER_WEIGHT = {"project": 1.0, "user": 0.8, "connector": 0.6, "plugin": 0.5, "builtin": 0.3}


def popularity_bonus(name: str, usage: dict, stars_map: dict, layers: dict) -> dict:
    """返回单个技能的热度加成与来源明细。只做同档 tie-break，不进主分数。"""
    usage = usage if isinstance(usage, dict) else {}
    stars_map = stars_map if isinstance(stars_map, dict) else {}
    layers = layers if isinstance(layers, dict) else {}
    counts = usage.get("skill_counts")
    counts = counts if isinstance(counts, dict) else {}
    n = counts.get(name, 0)
    if isinstance(n, bool) or not isinstance(n, (int, float)) or n < 0:
        n = 0
    raw_usage_b = _USAGE_CAP * math.log1p(n) / math.log1p(50)
    usage_b = round(min(_USAGE_CAP, raw_usage_b), 3)

    star_rec = stars_map.get(name)
    stars_b = 0.0
    stars_val = None
    if star_rec:
        stars_val = star_rec["stars"]
        raw_stars_b = _STARS_CAP * math.log1p(stars_val) / math.log1p(50000)
        stars_b = round(min(_STARS_CAP, raw_stars_b), 3)

    layer = layers.get(name)
    layer_b = round(_LAYER_CAP * _LAYER_WEIGHT.get(layer, 0.0), 3) if layer else 0.0

    raw_total = usage_b + stars_b + layer_b
    total = round(min(_TOTAL_CAP, raw_total), 3)
    # 限幅显式可见：有消费方（报告/测试）能读到，不做静默截断
    capped = raw_usage_b > _USAGE_CAP or (star_rec and raw_stars_b > _STARS_CAP) \
        or raw_total > _TOTAL_CAP
    return {
        "name": name,
        "bonus": total,
        "capped": bool(capped),
        "capped_note": "热度加成已封顶（真实值更高，仅排序用封顶值）" if capped else "",
        "parts": {
            "workbuddy_usage": {"value": int(n), "bonus": usage_b,
                                "note": "本机真实调用次数（非平台安装量）"},
            "github_stars": {"value": stars_val, "bonus": stars_b,
                             "note": "未映射" if not star_rec else
                                     f"{star_rec['repo']} @ {star_rec['checked_at']}（{star_rec['method']}）"},
            "install_layer_proxy": {"value": layer, "bonus": layer_b,
                                    "note": "本机安装层级（非平台安装量；平台安装量 unavailable）"},
        },
    }


def sort_by_popularity(results: list, usage: dict, stars_map: dict, layers: dict,
                       relevant_names: set | None = None) -> list:
    """同档内按热度加成降序；保留历史效能为次级 tiebreak；跨档绝不重排。

    relevant_names 给出时，对口技能在同档内永远排在弱相关之前——
    高 stars 的弱相关技能不能靠热度挤成主力（investment-value-assessment 教训）。
    """
    # 注意：不能重建列表（调用方持有原列表引用，必须原地排序）。
    # 跳过非 dict 元素即可，不过滤重建。
    for r in results:
        if not isinstance(r, dict):
            continue
        nm = r.get("name", "")
        r["_pop_bonus"] = popularity_bonus(nm, usage, stars_map, layers)["bonus"]
        r["_relevant"] = 1 if (relevant_names is None or nm in relevant_names) else 0

    def key(r):
        if not isinstance(r, dict):
            return (99, 0, 0, 0, 0, "")
        return (
            TIER_ORDER.get(tier_of(float(r.get("score", 0) or 0)), 9),
            -r.get("_relevant", 0),                       # 对口优先，压过热度
            -float(r.get("_pop_bonus", 0) or 0),          # 热度：同档内主 tiebreak
            -float(r.get("_history_eff", 0) or 0),        # 历史效能：次级 tiebreak
            -float(r.get("score", 0) or 0),
            str(r.get("name", "")),
        )

    results.sort(key=key)
    return results


def seed_from_landscape() -> dict:
    """从生态基线抽取「方向级仓库」供外检参考。不写入 repos（不把方向 stars 安到某技能头上）。"""
    p = Path(__file__).resolve().parent.parent / "references" / "github-skill-landscape.md"
    if not p.is_file():
        return {"error": f"生态基线不存在：{p}", "repos": []}
    text = p.read_text(encoding="utf-8")
    # 只认表格行里的 `owner/repo` + 同一行的 stars 数字；排除本地文件路径
    # （上一版正则把 data/skill_index.json 当仓库，是真 bug）。
    row_pat = re.compile(r"^\|(.+)\|$", re.M)
    repo_pat = re.compile(r"`([A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*)`")
    stars_pat = re.compile(r"([\d.]+)\s*([kK])?")
    bad_segments = {"data", "scripts", "references", "skills", "src", "docs", "versions"}
    found, seen = [], set()
    for row in row_pat.finditer(text):
        line = row.group(1)
        rm = repo_pat.search(line)
        if not rm:
            continue
        repo = rm.group(1)
        owner, name = repo.split("/", 1)
        if owner.lower() in bad_segments or name.lower().endswith((".json", ".md", ".py", ".zip")):
            continue
        # stars 必须在仓库之后的同一行出现
        tail = line[rm.end():]
        sm = stars_pat.search(tail)
        if not sm:
            continue
        stars = int(float(sm.group(1)) * (1000 if sm.group(2) else 1))
        if repo in seen:
            continue
        seen.add(repo)
        found.append({"repo": repo, "stars_hint": stars, "scope": "direction",
                      "note": "方向级参考，仅用于外检；不代表某已安装技能的 stars"})
    return {"count": len(found), "repos": found}


def cmd_report(args) -> int:
    idx = _load_index()
    stars = load_stars_map()
    usage = load_usage()
    usage = usage if isinstance(usage, dict) else {}
    counts = usage.get("skill_counts") if isinstance(usage.get("skill_counts"), dict) else {}
    payload = {
        "availability": AVAILABILITY,
        "mapped_skills": len(stars),
        "usage_skills": len(counts),
        "platform_install_count": "unavailable（显式标注，未伪造）",
        "checked_at": idx.get("updated_at"),
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("热度信号数据源可用性（v5.0）")
        for k, v in AVAILABILITY.items():
            flag = "可用" if v["available"] else "不可用"
            print(f"- {k}: {flag} | {v['note']}")
        print(f"- 已映射 stars 技能：{len(stars)}；有用量记录技能：{len(counts)}")
        print("- 平台安装量：unavailable（未伪造，使用本机层级弱代理并显式标注）")
    return 0


def cmd_map(args) -> int:
    idx = _load_index()
    rec = idx["repos"].get(args.skill) if isinstance(idx["repos"], dict) else None
    idx.setdefault("repos", {})[args.skill] = {
        "repo": args.repo,
        "stars": int(args.stars),
        "source": args.source or "mcp__github__search_repositories",
        "method": args.method or "agent live query",
        "checked_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "previous_stars": (rec or {}).get("stars"),
    }
    _save_index(idx)
    print(f"已映射 {args.skill} → {args.repo} ({args.stars} stars, "
          f"source={idx['repos'][args.skill]['source']})")
    return 0


def cmd_seed(args) -> int:
    data = seed_from_landscape()
    idx = _load_index()
    idx["direction_repos"] = data.get("repos", [])
    _save_index(idx)
    print(json.dumps(data, ensure_ascii=False, indent=2))
    print("\n说明：这些是方向级仓库，仅用于外检参考，未写入 repos、不参与打分。")
    return 0


def cmd_bonus(args) -> int:
    names = [x.strip() for x in re.split(r"[,\s、]+", args.skills or "") if x.strip()]
    usage = load_usage()
    stars = load_stars_map()
    layers = install_layer_map()
    out = [popularity_bonus(n, usage, stars, layers) for n in names]
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        for r in out:
            print(f"- {r['name']}: bonus={r['bonus']} | "
                  f"usage={r['parts']['workbuddy_usage']['value']} "
                  f"stars={r['parts']['github_stars']['value']} "
                  f"layer={r['parts']['install_layer_proxy']['value']}")
    return 0


def cmd_sort(args) -> int:
    p = Path(args.results)
    if not p.is_file():
        print(f"❌ 结果文件不存在：{p}", file=sys.stderr)
        return 2
    try:
        results = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"❌ 结果文件非法：{exc}", file=sys.stderr)
        return 2
    if isinstance(results, dict):
        results = results.get("results", [])
    if not isinstance(results, list):
        print("❌ 结果必须是数组或含 results 数组的对象", file=sys.stderr)
        return 2
    # 类型防御：结果元素必须是 dict，否则 sort_by_popularity 的 key() 会 AttributeError
    results = [r for r in results if isinstance(r, dict)]
    rel = set(x.strip() for x in re.split(r"[,\s、]+", args.relevant_names or "") if x.strip()) \
        if args.relevant_names else None
    sort_by_popularity(results, load_usage(), load_stars_map(), install_layer_map(), rel)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for i, r in enumerate(results, 1):
            print(f"{i}. {r.get('name')} | tier={tier_of(float(r.get('score', 0)))} "
                  f"| pop={r.get('_pop_bonus')} | relevant={r.get('_relevant')}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="热度信号引擎（使用量/stars/安装层级，同档 tie-break）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("report", help="数据源可用性报告")
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_report)

    m = sub.add_parser("map", help="注入某技能的 GitHub stars（agent 实时查询后调用）")
    m.add_argument("--skill", required=True)
    m.add_argument("--repo", required=True)
    m.add_argument("--stars", type=int, required=True)
    m.add_argument("--source", default="")
    m.add_argument("--method", default="")
    m.set_defaults(func=cmd_map)

    s = sub.add_parser("seed-from-landscape", help="抽取方向级仓库（仅外检参考）")
    s.set_defaults(func=cmd_seed)

    b = sub.add_parser("bonus", help="查看技能热度加成明细")
    b.add_argument("--skills", required=True)
    b.add_argument("--json", action="store_true")
    b.set_defaults(func=cmd_bonus)

    st = sub.add_parser("sort", help="对匹配结果做同档热度排序")
    st.add_argument("--results", required=True)
    st.add_argument("--relevant-names", default="", help="对口技能名，逗号分隔；对口永远压过热度")
    st.add_argument("--json", action="store_true")
    st.set_defaults(func=cmd_sort)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
