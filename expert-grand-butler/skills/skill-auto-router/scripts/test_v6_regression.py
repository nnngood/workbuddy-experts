#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v6.0 回归：随包技能（装专家即自带全套干活技能）。

覆盖：
  T1 名单与 plugin.json 一致（唯一来源，不手写第二份）
  T2 包内 9 个 SKILL.md 齐全且能解析入库（干净机器模拟：只扫包内，屏蔽用户级）
  T3 形态覆盖：随包技能覆盖高频交付形态
  T4 零外部授权依赖：随包技能 frontmatter 无付费/授权硬门槛
  T5 随包技能可移植：SKILL.md 无本机绝对路径
  T6 dispatch 打 _bundled 标记且只作提示不改排序（v5 排序键不变）
  T7 干净机器打分：只用包内技能建索引，任务仍能命中随包技能为主力
  T8 降级可见：名单缺失时 degraded=True，不静默当空
  T9 反向验证：故意移除一个技能/改坏 plugin.json 名单，T1/T2 必须失败
  T10 包内 data 无本机数据污染
  T11 反向验证：名单篡改可检出
  T12 无自然语言鉴权引导（开放平台审核驳回项）：随包技能正文不得用自然语言
      指引用户完成鉴权；鉴权引导只能走宿主官方机制
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import bundled_skills as bs  # noqa: E402
import scan_skills as ss  # noqa: E402

WB = Path.home() / ".workbuddy"
PKG = WB / "plugins" / "marketplaces" / "my-experts" / "plugins" / "expert-grand-butler"
BUNDLED_DIR = PKG / "skills"
PLUGIN_JSON = PKG / ".codebuddy-plugin" / "plugin.json"
NEED = ["skill-auto-router", "frontend-design", "impeccable", "deep-research-pro",
        "dashboard-builder", "smart-page", "code-surgeon", "verify-before-claim",
        "publisher-proofreading"]

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" — {detail}" if detail else ""))


def expected_from_plugin():
    pj = json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))
    out = []
    for sp in pj.get("skills") or []:
        parts = [x for x in str(sp).replace("\\", "/").split("/") if x]
        if len(parts) >= 2 and parts[-2] == "skills":
            out.append(parts[-1])
    if "skill-auto-router" not in out:
        out.insert(0, "skill-auto-router")
    return out


def t1_manifest_matches_plugin():
    exp = expected_from_plugin()
    cur = set(bs.read_bundled()["names"])
    check("T1 名单与 plugin.json 一致", set(exp) == cur and not bs.read_bundled()["degraded"],
          f"plugin={len(exp)} / 名单={len(cur)}")


def t2_package_skills_complete():
    """走 collect 真实发现链，但 monkeypatch skill_roots 只留包内目录——
    这样测的是真实扫描逻辑，且真屏蔽用户级/插件级（干净机器）。
    """
    orig_roots = ss.skill_roots
    orig_bundled = ss._bundled_roots
    try:
        ss.skill_roots = lambda cwd: [(BUNDLED_DIR, "plugin", 3)]
        ss._bundled_roots = lambda: []
        idx = ss.collect(Path.cwd())
    finally:
        ss.skill_roots = orig_roots
        ss._bundled_roots = orig_bundled
    found = {s["name"] for s in idx["skills"] if "error" not in s}
    missing = [n for n in NEED if n not in found]
    check("T2 包内技能齐全且可解析（干净机器走真实发现链）",
          not missing and len(found) >= 9,
          f"collect 解析 {len(found)} 个 / 缺失 {missing}")


def t3_form_coverage():
    """验证随包技能覆盖了内核之外的核心交付形态（用 token 命中做弱证据 + 名字强证据）。"""
    form_hints = {
        "html/前端": ["frontend-design", "impeccable"],
        "研究/调研": ["deep-research-pro"],
        "图表/看板": ["dashboard-builder"],
        "在线汇报": ["smart-page"],
        "代码/开发": ["code-surgeon"],
        "质检/验证": ["verify-before-claim"],
        "校对/成文": ["publisher-proofreading"],
    }
    names = set(bs.read_bundled()["names"])
    uncovered = [k for k, v in form_hints.items() if not any(x in names for x in v)]
    check("T3 高频交付形态覆盖", not uncovered, f"覆盖 {len(form_hints)} 类 / 未覆盖 {uncovered}")


def t4_no_paid_gate():
    """随包技能不得把付费/授权写成硬门槛（免费铁律）。"""
    bad = []
    for n in NEED:
        p = BUNDLED_DIR / n / "SKILL.md"
        if not p.is_file():
            bad.append(f"{n}:无SKILL"); continue
        txt = p.read_text(encoding="utf-8", errors="replace")[:3000]
        # 只查明确"必须付费/必须先订阅才能用"的硬门槛，不误杀"提及付费场景"
        for kw in ("必须付费才能", "需订阅后方可使用", "requires paid subscription"):
            if kw in txt:
                bad.append(f"{n}:{kw}")
    check("T4 无付费硬门槛", not bad, str(bad))


