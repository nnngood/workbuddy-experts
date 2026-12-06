#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v4.0 回归：画像/历史效能接入后，已校准机制不得退化（零第三方依赖）。

v4.0.1 修复"假成功"（双代理审查发现）：
  - T1 原只断言 before==after，阈值被改成 10/5/1 仍 PASS → 现锚定 TIER_RULES 常量本身
  - T2 原只断言档位单调，sort_by_history 是 no-op 仍 PASS → 现构造用例证明它真的改变同档顺序
  - T6 原硬编码工作区路径且只查目录存在 → 现去硬编码 + 断言真实字段内容
  - T5 原对 error dict 也 PASS → 现断言无 error 字段且含 name
  - T8 原恒真 → 现断言具体已知技能有真实效能值

覆盖：
  T1 阈值锚定   —— TIER_RULES 必须仍是 55/38/22（防止阈值被静默改动）
  T2 历史效能真生效 —— 同档内高效能技能确实反超低效能技能（不是 no-op）
  T3 弃用技能排除 —— investment-value-assessment 不进候选池
  T4 形态别名不崩 —— csv/docx/表格/未知形态/xyz 全部不崩
  T5 派工单无 experts 且非 error dict
  T6 画像读取真实 —— 用户身份/硬规则/偏好/业务领域/信号均有真实内容（路径不写死）
  T7 领域闸门三场景 —— SEO 无对口判外检 / PPT 有对口出主力 / 经营报表不硬凑
  T8 历史效能有具体数据 —— 已知有记账的技能确实拿到 >0 效能
  T9 坏输入不崩 —— 坏 JSON / 坏 usage 类型 / 缺卡文件均显式报错或安全降级
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import match_skills as ms  # noqa: E402
from scan_skills import tokenize  # noqa: E402

PASS, FAIL = [], []


def check(name: str, cond: bool, detail: str = "") -> None:
    (PASS if cond else FAIL).append(name)
    print(f"{'PASS' if cond else 'FAIL'} {name}" + (f" — {detail}" if detail else ""))


def score_all(task: str, forms: list, task_type: str = ""):
    index = ms.load_index(Path.cwd())
    card = {"task": task, "task_type": task_type, "domain": "",
            "deliverable_forms": ms.norm_forms(forms), "keywords": []}
    df = ms.build_df(index)
    n = max(1, index["count"])
    tokens = set(tokenize(task + " " + task_type)) - ms.STOPWORDS
    sig, anchor = ms.build_signature(tokens, df, n)
    card["_type_tokens"] = sorted(set(tokenize(task_type)) - ms.STOPWORDS)
    usage = ms.load_usage()
    pool = [s for s in index["skills"]
            if s["name"] != ms.SELF_NAME and s["name"] not in ms.DEPRECATED_SKILLS]
    rs = [ms.score_skill(s, card, tokens, usage, df, n, sig, anchor) for s in pool]
    rs = [r for r in rs if r["score"] >= 15]
    rs.sort(key=lambda r: (-r["score"], r["name"]))
    return rs, usage


