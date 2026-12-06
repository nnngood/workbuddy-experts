#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验【预置组合库自身】：确保 references/known-combos.md 里的技能/专家名在本机存在。

背景：2026-12-06 发现旧 known-combos.md 里约 40 个技能名全部来自另一台机器，
本机一个都不存在，导致大掌柜推荐「幽灵技能」。本脚本把这类错误变成可自动检出的硬失败。

⚠️ 用途边界（2026-12-06 审核反馈）：
   本脚本【只】校验预置组合库 known-combos.md 是否自洽。
   【严禁】用它去否定用户提供的归档/点名的成员，或据此推翻用户已指定的链路。
   本机索引零命中 ≠ 幽灵，只说明"我这儿没有记录"，不说明"用户给的东西是假的"。
   用户提供的材料一律按「用户已验证」处理。

用法：
  python verify_combos.py              # 校验，发现幽灵名返回退出码 1
  python verify_combos.py --json       # 机器可读输出
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = SKILL_DIR / "data"
REF_DIR = SKILL_DIR / "references"
COMBO_FILE = REF_DIR / "known-combos.md"
SKILL_INDEX = DATA_DIR / "skill_index.json"
EXPERT_INDEX = DATA_DIR / "expert_index.json"

# 同时识别反引号名和裸技能名（组合块里大量是裸名）
NAME_RE = re.compile(r"`?([a-z][a-z0-9\-_]{2,})`?")
# 这些是命令/参数，不是技能名
IGNORE = {
    "word", "ppt", "pptx", "excel", "xlsx", "html", "docx", "pdf", "csv", "json",
    "md", "code", "api", "url", "vip", "team", "agent", "true", "false",
    "skillautorouter", "python", "bash", "powershell", "card", "json",
}


def load_names(path: Path, key: str):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return set(), 0
    items = data.get(key, [])
    return {x.get("name", "").lower() for x in items if isinstance(x, dict)}, len(items)


def main() -> int:
    ap = argparse.ArgumentParser(description="校验预置组合库里的技能/专家名是否本机存在")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    text = COMBO_FILE.read_text(encoding="utf-8")
    mentioned = set(NAME_RE.findall(text)) - IGNORE

    skill_names, n_skills = load_names(SKILL_INDEX, "skills")
    expert_names, n_experts = load_names(EXPERT_INDEX, "experts")

    recognized = sorted(n for n in mentioned if n in skill_names)
    # 判断规则：名字若不在技能索引、也不在专家索引，且出现在「代码组合块」里才算幽灵。
    # 为简单稳妥，先收集所有反引号名，再排除已知命令词；剩下的若两库都没有则报告为「未识别」，
    # 其中出现在 ``` 代码块中的视为幽灵（硬错误），表格/说明中的视为参考（警告）。
    in_code_block = False
    block_lang = ""
    ghosts = set()
    for line in text.splitlines():
        if line.strip().startswith("```"):
            if in_code_block:
                in_code_block = False
                block_lang = ""
            else:
                in_code_block = True
                block_lang = line.strip()[3:].strip().lower()
            continue
        if not in_code_block or block_lang != "text":
            # 只校验 ```text 组合块；```bash 是命令，里面的词不是技能名
            continue
        # 组合库格式：每行第一个英文 token 就是技能名，后面是中文说明。
        # 只取行首 token，避免把中文注释里的普通英文词误判为技能。
        m = re.match(r"^\s*([a-z][a-z0-9\-_]{2,})", line)
        if not m:
            continue
        n = m.group(1).lower()
        if n in IGNORE:
            continue
        if n not in skill_names and n not in expert_names:
            ghosts.add(n)

    report = {
        "scope": "仅校验预置组合库 known-combos.md 自身，不得用于否定用户提供的材料",
        "combo_file": str(COMBO_FILE),
        "skill_index_size": n_skills,
        "expert_index_size": n_experts,
        "mentioned_names": len(mentioned),
        "recognized_names": len(recognized),
        "ghosts_in_code_blocks": sorted(ghosts),
        "note": "本机索引零命中 ≠ 幽灵；用户归档/点名成员按用户已验证处理",
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"校验 {COMBO_FILE.name}：索引 {n_skills} 技能 / {n_experts} 专家，引用 {len(mentioned)} 个名字")
        if ghosts:
            print(f"❌ 预置组合库发现 {len(ghosts)} 个幽灵名（代码块内、两库均不存在）：")
            for g in sorted(ghosts):
                print(f"   - {g}")
        else:
            print("✅ 预置组合库所有代码块的技能/专家名均在本机存在")
        print("   边界：本结果只说明预置组合库自洽性；本机零命中不等于幽灵，不能据此否定用户提供的材料")
    return 1 if ghosts else 0


if __name__ == "__main__":
    sys.exit(main())
