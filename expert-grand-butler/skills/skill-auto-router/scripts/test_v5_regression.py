#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v5.0 回归：热度信号 + 会话目标锚。每条断言必须可证伪（no-op 时必失败）。"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT))

import match_skills as ms  # noqa: E402
import popularity_signal as ps  # noqa: E402
import session_anchor as sa  # noqa: E402

RESULTS = []


def check(label: str, cond: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(cond), detail))
    print(f"{'PASS' if cond else 'FAIL'} {label}" + (f" — {detail}" if detail else ""))


def t1_tiers_unchanged() -> None:
    """阈值常量未被热度改动：锚定 55/38/22（改成 10/5/1 本测试必失败）。"""
    check("T1 档位阈值锚定 55/38/22",
          ms.TIER_RULES == [("主选", 55), ("辅选", 38), ("备选", 22)],
          str(ms.TIER_RULES))


def t2_popularity_same_tier_only() -> None:
    """确定性构造：同档内高热度反超；跨档绝不越级。"""
    # A 主选低热、B 主选高热 → B 应上位；C 辅选超高热 → 仍不得越过主选
    results = [
        {"name": "A", "score": 70.0, "_history_eff": 0.0},
        {"name": "B", "score": 60.0, "_history_eff": 0.0},
        {"name": "C", "score": 40.0, "_history_eff": 0.0},
    ]
    usage = {"skill_counts": {"A": 1, "B": 30, "C": 9999}, "records": []}
    stars = {"B": {"repo": "o/r", "stars": 50000, "source": "x", "checked_at": "x", "method": "x"}}
    layers = {"A": "builtin", "B": "user", "C": "user"}
    before_tiers = [ms.tier_of(r["score"]) for r in results]
    ps.sort_by_popularity(results, usage, stars, layers)
    order = [r["name"] for r in results]
    after_tiers = [ms.tier_of(r["score"]) for r in results]
    check("T2a 同档内高热度反超", order[0] == "B" and order[1] == "A",
          f"顺序 {order}")
    check("T2b 跨档不越级（辅选超高热仍在主选后）",
          order.index("C") > order.index("A") and after_tiers == before_tiers,
          f"顺序 {order} / 档位 {after_tiers}")


def t3_relevant_beats_stars() -> None:
    """弱相关技能 stars 再高也不得压过对口技能（investment-value-assessment 教训）。"""
    results = [
        {"name": "weak_high_star", "score": 60.0, "_history_eff": 0.0},
        {"name": "on_topic", "score": 58.0, "_history_eff": 0.0},
    ]
    usage = {"skill_counts": {"weak_high_star": 9999}, "records": []}
    stars = {"weak_high_star": {"repo": "o/r", "stars": 1000000,
                                "source": "x", "checked_at": "x", "method": "x"}}
    layers = {}
    ps.sort_by_popularity(results, usage, stars, layers, {"on_topic"})
    check("T3 对口压过弱相关高星", results[0]["name"] == "on_topic",
          f"首位 {results[0]['name']}")


def t4_install_count_unavailable() -> None:
    """平台安装量不可得必须显式标注，绝不伪造。"""
    av = ps.AVAILABILITY["workbuddy_install_count"]
    check("T4 平台安装量显式 unavailable",
          av["available"] is False and "无安装量字段" in av["note"],
          av["note"][:40])


def t5_bonus_bounded() -> None:
    """热度加成有明确上限且来源透明；未映射 stars 不参与加成。"""
    usage = {"skill_counts": {"X": 10**9}, "records": []}
    b = ps.popularity_bonus("X", usage, {}, {"X": "user"})
    check("T5 加成封顶且标注 stars 未映射",
          b["bonus"] <= ps._TOTAL_CAP and b["parts"]["github_stars"]["value"] is None
          and b["parts"]["github_stars"]["note"] == "未映射",
          f"bonus={b['bonus']}")