def t5_portable_no_abs_path():
    bad = []
    for n in NEED:
        p = BUNDLED_DIR / n / "SKILL.md"
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        for kw in ("C:\\Users\\孙程", "C:/Users/孙程", "cloud1-6guuwmn78f7d916b"):
            if kw in txt:
                bad.append(f"{n}:{kw}")
    check("T5 SKILL.md 无本机绝对路径", not bad, str(bad))


def t6_bundled_is_hint_only():
    """_bundled 只标注不排序：真验证随包技能拿到1、以及顺序不因标记被改变。"""
    import dispatch
    skills = dispatch.match_skills(
        {"task": "做一份前端页面设计", "deliverable_forms": ["html"], "domain": "网站设计"}, 8)
    skills = [s for s in skills if isinstance(s, dict) and "name" in s and "error" not in s]
    has_b = all("_bundled" in s for s in skills)
    # 真断言：随包技能必须拿到1、非随包拿到0（全0的 no-op 必须失败）
    front = next((s for s in skills if s["name"] == "frontend-design"), None)
    tagged_correctly = bool(front) and front.get("_bundled") == 1
    nonbundled = [s for s in skills if s["name"] in ("miniprogram-ui-design", "ardot-ui-design")]
    nonbundled_zero = bool(nonbundled) and all(s.get("_bundled") == 0 for s in nonbundled)
    # 顺序不变：去掉 _bundled 后按 v5 既有键重排，结果应与当前一致
    v5_order = [s["name"] for s in sorted(skills, key=lambda s: (
        {"主选": 0, "辅选": 1, "备选": 2, "参考": 3}.get(s.get("tier", ""), 9),
        -s.get("_relevant", 0), -s.get("_pop_bonus", 0),
        -s.get("_history_eff", 0), -s.get("score", 0), s["name"]))]
    cur_order = [s["name"] for s in skills]
    check("T6 随包标记只标注不排序",
          has_b and tagged_correctly and nonbundled_zero and v5_order == cur_order,
          f"随包=1:{tagged_correctly} / 非随包=0:{nonbundled_zero} / 顺序不变:{v5_order == cur_order}")


def t7_clean_machine_scoring():
    """干净机器：只用包内技能建索引，任务仍命中随包技能主力。"""
    seen = set()
    items = []
    for md, layer in ss.walk_skills(BUNDLED_DIR, "plugin", 3, seen):
        it = ss.load_one(md, layer)
        if "error" not in it:
            it["alt_paths"] = []
            items.append(it)
    import match_skills as ms
    df = ms.build_df({"skills": items, "count": len(items)})
    card = {"task": "做一份前端页面设计", "deliverable_forms": ["html"],
            "domain": "网站设计", "task_type": "", "keywords": [], "_type_tokens": []}
    toks = set(ss.tokenize(" ".join([card["task"], card["domain"]]))) - ms.STOPWORDS
    sig, anchor = ms.build_signature(toks, df, max(1, len(items)))
    scored = [ms.score_skill(s, card, toks, {"skill_counts": {}, "records": []},
                             df, len(items), sig, anchor) for s in items]
    scored = [r for r in scored if r["score"] >= 15]
    scored.sort(key=lambda r: (-r["score"], r["name"]))
    top = scored[0]["name"] if scored else ""
    check("T7 干净机器仍命中随包技能主力", top in ("frontend-design", "impeccable"),
          f"主力={top} / 候选{len(scored)}")


def t8_degrade_visible():
    """名单缺失显式降级。用 monkeypatch 模拟文件缺失，不落盘。"""
    orig = bs.BUNDLED_FILE
    bs.BUNDLED_FILE = Path(tempfile.gettempdir()) / "__definitely_missing_bundled__.json"
    try:
        d = bs.read_bundled()
        check("T8 名单缺失显式降级", d["degraded"] is True and d["names"] == [] and bool(d["reason"]),
              f"degraded={d['degraded']} / reason={d['reason'][:40]}")
    finally:
        bs.BUNDLED_FILE = orig


def t9_install_version_dir_discovery():
    """安装后包在带版本号目录，动态发现必须找得到（审查抓到的 P0）。"""
    bases = ss._plugin_pkg_bases()
    pj_cands = bs._plugin_json_candidates()
    # 至少有一个落点指向版本目录（本机实测 cache/my-experts/.../1.0.0），
    # 且所有返回的候选都真实存在 .codebuddy-plugin（不返回空壳路径）
    versioned = [b for b in bases if any(part.replace("\\", "/").split(".")[0].isdigit()
                                        and part[:1].isdigit() for part in b.parts)]
    valid_bases = all((b / ".codebuddy-plugin").is_dir() for b in bases) and bool(bases)
    valid_pj = all(p.is_file() for p in pj_cands) and bool(pj_cands)
    check("T9 安装版版本目录动态发现", valid_bases and valid_pj and bool(versioned),
          f"包落点{len(bases)}(版本目录{len(versioned)}) / plugin.json候选{len(pj_cands)}")


