#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v7.0 回归：四条用户协作规则（防跑偏 / 借专家脑 / 反向采访 / 狂想+铁证）。

每一条都必须真跑脚本并验证真实字段，不能只扫字符串；
关键项带反向验证（篡改输入后断言必须失败），防止 no-op 假成功。
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PKG = SCRIPT_DIR.parents[2]
DC = SCRIPT_DIR / "delivery_contract.py"
AGENT = PKG / "agents" / "grand-butler.md"
SKILL = SCRIPT_DIR.parent / "SKILL.md"

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" — {detail}" if detail else ""))


def run(*args):
    p = subprocess.run([sys.executable, str(DC), *args], capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


def jrun(*args):
    code, out, err = run(*args)
    try:
        return code, json.loads(out), err
    except json.JSONDecodeError:
        return code, {}, err or out


def wjson(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def t1_script_surface():
    code, out, err = run("--help")
    cmds = ["big", "brief", "expertize", "interview", "evidence"]
    check("T1 五个子命令可用", code == 0 and all(c in out for c in cmds),
          f"commands={[c for c in cmds if c in out]}")


def t2_big_detection():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        big_card = wjson(d / "big.json", {"task": "做一份经营报表", "deliverable_forms": ["excel"],
                                          "domain": "零售", "quality_bar": "能上会"})
        small_card = wjson(d / "small.json", {"task": "这个技能叫啥", "deliverable_forms": [],
                                              "domain": "技能咨询"})
        c1, r1, _ = jrun("big", "--card", str(big_card))
        c2, r2, _ = jrun("big", "--card", str(small_card))
        ok = (c1 == 0 and r1.get("big") is True and bool(r1.get("reasons"))
              and c2 == 0 and r2.get("big") is False and r2.get("reasons") == [])
        check("T2 大活判定可区分且反向证伪", ok,
              f"大活={r1.get('big')} / 小问={r2.get('big')}")


def t3_brief():
    with tempfile.TemporaryDirectory() as td:
        card = wjson(Path(td) / "card.json", {
            "task": "做一份进销存经营报表", "task_type": "经营分析", "deliverable_forms": ["excel"],
            "domain": "电动车零售", "audience": "店长", "constraints": ["含毛利率"],
            "quality_bar": "能上会"})
        code, r, _ = jrun("brief", "--card", str(card), "--json")
        keys = ["核心目标", "要解决的问题", "分几步"]
        present = all(k in r for k in keys) and len(r.get("分几步", [])) >= 2
        confirm = r.get("需要用户确认") is True
        code2, r2, _ = jrun("brief", "--card", str(card), "--json", "--no-confirm",
                            "--waiver", "用户原话：不用确认，直接做")
        waived = (r2.get("需要用户确认") is False
                  and "不用确认" in str(r2.get("确认豁免", "")))
        cb, _, _ = jrun("brief", "--card", str(card), "--json", "--no-confirm")
        no_waiver_rejected = cb == 2  # 缺用户原话凭据必须拒绝，不能凭空跳过确认
        no_internal_digits = not any(x in json.dumps(r, ensure_ascii=False)
                                     for x in ["33.0", "135.1", "score", "_pop_bonus"])
        check("T3 简报三要素+确认开关", code == 0 and present and confirm and waived
              and no_waiver_rejected and no_internal_digits,
              f"三要素={present} / 需确认={confirm} / 豁免={waived} / 缺凭据拒绝={no_waiver_rejected}")


def t4_expertize():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        code0, tmpl, _ = jrun("expertize", "--template")
        template_ok = code0 == 0 and all(k in tmpl for k in ("hidden_work", "concepts", "rewritten"))
        bad = wjson(d / "bad.json", {"hidden_work": ["只写一条"], "concepts": ["待补充", "TBD"],
                                     "rewritten": "短"})
        cbad, rbad, _ = jrun("expertize", "--file", str(bad))
        good = wjson(d / "good.json", {
            "hidden_work": ["高手会先定毛利率口径", "高手会核对账期与成本归集"],
            "concepts": ["毛利率", "账期"],
            "rewritten": "按毛利率和账期两个口径，重做进销存经营报表"})
        cgood, rgood, _ = jrun("expertize", "--file", str(good))
        ok = (template_ok and cbad == 1 and len(rbad.get("errors", [])) >= 3
              and cgood == 0 and rgood.get("ok") is True)
        check("T4 专家脑三项校验+反向证伪", ok,
              f"坏样本退出={cbad}({len(rbad.get('errors', []))}错) / 好样本退出={cgood}")


def t5_interview():
    with tempfile.TemporaryDirectory() as td:
        state = str(Path(td) / "state.json")
        cats = []
        questions = []
        for i in range(3):
            code, r, _ = jrun("interview", "--state", state)
            if code != 0 or r.get("complete"):
                break
            cats.append(r.get("category"))
            questions.append(r.get("question"))
            _, _, _ = jrun("interview", "--state", state, "--answer", f"回答{i}")
        code4, r4, _ = jrun("interview", "--state", state)
        state_data = json.loads(Path(state).read_text(encoding="utf-8"))
        import delivery_contract as dc
        bank = {q for qs in dc.QUESTION_BANK.values() for q in qs}
        unique_questions = len(set(questions)) == 3 and all(isinstance(q, str) and q for q in questions)
        one_q_each = all(q in bank for q in questions)  # 每次只出问题库里的一问，不拼接多问
        order_ok = cats == ["隐性标准", "判断依据", "不合格红线"]
        answered = len(state_data["answers"]) == 3
        done = code4 == 0 and r4.get("complete") is True
        check("T5 反向采访一次一问、三类轮转、状态留痕",
              unique_questions and one_q_each and order_ok and answered and done,
              f"顺序={cats} / 唯一问题={unique_questions} / 已答={answered} / 完成={r4.get('complete')}")


def t6_evidence():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        deliverable = d / "report.md"
        deliverable.write_text("真实交付物：毛利率 20%，账期 30 天", encoding="utf-8")
        digest = hashlib.sha256(deliverable.read_bytes()).hexdigest()
        good_data = {
            "deliverables": [str(deliverable)],
            "claim": "本次报表已交付并完成三项验收",
            "plan": {"simpler": "只保留店长要看的四项指标，去掉冗余图表",
                     "leap": "用现成账期口径一次生成，替代逐店手工汇总"},
            "failure_cases": [
                {"case": "毛利率口径用错导致整张表失真", "evidence": f"file:{deliverable}",
                 "verify": "抽查三笔记录的毛利计算与原始单据一致"},
                {"case": "漏掉未结账期把收入算重",
                 "evidence": f"contains:{deliverable}::毛利率",
                 "verify": "核对账期字段与原始数据逐条比对"},
                {"case": "把内部打分数字写进交付物",
                 "evidence": f"sha256:{deliverable}::{digest}",
                 "verify": "重新计算交付物哈希并与声明比对"},
            ]}
        good = wjson(d / "good.json", good_data)
        cc, rc, _ = jrun("evidence", "--file", str(good), "--check")
        cr, out, _ = run("evidence", "--file", str(good), "--render")
        rendered_ok = cr == 0 and out.count("翻车反例") >= 3 and "量级提升点" in out

        bad = dict(good_data)
        bad["failure_cases"] = good_data["failure_cases"][:2]
        bad2 = wjson(d / "bad2.json", bad)
        cb, rb, _ = jrun("evidence", "--file", str(bad2), "--check")

        fake = dict(good_data)
        fake["failure_cases"] = [{"case": "随便写的", "evidence": "我确认已完成", "verify": "不用验"}
                                 for _ in range(3)]
        fake["plan"] = {"simpler": "待补充", "leap": "TBD"}
        fake["claim"] = "完成"
        cf, rf, _ = jrun("evidence", "--file", wjson(d / "fake.json", fake), "--check")

        fake_cmd = dict(good_data)
        fake_cmd["failure_cases"] = [dict(c) for c in good_data["failure_cases"]]
        fake_cmd["failure_cases"][1]["evidence"] = "command:xxxxxxxx_not_a_real_command"
        cfc, rfc, _ = jrun("evidence", "--file", wjson(d / "fakecmd.json", fake_cmd), "--check")
        evidence_checked = (len(rc.get("evidence_checks", [])) == 3
                            and all(x.get("ok") is True for x in rc["evidence_checks"]))
        cmd_rejected = cfc == 1 and any("证据必须标注" in e for e in rfc.get("errors", []))

        bad_content = dict(good_data)
        bad_content["failure_cases"] = [dict(c) for c in good_data["failure_cases"]]
        bad_content["failure_cases"][1]["evidence"] = f"contains:{deliverable}::不存在的字样"
        bad_content["failure_cases"][2]["evidence"] = f"sha256:{deliverable}::0000000000"
        cbc, rbc, _ = jrun("evidence", "--file", wjson(d / "badcontent.json", bad_content), "--check")
        content_rejected = cbc == 1 and len(rbc.get("errors", [])) >= 2

        other_file = d / "别的文件.md"
        other_file.write_text("毛利率 账期", encoding="utf-8")
        unbound = dict(good_data)
        unbound["failure_cases"] = [dict(c) for c in good_data["failure_cases"]]
        unbound["failure_cases"][0]["evidence"] = f"file:{other_file}"
        cuf, ruf, _ = jrun("evidence", "--file", wjson(d / "unbound.json", unbound), "--check")
        unbound_rejected = cuf == 1 and any("未绑定交付物" in e for e in ruf.get("errors", []))

        bad_type = dict(good_data)
        bad_type["deliverables"] = [123]
        ct, _, et = jrun("evidence", "--file", wjson(d / "badtype.json", bad_type), "--check")
        type_clean = ct == 2 and "Traceback" not in et

        ok = (cc == 0 and rc.get("ok") is True and rendered_ok and evidence_checked
              and cb == 1 and cf == 1 and len(rf.get("errors", [])) >= 3
              and cmd_rejected and content_rejected and unbound_rejected and type_clean)
        check("T6 铁证校验+空口完成反向证伪", ok,
              f"合规={cc}/实物证据核实={evidence_checked}/少一条={cb}/空口={cf}/命令伪造={cfc}/内容篡改={cbc}/越界证据={cuf}/坏类型={ct}")


MARKERS = ["delivery_contract.py", "防跑偏", "借专家脑", "反向采访", "铁证"]


def prompt_missing(a: str, s: str) -> tuple:
    """纯函数：T7 与 T8 共用同一判定，反向验证必须真重跑。"""
    return ([m for m in MARKERS if m not in a], [m for m in MARKERS if m not in s])


def t7_rules_in_prompts():
    a = AGENT.read_text(encoding="utf-8") if AGENT.is_file() else ""
    s = SKILL.read_text(encoding="utf-8") if SKILL.is_file() else ""
    missing_agent, missing_skill = prompt_missing(a, s)
    check("T7 四条规则进入 agent 与内核提示词", not missing_agent and not missing_skill,
          f"agent缺={missing_agent} / 内核缺={missing_skill}")


def t8_reverse_prompt_verification():
    """反向验证 T7：把两个提示词的标记都抹掉，同一判定必须失败。"""
    a = AGENT.read_text(encoding="utf-8")
    s = SKILL.read_text(encoding="utf-8")
    tampered_a = a
    tampered_s = s
    for m in MARKERS:
        tampered_a = tampered_a.replace(m, "")
        tampered_s = tampered_s.replace(m, "")
    ma, ms = prompt_missing(tampered_a, tampered_s)
    original_ma, original_ms = prompt_missing(a, s)
    detected = bool(ma) and bool(ms) and not original_ma and not original_ms
    check("T8 反向验证(提示词缺规则可检出)", detected,
          f"篡改后agent缺={len(ma)}/内核缺={len(ms)}；原文缺={len(original_ma)}/{len(original_ms)}")


def t9_portable():
    bad = []
    for p in (DC, Path(__file__).resolve()):
        txt = p.read_text(encoding="utf-8")
        for kw in ("C:\\Users\\" + "孙程", "C:/Users/" + "孙程",
                   "D:\\work" + "buddycunchu", "D:/work" + "buddycunchu"):
            if kw in txt:
                bad.append(f"{p.name}:{kw}")
    check("T9 新增脚本无本机绝对路径", not bad, str(bad))


if __name__ == "__main__":
    t1_script_surface()
    t2_big_detection()
    t3_brief()
    t4_expertize()
    t5_interview()
    t6_evidence()
    t7_rules_in_prompts()
    t8_reverse_prompt_verification()
    t9_portable()
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n结果 {passed}/{len(results)} PASS")
    sys.exit(0 if passed == len(results) else 1)