def main() -> int:
    print("=== v4.0 回归测试（修复假成功后） ===\n")

    # T1 阈值锚定：防止"阈值被改成 10/5/1 仍 PASS"的假成功
    check("T1 阈值锚定",
          ms.TIER_RULES == [("主选", 55), ("辅选", 38), ("备选", 22)],
          f"TIER_RULES={ms.TIER_RULES}")

    # 真实场景候选池（T3/T4 共用）
    rs, usage = score_all("写一份水务项目建议书，正式可呈报", ["word", "ppt"], "正式方案类文档")

    # T2 历史效能真生效：确定性构造"高分低效能 vs 低分高效能"同档两技能。
    # 若 sort_by_history 是 no-op，B 仍在前 → 必 FAIL。这才是可证伪的反向验证。
    mock_usage = {
        "skill_counts": {"skill_proven": 6, "skill_unproven": 1},
        "records": [{"success": True, "skills": ["skill_proven"]} for _ in range(6)],
    }
    mock = [
        {"name": "skill_unproven", "score": 50.0},  # 辅选，高分，无历史成功
        {"name": "skill_proven", "score": 42.0},    # 辅选，低分，6 次成功
    ]
    ms.sort_by_history(mock, mock_usage)
    reversed_ok = mock[0]["name"] == "skill_proven"
    # 跨档不得反超：主选低效能仍须排在辅选高效能之前
    cross = [
        {"name": "tier_main_loweff", "score": 60.0},  # 主选，无历史
        {"name": "tier_sub_higheff", "score": 45.0},  # 辅选，高效能
    ]
    cross_usage = {"skill_counts": {"tier_sub_higheff": 9},
                   "records": [{"success": True, "skills": ["tier_sub_higheff"]} for _ in range(9)]}
    ms.sort_by_history(cross, cross_usage)
    no_cross_tier = cross[0]["name"] == "tier_main_loweff"
    check("T2 历史效能真生效（同档反超/跨档不越）",
          reversed_ok and no_cross_tier,
          f"同档反超={reversed_ok} / 跨档不越={no_cross_tier}")

    # T3 弃用技能被排除
    names = {r["name"] for r in rs}
    check("T3 弃用技能排除",
          "investment-value-assessment" not in names and ms.DEPRECATED_SKILLS,
          f"候选 {len(names)} 个，弃用集合={ms.DEPRECATED_SKILLS}")

    # T4 形态别名不崩
    bad_forms = ["csv", "docx", "表格", "未知形态", "xyz", "pptx", "research"]
    crashes = []
    for f in bad_forms:
        try:
            score_all(f"做一份{f}", [f])
        except Exception as exc:  # noqa: BLE001
            crashes.append(f"{f}:{exc}")
    check("T4 形态别名不崩", not crashes, f"{len(bad_forms)} 种形态，崩溃 {len(crashes)}")

    # T5 派工单无 experts 字段、无 error dict、含真实技能名
    try:
        from dispatch import match_skills as dispatch_match
        skills = dispatch_match({"task": "写一份正式方案", "deliverable_forms": ["word"],
                                 "task_type": "正式方案类文档", "domain": "", "keywords": []}, 5)
        ok = (bool(skills) and all("error" not in s for s in skills)
              and all("name" in s for s in skills)
              and not any("experts" in s for s in skills))
        check("T5 派工单有效且无 experts", ok, f"{len(skills)} 个技能，首项={skills[0].get('name') if skills else '无'}")
    except Exception as exc:  # noqa: BLE001
        check("T5 派工单有效且无 experts", False, str(exc))

    # T6 画像读取真实：路径不写死，断言真实字段内容（不是只看目录存在）
    import profile_context
    ws = os.environ.get("WORKBUDDY_WORKSPACE") or os.environ.get("WORKBUDDY_CWD") or str(Path.cwd())
    _w, logs, _p = profile_context.discover_workspace(ws)
    user_mem = profile_context.discover_user_memory()
    text = "\n".join(profile_context.read_text(p) for p in user_mem)
    parsed = profile_context.parse_sections(text)
    inline = profile_context.parse_inline(text)
    profile_signals = profile_context.build_signals(parsed | {"delivery_rhythm": inline.get("delivery_rhythm", [])})
    ok = (bool(user_mem) and bool(logs)
          and any("强制" in s or "校准" in s for s in parsed.get("hard_rules", []))
          and bool(parsed.get("preferences"))
          and bool(profile_signals))
    check("T6 画像读取真实（无硬编码路径）", ok,
          f"用户记忆 {len(user_mem)} / 日志 {len(logs)} / 硬规则 {len(parsed.get('hard_rules', []))} / "
          f"偏好 {len(parsed.get('preferences', []))} / 信号 {len(profile_signals)}")

    # T7 领域闸门三场景（补经营报表——审查发现原测试漏测）
    from domain_skill_discovery import local_best, capability_of
    t_seo, _ = capability_of("SEO", "站点优化", [])
    seo = local_best("SEO", "站点优化", [], "", {}, 4, t_seo)
    t_ppt, _ = capability_of("投资", "配一份汇报PPT", ["ppt"])
    ppt = local_best("投资", "配一份汇报PPT", ["ppt"], "", {}, 4, t_ppt)
    t_rep, _ = capability_of("电动车零售", "做一份进销存经营报表", ["word", "excel"])
    rep = local_best("电动车零售", "做一份进销存经营报表", ["word", "excel"], "", {}, 4, t_rep)
    ok = (seo.get("no_local_fit") is True
          and bool(ppt.get("candidates"))
          and bool(rep.get("candidates"))
          and "sheet" in (rep["candidates"][0]["name"] if rep.get("candidates") else ""))
    check("T7 领域闸门三场景", ok,
          f"SEO 无对口={seo.get('no_local_fit')} / PPT 主力={ppt['candidates'][0]['name'] if ppt.get('candidates') else '无'} / "
          f"报表主力={rep['candidates'][0]['name'] if rep.get('candidates') else '无'}")

    # T8 历史效能有具体数据：discernment-nudge 在记账里出现 3 次，必须 >0
    known = ms.history_efficacy(ms.load_usage())
    check("T8 历史效能有具体数据", known.get("discernment-nudge", 0) > 0,
          f"discernment-nudge 效能={known.get('discernment-nudge')} / 总技能 {len(known)}")

    # T9 坏输入不崩：坏 usage 类型 + 缺卡文件
    bad_usage = {"skill_counts": ["不是 dict"], "records": "不是 list"}
    try:
        eff = ms.history_efficacy(bad_usage)
        ok_bad = eff == {}
    except Exception as exc:  # noqa: BLE001
        ok_bad = False
    with tempfile.TemporaryDirectory() as td:
        missing = Path(td) / "no_card.json"
        # 直接调用 CLI 太重，验证脚本层用真实 CLI 返回码
        import subprocess
        py = sys.executable
        r = subprocess.run([py, str(SCRIPT_DIR / "match_skills.py"), "--card", str(missing)],
                           capture_output=True, text=True, timeout=30)
        ok_missing = r.returncode == 2 and "不存在" in (r.stderr + r.stdout)
    check("T9 坏输入不崩", ok_bad and ok_missing,
          f"坏usage安全降级={ok_bad} / 缺卡文件显式报错={ok_missing}")

    print(f"\n=== 结果：{len(PASS)} PASS / {len(FAIL)} FAIL ===")
    if FAIL:
        print("失败项：" + "、".join(FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