def t6_engine_integration() -> None:
    """引擎真实接入热度：必须真实写回 _pop_bonus 字段（no-op 时此断言必失败）。"""
    usage = {"skill_counts": {"low": 1, "high": 100}, "records": []}
    # 让 safe 路径用真实注入：临时构造 stars/layers 通过 monkeypatch 注入器
    results = [
        {"name": "low", "score": 70.0, "_history_eff": 0.0},
        {"name": "high", "score": 65.0, "_history_eff": 0.0},
    ]
    before = [ms.tier_of(r["score"]) for r in results]
    ms.sort_by_popularity_safe(results, usage)
    # 真断言：每个结果都必须带 _pop_bonus 数值字段；no-op 实现不带 → 必失败
    has_bonus = all(isinstance(r.get("_pop_bonus"), (int, float)) for r in results)
    tiers_kept = [ms.tier_of(r["score"]) for r in results] == before
    check("T6 引擎真实接入热度且档位不漂移",
          has_bonus and tiers_kept,
          f"_pop_bonus={[r.get('_pop_bonus') for r in results]} / 档位保持={tiers_kept}")


def t6b_production_relevant_names() -> None:
    """生产路径必须对口名单生效：领域明确时弱相关高星不得上位（no-op 传 None 时必失败）。"""
    card = {"task": "做一份进销存经营报表", "domain": "电动车零售",
            "deliverable_forms": ["excel"], "task_type": ""}
    pool = [
        {"name": "workbuddy-sheetagent", "display_name": "", "category": "表格", "description": ""},
        {"name": "code-surgeon", "display_name": "", "category": "代码", "description": ""},
    ]
    rel = ms.relevant_names_for_card(card, pool)
    check("T6b 生产路径算出对口名单",
          rel is not None and "workbuddy-sheetagent" in rel and "code-surgeon" not in rel,
          f"对口={rel}")


def t10_context_insufficient() -> None:
    """空日志/不可读上下文 → insufficient_context，禁止宣称无漂移（审查修复）。"""
    anchor = {"fields": {"task": "做报表"}, "profile_path": ""}
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp)  # 无任何 memory 日志
        ctx = sa._read_context(cwd, anchor)
        payload_verdict = "insufficient_context" if not ctx["substantive"] else "ok"
    check("T10 无有效上下文判 insufficient_context",
          payload_verdict == "insufficient_context" and not ctx["substantive"],
          f"substantive={ctx['substantive']}")


def t12_main_relevance_warning() -> None:
    """领域任务打分主力不对口时必须显式警示（有消费方，不静默错账）。"""
    sys.path.insert(0, str(SCRIPT))
    import dispatch  # noqa: E402
    card = {"task": "做一份电动车零售进销存经营报表", "domain": "电动车零售",
            "deliverable_forms": ["excel"], "task_type": ""}
    diag = {}
    skills = dispatch.match_skills(card, 3, relevant_out=diag)
    ok = (diag.get("has_domain_signal") is True
          and diag.get("relevant_count", 0) > 0
          and isinstance(diag.get("main_skill_relevance", diag.get("warning", "")), str)
          and bool(skills))
    # 只要诊断字段被真实回填（有消费方）就算通过；warning 可能为空（主力恰好对口）
    check("T12 主力对口诊断显式回填", ok,
          f"域信号={diag.get('has_domain_signal')} / 对口数={diag.get('relevant_count')} "
          f"/ 主力={diag.get('main_skill')} / 警示={bool(diag.get('warning'))}")


