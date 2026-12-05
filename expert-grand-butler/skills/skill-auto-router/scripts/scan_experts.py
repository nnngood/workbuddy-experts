#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描本机全部专家市场，建立专家索引（零第三方依赖）。

与 scan_skills.py 互补：scan_skills 索引「技能能力」，本脚本索引「专家/专家团角色」。
技能是能力，专家是人设+方法论+工具链，调用链里二者可组合：
  专家负责视角与决策，技能负责落地执行。

覆盖范围：
  ~/.workbuddy/plugins/marketplaces/*/.codebuddy-plugin/marketplace.json
  每个插件再读其 .codebuddy-plugin/plugin.json 补全 expertType / 展示名 / 分类 / 能力描述。

用法：
  python scan_experts.py                       # 刷新索引并打印统计
  python scan_experts.py --query "微信小程序"  # 关键字检索专家
  python scan_experts.py --query "投资" --type team --top 10
  python scan_experts.py --json                # 输出完整 JSON
  python scan_experts.py --no-write            # 不落盘
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

HOME = Path.home()
SKILL_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = SKILL_DIR / "data"
INDEX_FILE = DATA_DIR / "expert_index.json"

CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9\-_.]{1,}")

# 专家市场优先级：我的专家 > 官方专家市场 > 团队市场 > 连接器市场 > 企业微信市场
MARKET_PRIORITY = {
    "my-experts": 6,
    "experts": 5,
    "cb_teams_marketplace": 4,
    "codebuddy-plugins-official": 3,
    "workbuddy-connector-plugins-official": 2,
    "workbuddy-wecom-unified": 1,
}


def tokenize(text: str) -> list:
    text = (text or "").lower()
    toks = set(WORD.findall(text))
    for run in CJK_RUN.findall(text):
        for n in (2, 3):
            if len(run) >= n:
                for i in range(len(run) - n + 1):
                    toks.add(run[i:i + n])
        if len(run) <= 4:
            toks.add(run)
    return sorted(toks)[:400]


def read_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def collect() -> dict:
    market_root = HOME / ".workbuddy" / "plugins" / "marketplaces"
    merged: dict = {}
    errors = []

    for mp in sorted(market_root.glob("*/.codebuddy-plugin/marketplace.json")):
        market = mp.parent.parent.name
        manifest = read_json(mp)
        if not manifest:
            errors.append(f"无法解析: {mp}")
            continue
        for entry in manifest.get("plugins", []):
            name = entry.get("name", "")
            if not name:
                continue
            source = entry.get("source", "")
            # source 可能是字符串（本地相对路径）或 dict（远程 git/url 源）
            if not isinstance(source, str):
                source = str(source.get("url") or source.get("source") or "") if isinstance(source, dict) else ""
            plugin_dir = (mp.parent.parent / source).resolve() if source and not source.startswith(("http", "git")) else None
            pj = read_json(plugin_dir / ".codebuddy-plugin" / "plugin.json") if plugin_dir else None
            pj = pj or read_json(plugin_dir / ".workbuddy-plugin" / "plugin.json") if plugin_dir else None
            pj = pj or {}

            display = pj.get("displayName") or {}
            desc_obj = pj.get("displayDescription") or {}
            desc = (desc_obj.get("zh") or desc_obj.get("en")
                    or entry.get("description") or pj.get("description") or "")
            search_text = " ".join(filter(None, [
                name,
                str(display.get("zh", "")),
                str(display.get("en", "")),
                str(pj.get("profession", {}).get("zh", "") if isinstance(pj.get("profession"), dict) else pj.get("profession", "")),
                str(desc),
                str(entry.get("description", "")),
                pj.get("categoryId", ""),
            ]))

            rec = {
                "name": name,
                "displayName": display.get("zh") or display.get("en") or name,
                "expertType": pj.get("expertType", "agent"),
                "categoryId": pj.get("categoryId", ""),
                "description": re.sub(r"\s+", " ", str(desc))[:700],
                "market": market,
                "source": source,
                "path": str(plugin_dir) if plugin_dir else "",
                "markets": [market],
                "priority": MARKET_PRIORITY.get(market, 0),
                "tokens": tokenize(search_text),
            }
            key = name.lower()
            if key not in merged:
                merged[key] = rec
            else:
                cur = merged[key]
                cur["markets"].append(market)
                if rec["priority"] > cur["priority"]:
                    # 高优先级市场覆盖展示信息，但保留所有市场来源
                    rec["markets"] = cur["markets"]
                    merged[key] = rec

    experts = sorted(merged.values(), key=lambda x: (-x["priority"], x["name"].lower()))
    by_type = {}
    by_market = {}
    for e in experts:
        by_type[e["expertType"]] = by_type.get(e["expertType"], 0) + 1
        by_market[e["market"]] = by_market.get(e["market"], 0) + 1

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "count": len(experts),
        "by_type": by_type,
        "by_market": by_market,
        "errors": errors,
        "experts": experts,
    }


def search(index: dict, query: str, top: int = 10, expert_type: str = "") -> list:
    q = set(tokenize(query))
    if not q:
        return []
    scored = []
    for e in index["experts"]:
        if expert_type and e["expertType"] != expert_type:
            continue
        st = set(e.get("tokens") or [])
        overlap = q & st
        if not overlap:
            continue
        # 命中率为主，市场优先级做小幅加权
        score = len(overlap) / max(1, len(q)) * 100 + e["priority"] * 2
        name_l = e["name"].lower()
        display_l = str(e["displayName"]).lower()
        if name_l in query.lower() or display_l in query.lower():
            score += 40
        scored.append((round(score, 1), len(overlap), e))
    scored.sort(key=lambda x: (-x[0], -x[1], x[2]["name"]))
    return scored[:top]


def main() -> int:
    ap = argparse.ArgumentParser(description="扫描本机专家市场并建立专家索引")
    ap.add_argument("--query", "-q", help="关键字检索专家")
    ap.add_argument("--type", dest="expert_type", choices=["agent", "team"], help="只检索某类型")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args()

    index = collect()
    if not args.no_write and not args.query:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        INDEX_FILE.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.query:
        hits = search(index, args.query, args.top, args.expert_type)
        if args.json:
            print(json.dumps([
                {"score": h[0], "name": h[2]["name"], "displayName": h[2]["displayName"],
                 "type": h[2]["expertType"], "market": h[2]["market"],
                 "desc": h[2]["description"][:200]}
                for h in hits], ensure_ascii=False, indent=2))
            return 0
        print(f"检索「{args.query}」命中 {len(hits)} 位专家（共索引 {index['count']} 个）\n")
        for sc, ov, e in hits:
            print(f"[{sc:>5.1f}] {e['displayName']} ({e['name']}, {e['expertType']}, {e['market']})")
            print(f"        {e['description'][:160]}")
        return 0

    if args.json:
        print(json.dumps(index, ensure_ascii=False, indent=2))
        return 0

    print(f"专家索引已刷新：{index['count']} 个（去重后）")
    print("  按类型:", index["by_type"])
    print("  按市场:", index["by_market"])
    print(f"索引文件：{INDEX_FILE}")
    if index["errors"]:
        print(f"  ! 解析异常 {len(index['errors'])} 个")
    return 0


if __name__ == "__main__":
    sys.exit(main())
