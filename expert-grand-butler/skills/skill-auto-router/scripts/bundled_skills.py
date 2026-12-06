#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""随包技能名单：判定某技能是否为「大掌柜自带」（装了专家就有，不依赖用户另装）。

设计要点（架构铁律）：
- 名单唯一来源是专家包 plugin.json 的 skills 数组，**自动生成**，不手写第二份——
  手写两份必然脱节（历史教训：写死的偏好/幽灵技能）。
- 「随包自带」是名单属性，不是路径属性：本机用户级有同名技能时按层级正常优先，
  干净机器上随包技能落到 plugins/cache 被扫描到，两种情况都成立。
- 随包标记只作可用性提示与同档 tie-break，绝不改主分数/档位（55/38/22 不动）。
- 名单文件缺失时显式降级并可见，不静默当作空。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
DATA_DIR = SKILL_DIR / "data"
BUNDLED_FILE = DATA_DIR / "bundled_skills.json"

# 专家包 plugin.json：本地开发包 → 安装后 cache，两处都探测。
# 本内核同时存在于「用户级」与「专家包内」两个副本，不能靠相对层级猜包位置，
# 必须枚举真实候选并取第一个存在的（避免写死单一路径）。
WB = Path.home() / ".workbuddy"


def _plugin_json_candidates() -> list:
    """枚举 plugin.json 落点：开发包 + 安装包的版本子目录，动态发现不写死版本号。"""
    bases = [
        WB / "plugins" / "marketplaces" / "my-experts" / "plugins" / "expert-grand-butler",
        WB / "plugins" / "marketplaces" / "experts" / "plugins" / "expert-grand-butler",
        WB / "plugins" / "cache" / "my-experts" / "expert-grand-butler",
        WB / "plugins" / "cache" / "experts" / "expert-grand-butler",
    ]
    out = []
    for base in bases:
        if not base.is_dir():
            continue
        direct = base / ".codebuddy-plugin" / "plugin.json"
        if direct.is_file():
            out.append(direct)
        try:
            for ver in sorted(base.iterdir(), reverse=True):
                pj = ver / ".codebuddy-plugin" / "plugin.json"
                if ver.is_dir() and pj.is_file():
                    out.append(pj)
        except OSError:
            pass
    return out

SELF_NAME = "skill-auto-router"


def read_bundled() -> dict:
    """读名单文件；不存在/损坏时返回显式降级标记。"""
    if not BUNDLED_FILE.is_file():
        return {"names": [], "degraded": True,
                "reason": f"名单文件缺失: {BUNDLED_FILE}", "source": ""}
    try:
        d = json.loads(BUNDLED_FILE.read_text(encoding="utf-8"))
        names = d.get("names") or []
        if not isinstance(names, list):
            raise ValueError("names 不是数组")
        return {"names": [str(x) for x in names], "degraded": bool(d.get("degraded", False)),
                "reason": str(d.get("reason", "")), "source": str(d.get("source", ""))}
    except Exception as exc:  # noqa: BLE001
        return {"names": [], "degraded": True,
                "reason": f"名单文件损坏: {exc}", "source": str(BUNDLED_FILE)}


def is_bundled(name: str, names: set | None = None) -> bool:
    if names is None:
        names = set(read_bundled()["names"])
    return name in names


def expected_names_from_plugin() -> tuple:
    """从 plugin.json 解析期望名单。返回 (names, src, error)。

    regenerate 与 --check 共用这一份解析逻辑，避免两处重复且一处漏异常捕获。
    """
    src = None
    for cand in _plugin_json_candidates():
        if cand.is_file():
            src = cand
            break
    if src is None:
        return [], None, "未找到 plugin.json"
    try:
        pj = json.loads(src.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [], src, f"plugin.json 损坏: {exc}"
    skills = pj.get("skills") or []
    if not isinstance(skills, list):
        return [], src, "plugin.json skills 不是数组"
    names = []
    for sp in skills:
        sp = str(sp)
        rel = sp[2:] if sp.startswith("./") else sp
        parts = [x for x in rel.replace("\\", "/").split("/") if x]
        if len(parts) >= 2 and parts[-2] == "skills":
            nm = parts[-1]
            if nm not in names:
                names.append(nm)
    if SELF_NAME not in names:
        names.insert(0, SELF_NAME)
    return names, src, ""


def regenerate_from_plugin_json() -> dict:
    """从 plugin.json 的 skills 数组重建名单。返回写入结果。"""
    names, src, err = expected_names_from_plugin()
    if err:
        return {"ok": False, "reason": err}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    # 来源只记相对标识，不写绝对路径——名单要随包发布到别人的机器，
    # 写死本机路径会把用户目录泄漏出去且换机后失真（架构铁律）。
    try:
        rel_source = str(src.relative_to(Path.home() / ".workbuddy"))
    except ValueError:
        rel_source = src.name
    payload = {
        "generated_from": rel_source,
        "names": names,
        "count": len(names),
        "degraded": False,
        "note": "由 plugin.json skills 数组自动生成；勿手写。随包自带=装专家即拥有。",
    }
    BUNDLED_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "names": names, "file": str(BUNDLED_FILE)}


def mark_bundled(results: list, names: set | None = None) -> list:
    """给结果打 _bundled 标记（0/1），供消费方核对可用性；不排序、不改分数。

    名单不可用（缺失/损坏）时打 -1，绝不当成 0（"需另装"）——
    把"不知道"伪装成"确定不是随包"是静默错账。
    """
    if results is None:
        return []
    rec = read_bundled()
    if names is None:
        names = set(rec["names"])
    for r in results:
        if isinstance(r, dict):
            r["_bundled"] = (-1 if rec["degraded"] else
                             (1 if is_bundled(str(r.get("name", "")), names) else 0))
    return results


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="随包技能名单（唯一来源=plugin.json skills 数组）")
    ap.add_argument("--regenerate", action="store_true", help="从 plugin.json 重建名单")
    ap.add_argument("--check", action="store_true", help="检查名单与 plugin.json 是否一致")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.regenerate:
        res = regenerate_from_plugin_json()
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"重建: {res.get('ok')} / {len(res.get('names', []))} 个技能")
        return 0 if res.get("ok") else 2

    cur = read_bundled()
    if args.check:
        expected, _, err = expected_names_from_plugin()
        same = (not err) and bool(expected) and set(expected) == set(cur["names"])
        cur["check"] = {"ok": same, "expected": expected, "actual": cur["names"],
                        "error": err}
        if args.json:
            print(json.dumps(cur, ensure_ascii=False, indent=2))
        else:
            print(f"名单一致性: {'OK' if same else 'MISMATCH'} / {len(cur['names'])} 个"
                  + (f" / {err}" if err else ""))
        return 0 if same else 2

    print(json.dumps(cur, ensure_ascii=False, indent=2) if args.json
          else f"随包技能 {len(cur['names'])} 个: {', '.join(cur['names'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
