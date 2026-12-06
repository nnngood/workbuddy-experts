#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dashboard-builder 的看板结构方案生成工具。

输入一句看板需求：识别业务场景（sales / traffic / finance / ops / project，
未识别回退 ops），输出北极星指标、五个一级指标、业务维度、布局分区、
指标到图表的选型映射、四条布局铁律与场景避坑。纯标准库、离线可用。

用法：
    python3 scripts/board.py "各区域销售业绩看板"
    python3 scripts/board.py --scenario finance "部门费用看板"
    python3 scripts/board.py --json "App 访问流量与转化漏斗"
"""

import argparse
import json
import sys

DEFAULT_SCENARIO = "ops"

# 场景识别：宽泛词在前兜底之外，特异指标词优先
SCENARIO_KEYWORDS = {
    "sales": ["销售", "成交", "gmv", "客单", "回款", "业绩", "提成"],
    "traffic": ["流量", "访问", "uv", "pv", "漏斗", "投放", "获客"],
    "finance": ["财务", "成本", "利润", "毛利", "现金流", "预算", "费用"],
    "ops": ["运营", "活跃", "留存", "dau", "mau", "用户增长", "会员"],
    "project": ["项目", "进度", "工时", "里程碑", "任务", "排期", "迭代"],
}

SCENARIO_NAME = {
    "sales": "销售", "traffic": "流量", "finance": "财务",
    "ops": "运营", "project": "项目",
}

LAYOUT_RULES = [
    "北极星唯一：一个看板只回答一个核心问题，两个北极星等于两个看板",
    "KPI 卡不超过 5 张：超出的进明细表或下钻页，不铺满首屏",
    "每图必带基准：目标线、同比、环比或行业值，没有基准的图只是数字陈列",
    "口径先行：指标定义、统计时间窗、过滤条件在页脚注明，一屏一主题滚动不超两屏",
]

SCENARIOS = {
    "sales": {
        "north_star": "销售额（GMV）",
        "kpis": ["GMV", "订单量", "客单价", "转化率", "退款率"],
        "dims": ["区域", "渠道", "品类", "时间段"],
        "zones": ["顶部 KPI 卡区（≤5 张）", "销售趋势区", "区域/渠道构成区",
                  "Top 商品排行区", "订单明细表"],
        "chart_map": ["GMV 趋势 → 折线图（带目标线）", "区域/渠道构成 → 堆叠条形图",
                      "Top 商品 → 横向条形图（先排序）", "目标达成 → 子弹图/进度条"],
        "pitfalls": ["KPI 卡超过 5 张等于没有重点，砍到一屏 5 张以内",
                     "只看总量不看达成率，看板变成数字汇报墙"],
    },
    "traffic": {
        "north_star": "有效访客数（UV）",
        "kpis": ["UV", "PV", "转化率", "跳出率", "获客成本"],
        "dims": ["渠道", "落地页", "设备", "地域"],
        "zones": ["顶部 KPI 卡区（≤5 张）", "流量趋势区", "渠道构成区",
                  "转化漏斗区", "落地页明细表"],
        "chart_map": ["UV/PV 趋势 → 双线折线图", "渠道构成 → 堆叠面积图",
                      "转化路径 → 漏斗图", "渠道效率对比 → 条形图（带均值线）"],
        "pitfalls": ["漏斗各环节口径不一致会让转化率失真，先定口径再画图",
                     "投放流量与自然流量混在一张图，结论会互相污染"],
    },
    "finance": {
        "north_star": "净利润",
        "kpis": ["营收", "毛利", "费用率", "现金流", "预算执行率"],
        "dims": ["部门", "成本中心", "月份", "项目"],
        "zones": ["顶部 KPI 卡区（≤5 张）", "利润趋势区", "费用构成区",
                  "预算达成区", "明细流水表"],
        "chart_map": ["利润趋势 → 折线图（同比双线）", "费用构成 → 堆叠条形图",
                      "预算执行 → 子弹图", "现金流变化 → 瀑布图"],
        "pitfalls": ["财务看板口径必须与财报一致，自造口径会失去信任",
                     "绝对值与比率混排时标清单位，忌同比环比混用"],
    },
    "ops": {
        "north_star": "活跃用户数（DAU）",
        "kpis": ["DAU", "留存率", "活跃时长", "付费率", "流失率"],
        "dims": ["渠道", "用户分层", "功能模块", "版本"],
        "zones": ["顶部 KPI 卡区（≤5 张）", "活跃趋势区", "留存曲线区",
                  "用户分层构成区", "功能使用明细表"],
        "chart_map": ["DAU 趋势 → 折线图（带目标线）", "留存 → 留存曲线（多期同期群对比）",
                      "用户分层 → 堆叠面积图", "功能使用 → 横向条形图（先排序）"],
        "pitfalls": ["留存曲线不标同期群（cohort）就没有可比性",
                     "单看 DAU 会被拉新粉饰，须与留存同看"],
    },
    "project": {
        "north_star": "里程碑达成率",
        "kpis": ["完成率", "延期任务数", "工时消耗", "阻塞数", "需求吞吐"],
        "dims": ["项目", "负责人", "优先级", "迭代"],
        "zones": ["顶部 KPI 卡区（≤5 张）", "燃尽趋势区", "任务状态构成区",
                  "人员负载区", "风险任务明细表"],
        "chart_map": ["进度燃尽 → 燃尽折线图（带理想线）", "任务状态 → 堆叠条形图",
                      "人员负载 → 横向条形图", "里程碑排期 → 甘特图"],
        "pitfalls": ["燃尽线不画理想线就无从判断快慢",
                     "看板只显示正常任务是装饰，阻塞与延期必须占一区"],
    },
}


def detect_scenario(text):
    """按固定优先级把需求判成 5 类之一；无命中回退 ops。"""
    low = (text or "").lower()
    for s, kws in SCENARIO_KEYWORDS.items():
        for kw in kws:
            if kw.lower() in low:
                return s
    return DEFAULT_SCENARIO


def get_scenario(key):
    """取场景模板；未知回退默认场景（深拷贝）。"""
    k = (key or DEFAULT_SCENARIO).strip().lower()
    for known in SCENARIOS:
        if known.lower() == k:
            return json.loads(json.dumps(SCENARIOS[known])), known
    return json.loads(json.dumps(SCENARIOS[DEFAULT_SCENARIO])), DEFAULT_SCENARIO


def build_plan(topic, scenario=None):
    """需求 → 看板结构方案字典（JSON 序列化友好）。"""
    data, key = get_scenario(scenario or detect_scenario(topic))
    out = {
        "topic": topic,
        "scenario": key,
        "scenario_name": SCENARIO_NAME[key],
        "north_star": data["north_star"],
        "kpis": list(data["kpis"]),
        "dims": list(data["dims"]),
        "zones": list(data["zones"]),
        "chart_map": list(data["chart_map"]),
        "layout_rules": list(LAYOUT_RULES),
        "pitfalls": list(data["pitfalls"]),
    }
    return out


def render(plan):
    """方案 → 终端友好文本。"""
    lines = []
    lines.append("需求：{}".format(plan["topic"] or "（空）"))
    lines.append("场景判定：{}（{}）".format(plan["scenario"], plan["scenario_name"]))
    lines.append("北极星指标：{}".format(plan["north_star"]))
    lines.append("一级指标（KPI 卡，≤5 张）：{}".format("、".join(plan["kpis"])))
    lines.append("业务维度：{}".format("、".join(plan["dims"])))
    lines.append("布局分区：")
    for i, z in enumerate(plan["zones"], 1):
        lines.append("  {}. {}".format(i, z))
    lines.append("图表选型映射：")
    for c in plan["chart_map"]:
        lines.append("  - {}".format(c))
    lines.append("布局铁律：")
    for r in plan["layout_rules"]:
        lines.append("  - {}".format(r))
    lines.append("场景避坑：")
    for p in plan["pitfalls"]:
        lines.append("  - {}".format(p))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="数据看板结构方案生成工具")
    ap.add_argument("topic", nargs="?", default="", help="看板需求描述")
    ap.add_argument("--topic", dest="topic_opt", default=None, help="显式指定需求")
    ap.add_argument("--scenario", dest="scenario", default=None,
                    help="显式指定场景（sales/traffic/finance/ops/project）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args(argv)

    topic = args.topic_opt if args.topic_opt is not None else args.topic
    plan = build_plan(topic, scenario=args.scenario)
    if args.json:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    else:
        print(render(plan))
    return 0


if __name__ == "__main__":
    sys.exit(main())
