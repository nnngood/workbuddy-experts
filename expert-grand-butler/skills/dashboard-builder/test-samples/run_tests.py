#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dashboard-builder 离线回归测试。

直接 import scripts/board.py 跑断言，不联网、不依赖第三方库。
用法：python3 test-samples/run_tests.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

from board import (LAYOUT_RULES, SCENARIOS, SCENARIO_NAME,  # noqa: E402
                   build_plan, detect_scenario, get_scenario)

SCENARIO_KEYS = ("sales", "traffic", "finance", "ops", "project")

CASES = [
    ("sales", "各区域销售业绩看板"),
    ("traffic", "App 访问流量与转化漏斗"),
    ("finance", "部门成本费用利润看板"),
    ("ops", "用户活跃与留存运营看板"),
    ("project", "研发项目进度里程碑看板"),
]

results = []


def check(name, ok, detail=""):
    results.append(ok)
    mark = "通过" if ok else "失败"
    print("  [{}] {}{}".format(mark, name, "（{}）".format(detail) if detail and not ok else ""))
    return ok


print("== 1. 五类场景判定 ==")
for expect, topic in CASES:
    got = detect_scenario(topic)
    check("场景 {} == 期望 {} （{}）".format(got, expect, topic), got == expect)

print("== 2. 等价性与边界 ==")
check("等价性：DAU DASHBOARD 大写归一后命中 ops",
      detect_scenario("DAU DASHBOARD") == "ops")
check("边界：无场景词回退 ops", detect_scenario("一个数据看板") == "ops")
check("边界：None 回退 ops", detect_scenario(None) == "ops")

print("== 3. 输出契约（五场景全查） ==")
check("五场景 KPI 均恰好 5 个",
      all(len(d["kpis"]) == 5 for d in SCENARIOS.values()))
check("五场景布局分区均不少于 5 个",
      all(len(d["zones"]) >= 5 for d in SCENARIOS.values()))
check("五场景图表映射均恰好 4 条",
      all(len(d["chart_map"]) == 4 for d in SCENARIOS.values()))
check("五场景维度均不少于 3 个",
      all(len(d["dims"]) >= 3 for d in SCENARIOS.values()))
check("五场景避坑均恰好 2 条",
      all(len(d["pitfalls"]) == 2 for d in SCENARIOS.values()))
check("五场景北极星与名称齐全且非空",
      all(d["north_star"].strip() for d in SCENARIOS.values())
      and set(SCENARIO_NAME) == set(SCENARIO_KEYS))
check("布局铁律恰好 4 条", len(LAYOUT_RULES) == 4)

print("== 4. 关键结论抽检 ==")
check("sales 北极星为 GMV", "GMV" in SCENARIOS["sales"]["north_star"])
check("finance 图表映射含瀑布图",
      any("瀑布图" in c for c in SCENARIOS["finance"]["chart_map"]))
check("project 图表映射含燃尽与甘特",
      any("燃尽" in c for c in SCENARIOS["project"]["chart_map"])
      and any("甘特" in c for c in SCENARIOS["project"]["chart_map"]))
check("traffic 图表映射含漏斗图",
      any("漏斗" in c for c in SCENARIOS["traffic"]["chart_map"]))
check("布局铁律含每图必带基准",
      any("基准" in r for r in LAYOUT_RULES))

print("== 5. build_plan 契约 ==")
plan = build_plan("App 访问流量与转化漏斗")
need = {"topic", "scenario", "scenario_name", "north_star", "kpis", "dims",
        "zones", "chart_map", "layout_rules", "pitfalls"}
check("build_plan 返回键齐全", need.issubset(plan.keys()))
check("build_plan 场景恒在五类中", plan["scenario"] in SCENARIO_KEYS)
check("文本含漏斗时自动判 traffic", plan["scenario"] == "traffic")
check("显式 --scenario 覆盖文本识别",
      build_plan("一个看板", scenario="finance")["scenario"] == "finance")
check("KPI 卡数量恒为 5", len(plan["kpis"]) == 5)

total = len(results)
passed = sum(results)
print("结论：{} / {} 通过".format(passed, total))
sys.exit(0 if passed == total else 1)
