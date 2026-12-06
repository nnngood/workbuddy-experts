#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""造样本看板需求文件（供演示 / 截图 setup 用）。

用法：python3 test-samples/make_samples.py /tmp/db_demo
"""

import os
import sys

SAMPLES = {
    "sales.txt": "各区域销售业绩看板",
    "traffic.txt": "App 访问流量与转化漏斗",
    "finance.txt": "部门成本费用利润看板",
    "ops.txt": "用户活跃与留存运营看板",
    "project.txt": "研发项目进度里程碑看板",
}


def main(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for name, text in SAMPLES.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print("已生成 {} 个样本需求文件 → {}".format(len(SAMPLES), out_dir))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("用法：python3 make_samples.py <输出目录>", file=sys.stderr)
        sys.exit(1)
    main(sys.argv[1])