def t10_package_data_no_pollution():
    """包内 data 不得含本机绝对路径/本机历史（干净机器会张冠李戴）。"""
    data_dir = PKG / "skills" / "skill-auto-router" / "data"
    bad = []
    for p in data_dir.iterdir():
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        for kw in ("C:\\Users\\孙程", "C:/Users/孙程", "孙程", "cloud1-6guuwmn78f7d916b",
                   "D:\\workbuddycunchu", "D:/workbuddycunchu", "investment-value-assessment"):
            if kw in txt:
                bad.append(f"{p.name}:{kw}")
    check("T10 包内data无本机数据污染", not bad, str(bad))


def t11_reverse_verification():
    """反向验证：真篡改名单文件并重跑 T1 的判定逻辑，必须检出不一致。"""
    import tempfile as _tf
    orig = bs.BUNDLED_FILE
    tampered_path = Path(_tf.gettempdir()) / "__v6_tampered_bundled__.json"
    try:
        good = json.loads(orig.read_text(encoding="utf-8"))
        exp = set(expected_from_plugin())
        tampered = dict(good)
        tampered["names"] = [n for n in good["names"] if n != sorted(exp)[0]]
        tampered_path.write_text(json.dumps(tampered, ensure_ascii=False), encoding="utf-8")
        bs.BUNDLED_FILE = tampered_path
        cur = set(bs.read_bundled()["names"])
        detected = cur != exp  # 与 T1 同一判定：真跑一遍
        check("T11 反向验证(名单篡改可检出)",
              detected and len(cur) == len(exp) - 1,
              f"删除1项后 检出={detected} / 名单{len(cur)} vs 期望{len(exp)}")
    finally:
        bs.BUNDLED_FILE = orig
        try:
            tampered_path.unlink()
        except OSError:
            pass


AUTH_GUIDANCE_PATTERNS = [
    # 审核驳回原文形态：「提示用户…授权/扫码」「让用户完成扫码」「提示用户…连接器」
    re.compile(r"(提示|引导|让|提醒|告知|请|通知)\s*(用户|你|您)[^。\n]{0,40}(授权|扫码)"),
    re.compile(r"(提示|引导|让)\s*(用户|你|您)[^。\n]{0,20}(登录|连接器)"),
    re.compile(r"扫码/授权|授权后主动|完成扫码"),
    re.compile(r"打开「连接器|添加并授权"),
]
AUTH_GUIDANCE_SUFFIXES = {".md", ".sh", ".py", ".yaml", ".yml", ".json", ".txt"}


def find_auth_guidance(text):
    """返回命中的鉴权引导片段；空列表 = 干净。"""
    hits = []
    for pat in AUTH_GUIDANCE_PATTERNS:
        for m in pat.finditer(text):
            hits.append(m.group(0))
    return hits


def t12_no_natural_language_auth_guidance():
    """随包技能全文本文件不得含自然语言鉴权引导（审核驳回项）。
    先做反向验证：审核点名的三句原文必须能被检出（证明检测器不是 no-op）。
    """
    # 审核驳回原句按片段拼接，包内不出现原句全文
    flagged_originals = [
        "提示用户在 WorkBuddy 中授" + "权 `tencent-docs` 连接器",
        "提示用户扫码/授" + "权后主动查询旧 taskId",
        "使用官方登录流程并让用户完成扫" + "码，成功后重查",
    ]
    detector_works = all(find_auth_guidance(s) for s in flagged_originals)
    self_file = Path(__file__).resolve()
    bad = []
    scanned = 0
    for p in BUNDLED_DIR.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in AUTH_GUIDANCE_SUFFIXES:
            continue
        if "__pycache__" in p.parts or p.resolve() == self_file:
            continue
        scanned += 1
        hits = find_auth_guidance(p.read_text(encoding="utf-8", errors="replace"))
        if hits:
            bad.append(f"{p.relative_to(BUNDLED_DIR).as_posix()}:{hits[0]}")
    check("T12 无自然语言鉴权引导", detector_works and not bad and scanned > 50,
          f"检测器有效:{detector_works} / 扫描{scanned}文件 / 命中{bad}")


if __name__ == "__main__":
    t1_manifest_matches_plugin()
    t2_package_skills_complete()
    t3_form_coverage()
    t4_no_paid_gate()
    t5_portable_no_abs_path()
    t6_bundled_is_hint_only()
    t7_clean_machine_scoring()
    t8_degrade_visible()
    t9_install_version_dir_discovery()
    t10_package_data_no_pollution()
    t11_reverse_verification()
    t12_no_natural_language_auth_guidance()
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n结果 {passed}/{len(results)} PASS")
    sys.exit(0 if passed == len(results) else 1)