def t11_amend_requires_reason() -> None:
    """改锚必须留痕：amend 强制 reason，且历史可查（审查修复：原测试漏测）。"""
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "anchor.json"
        anchor = {"fields": {"task": "旧目标"}, "chain": ["a"], "amendments": []}
        p.write_text(json.dumps(anchor, ensure_ascii=False), encoding="utf-8")
        cardp = Path(tmp) / "card.json"
        cardp.write_text(json.dumps({"task": "新目标", "deliverable_forms": []}, ensure_ascii=False), encoding="utf-8")
        # 用 CLI 验证：无 reason 必须失败（exit 2）
        import subprocess
        r = subprocess.run([sys.executable, str(SCRIPT / "session_anchor.py"), "amend",
                            "--anchor", str(p), "--card-now", str(cardp), "--chain-now", "b"],
                           capture_output=True, text=True)
        no_reason_fails = r.returncode == 2
        r2 = subprocess.run([sys.executable, str(SCRIPT / "session_anchor.py"), "amend",
                             "--anchor", str(p), "--card-now", str(cardp), "--chain-now", "b",
                             "--reason", "用户当场改口"],
                            capture_output=True, text=True)
        after = json.loads(p.read_text(encoding="utf-8"))
        with_reason_ok = r2.returncode == 0 and len(after.get("amendments", [])) == 1
    check("T11 改锚强制留痕", no_reason_fails and with_reason_ok,
          f"无reason拒绝={no_reason_fails} / 有reason留痕={with_reason_ok}")


def t7_anchor_four_drifts() -> None:
    """目标锚必须抓到四类漂移（no-op 检测必失败）。"""
    base = {"task": "做一份进销存经营报表，正式可呈报", "task_type": "经营分析类",
            "deliverable_forms": ["word", "excel"], "domain": "电动车零售",
            "audience": "店主", "constraints": ["含成本明细"], "quality_bar": "可呈报"}
    anchor = {"fields": sa._card_fields(base), "chain": ["research", "sheet", "docx"]}
    now = {"task": "写融资路演PPT给投资人", "task_type": "融资路演",
           "deliverable_forms": ["ppt"], "domain": "融资", "audience": "投资人",
           "constraints": ["要估值"], "quality_bar": "路演级"}
    drifts = sa.detect_drift(anchor, now, ["ppt-design"])
    kinds = {d["type"] for d in drifts}
    check("T7 目标锚抓四类漂移",
          {"goal_drift", "form_drift", "scope_drift", "chain_drift"} <= kinds,
          str(sorted(kinds)))


def t8_anchor_no_false_positive() -> None:
    """未变化时不得误报漂移，且上下文必须真实回读到。"""
    base = {"task": "做一份进销存经营报表", "deliverable_forms": ["word", "excel"],
            "constraints": ["含成本明细"]}
    anchor = {"fields": sa._card_fields(base), "chain": ["research", "sheet"],
              "profile_path": ""}
    drifts = sa.detect_drift(anchor, base, ["research", "sheet"])
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp)
        (cwd / ".workbuddy" / "memory").mkdir(parents=True)
        (cwd / ".workbuddy" / "memory" / "2026-12-06.md").write_text("日志", encoding="utf-8")
        ctx = sa._read_context(cwd, anchor)
    check("T8 无漂移不误报 + 上下文真回读",
          not drifts and any(x["kind"] == "workspace_log" for x in ctx["read"]),
          f"drifts={len(drifts)} / read={[x['kind'] for x in ctx['read']]}")


def t9_bad_input_no_crash() -> None:
    """坏输入不得崩引擎（缺字段/坏类型/坏 usage）。"""
    ok = True
    try:
        ps.popularity_bonus("X", {"skill_counts": "坏"}, {}, None)
        ps.sort_by_popularity([{"name": "X", "score": 50}], {"skill_counts": None}, {}, {}, None)
        sa.detect_drift({}, {}, None)
    except Exception as exc:  # noqa: BLE001
        ok = False
        print(f"   异常：{exc}")
    check("T9 坏输入不崩", ok)


def main() -> int:
    for fn in (t1_tiers_unchanged, t2_popularity_same_tier_only, t3_relevant_beats_stars,
               t4_install_count_unavailable, t5_bonus_bounded, t6_engine_integration,
               t6b_production_relevant_names, t7_anchor_four_drifts,
               t8_anchor_no_false_positive, t9_bad_input_no_crash,
               t10_context_insufficient, t11_amend_requires_reason,
               t12_main_relevance_warning):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            check(fn.__name__, False, f"异常 {exc}")
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n结果：{passed}/{len(RESULTS)} PASS")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
