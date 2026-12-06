# -*- coding: utf-8 -*-
"""生成独立可打开的 HTML 审校报告。

用法:
  python generate_html.py --issues <issues.json> [--output <out.html>]
数据源为 ISSUES JSON（见 references/output-spec.md）。含：统计卡、质量判定、
语义审校重点面板、可筛选意见卡、维度统计、修正路径、数据一致性/政治导向结论。
"""
import os, sys, json, html, argparse
from collections import OrderedDict

def esc(s):
    return html.escape(str(s), quote=False)


def section_of(idx, thresholds=(2, 21, 39, 59, 81)):
    names = ["引言", "4.1", "4.2", "4.3", "4.4", "4.5"]
    for i, t in enumerate(thresholds):
        if idx <= t:
            return names[i]
    return names[-1]


def build(data, out):
    issues = data["issues"]
    total = int(data.get("total_chars", 0))
    must = [i for i in issues if i["level"] == "必改"]
    must_score = round(sum(i["score"] for i in must), 2)
    rate = must_score / total * 10000 if total else 0
    n_rule = len([i for i in issues if i["engine"] == "规则引擎"])
    n_ai = len([i for i in issues if i["engine"] == "智能引擎"])
    n_rev = len([i for i in issues if i.get("fix") == "revise"])
    n_cmt = len([i for i in issues if i.get("fix") == "comment"])
    notes = data.get("data_check_notes", [])
    policy = data.get("policy_check_note", "")

    sections = OrderedDict()
    for it in issues:
        sections.setdefault(section_of(it["para"]), []).append(it)

    def fix_tag(it):
        if it.get("fix") == "revise":
            return '<span class="tag tag-rev">Word已修订</span>'
        if it.get("fix") == "comment":
            return '<span class="tag tag-cmt">批注</span>'
        return '<span class="tag tag-none">清单</span>'

    def card(it):
        eng_cls = "tag-rule" if it["engine"] == "规则引擎" else "tag-ai"
        lvl_cls = "tag-must" if it["level"] == "必改" else "tag-adv"
        sc = it["score"]
        score_html = ('<span class="score-warn">计错 %.1f</span>' % sc) if sc > 0 else '<span class="score-zero">计错 0</span>'
        return f'''<div class="issue" data-engine="{esc(it['engine'])}">
  <div class="issue-head">
    <span class="issue-id">{esc(it['id'])}</span>
    <span class="tag {eng_cls}">{esc(it['engine'])}</span>
    <span class="tag dim">{esc(it['dimension'])}</span>
    <span class="tag {lvl_cls}">{esc(it['level'])}</span>
    {fix_tag(it)}
    <span class="issue-stage">{esc(it['stage'])}环节</span>
    {score_html}
  </div>
  <div class="issue-row"><span class="lab">原文</span><blockquote>{esc(it['quote'])}</blockquote></div>
  <div class="issue-row"><span class="lab">问题</span><div class="val">{esc(it['issue'])}</div></div>
  <div class="issue-row"><span class="lab">建议</span><div class="val suggest">{esc(it['suggestion'])}</div></div>
  <div class="issue-foot"><span>依据：{esc(it['basis'])}</span></div>
</div>'''

    dim_map = OrderedDict()
    for it in must:
        dim_map.setdefault(it["dimension"], {"n": 0, "score": 0.0})
        dim_map[it["dimension"]]["n"] += 1
        dim_map[it["dimension"]]["score"] += it["score"]
    max_score = max((d["score"] for d in dim_map.values()), default=1)
    dim_rows = ""
    for dim, d in dim_map.items():
        pct = int(d["score"] / max_score * 100)
        dim_rows += f'<div class="dim-row"><div class="dim-name">{esc(dim)}</div><div class="dim-bar"><div class="dim-fill" style="width:{pct}%"></div></div><div class="dim-num">{d["n"]}处 / 计{d["score"]}</div></div>'

    fix_rows = ""
    remain = must_score
    for label, drop in data.get("fix_path", []):
        remain = round(remain - drop, 2)
        rr = round(remain / total * 10000, 2) if total else 0
        ok = "已达标" if rr <= 1 else "未达标"
        color = "#1E7A3C" if ok == "已达标" else "#C0392B"
        fix_rows += f'<tr><td>{esc(label)}</td><td class="c">-{drop}</td><td class="c">{remain}</td><td class="c">{rr:.2f}‱</td><td class="c" style="color:{color};font-weight:700">{ok}</td></tr>'

    data_check_html = "".join(f"<li>✓ {esc(n)}</li>" for n in notes)

    ai_must = [i for i in issues if i["engine"] == "智能引擎" and i["level"] == "必改"]
    ai_adv = [i for i in issues if i["engine"] == "智能引擎" and i["level"] == "建议"]
    sem_focus = OrderedDict()
    for it in ai_must:
        sem_focus.setdefault(it["dimension"], []).append(it["id"])
    sem_rows = "".join(f'<span class="sem-item"><b>{esc(k)}</b>{"、".join(esc(x) for x in v)}</span>' for k, v in sem_focus.items())

    section_blocks = ""
    for sec, items in sections.items():
        section_blocks += f'<div class="section"><h3>章节 {esc(sec)} <span class="sec-count">{len(items)} 条</span></h3>{"".join(card(i) for i in items)}</div>'

    judge = "超过 1/10000 合格线" if rate > 1 else "合格"
    judge_color = "#C0392B" if rate > 1 else "#1E7A3C"
    judge_icon = "&#9888;" if rate > 1 else "&#10003;"

    doc = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(data.get("title", "书稿"))} 审校报告</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Microsoft YaHei","PingFang SC","Segoe UI",Arial,sans-serif; background:#F4F3EE; color:#262626; line-height:1.7; }}
  .wrap {{ max-width:980px; margin:0 auto; padding:28px 20px 60px; }}
  .header {{ background:linear-gradient(135deg,#1F4E79,#3A6EA5); color:#fff; border-radius:14px; padding:26px 30px; margin-bottom:20px; }}
  .header h1 {{ font-size:22px; font-weight:700; }}
  .header .sub {{ margin-top:8px; font-size:13px; opacity:.92; }}
  .header .meta {{ margin-top:12px; display:flex; flex-wrap:wrap; gap:8px; }}
  .header .meta span {{ background:rgba(255,255,255,.16); padding:3px 12px; border-radius:20px; font-size:12px; }}
  .cards {{ display:flex; flex-wrap:wrap; gap:12px; margin-bottom:18px; }}
  .card {{ flex:1 1 150px; min-width:0; background:#fff; border:1px solid #E4E3DD; border-radius:12px; padding:14px 16px; }}
  .card .k {{ font-size:12px; color:#6B7280; }}
  .card .v {{ font-size:22px; font-weight:700; margin-top:4px; color:#1F4E79; }}
  .card .v.small {{ font-size:17px; }}
  .judge {{ background:#fff; border-left:6px solid {judge_color}; border-radius:10px; padding:16px 20px; margin-bottom:18px; }}
  .judge b {{ color:{judge_color}; font-size:15px; }}
  .judge p {{ margin-top:6px; font-size:13px; color:#555; }}
  .sem {{ background:linear-gradient(135deg,#F3EEFA,#EDE6F7); border:1px solid #D9C9EF; border-radius:12px; padding:18px 20px; margin-bottom:20px; }}
  .sem h3 {{ font-size:16px; color:#6B3FA0; margin-bottom:10px; }}
  .sem p {{ font-size:13px; color:#555; margin-bottom:10px; }}
  .sem-item {{ display:inline-block; background:#fff; border:1px solid #D9C9EF; border-radius:20px; padding:5px 14px; margin:0 8px 8px 0; font-size:13px; }}
  .sem-item b {{ color:#6B3FA0; margin-right:6px; }}
  .toolbar {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:16px; }}
  .btn {{ border:1px solid #B8C4D6; background:#fff; color:#333; padding:7px 16px; border-radius:8px; cursor:pointer; font-size:13px; font-family:inherit; }}
  .btn.active {{ background:#1F4E79; color:#fff; border-color:#1F4E79; }}
  .search {{ flex:1 1 220px; padding:7px 12px; border:1px solid #B8C4D6; border-radius:8px; font-size:13px; font-family:inherit; }}
  .section {{ margin-bottom:26px; }}
  .section h3 {{ font-size:17px; color:#1F4E79; margin-bottom:12px; border-left:4px solid #1F4E79; padding-left:10px; }}
  .sec-count {{ font-size:12px; color:#8A8F98; font-weight:400; }}
  .issue {{ background:#fff; border:1px solid #E4E3DD; border-radius:10px; padding:14px 16px; margin-bottom:12px; }}
  .issue-head {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:8px; }}
  .issue-id {{ font-weight:700; color:#1F4E79; font-size:14px; }}
  .tag {{ font-size:11px; padding:2px 10px; border-radius:20px; font-weight:600; }}
  .tag-rule {{ background:#EAF1FB; color:#1F4E79; }} .tag-ai {{ background:#F3EEFA; color:#6B3FA0; }}
  .tag.dim {{ background:#F0F0EE; color:#444; }}
  .tag-must {{ background:#FDE9E7; color:#C0392B; }} .tag-adv {{ background:#FFF7E6; color:#B9770E; }}
  .tag-rev {{ background:#E7F4EC; color:#1E7A3C; }} .tag-cmt {{ background:#E8F0FE; color:#1F4E79; }} .tag-none {{ background:#F0F0EE; color:#888; }}
  .issue-stage {{ font-size:12px; color:#6B7280; }}
  .score-warn {{ font-size:12px; color:#C0392B; font-weight:700; }} .score-zero {{ font-size:12px; color:#8A8F98; }}
  .issue-row {{ display:flex; gap:10px; margin-bottom:6px; font-size:13px; }}
  .lab {{ flex:0 0 36px; color:#8A8F98; font-size:12px; padding-top:2px; }}
  .issue-row blockquote {{ flex:1; background:#FAF9F6; border-left:3px solid #D8D4C8; padding:6px 10px; color:#444; margin:0; border-radius:0 6px 6px 0; }}
  .issue-row .val {{ flex:1; }} .issue-row .val.suggest {{ color:#1E7A3C; }}
  .issue-foot {{ font-size:12px; color:#8A8F98; margin-top:6px; }}
  .panel {{ background:#fff; border:1px solid #E4E3DD; border-radius:12px; padding:20px; margin-bottom:24px; }}
  .panel h3 {{ font-size:16px; color:#1F4E79; margin-bottom:14px; }}
  .dim-row {{ display:flex; align-items:center; gap:12px; margin-bottom:8px; }}
  .dim-name {{ flex:0 0 110px; font-size:13px; }}
  .dim-bar {{ flex:1; background:#F0F0EE; height:18px; border-radius:9px; overflow:hidden; }}
  .dim-fill {{ height:100%; background:linear-gradient(90deg,#3A6EA5,#7FA8D0); border-radius:9px; }}
  .dim-num {{ flex:0 0 90px; font-size:12px; color:#6B7280; text-align:right; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th,td {{ border:1px solid #D8DCE4; padding:8px 10px; text-align:left; }}
  th {{ background:#1F4E79; color:#fff; font-weight:600; }} td.c {{ text-align:center; }}
  tr:nth-child(even) td {{ background:#F7F9FC; }}
  ul.ok li {{ margin-bottom:6px; font-size:13px; color:#1E7A3C; }}
  .footer {{ text-align:center; color:#8A8F98; font-size:12px; margin-top:40px; }}
  @media (max-width:480px) {{ .header h1 {{ font-size:18px; }} .dim-name {{ flex-basis:84px; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <h1>{esc(data.get("title","书稿"))} 三审三校审校报告</h1>
    <div class="sub">出版社图书文稿 AI 三审三校辅助审校 · 规则层直接修订 + 语义层批注提升</div>
    <div class="meta">
      <span>审校对象：{esc(os.path.basename(data.get("source_docx","")))}</span>
      <span>方式：一次跑完 · 规则引擎 + 智能引擎</span>
      <span>意见总数：{len(issues)} 条</span>
      <span>Word 已直接修订 {n_rev} 处 · 批注 {n_cmt} 条</span>
    </div>
  </div>

  <div class="cards">
    <div class="card"><div class="k">全书总字数（近似）</div><div class="v">{total}</div></div>
    <div class="card"><div class="k">审校意见</div><div class="v">{len(issues)}</div></div>
    <div class="card"><div class="k">必改 / 建议</div><div class="v small">{len(must)} / {len(issues)-len(must)}</div></div>
    <div class="card"><div class="k">规则 / 语义</div><div class="v small">{n_rule} / {n_ai}</div></div>
    <div class="card"><div class="k">必改计错合计</div><div class="v small">{must_score}</div></div>
    <div class="card"><div class="k">编校差错率</div><div class="v small" style="color:{judge_color}">{rate:.2f}‱</div></div>
  </div>

  <div class="judge">
    <b>{judge_icon} 质量判定：差错率 {rate:.2f}/10000，{judge}</b>
    <p>依据《图书质量管理规定》第五条（不超过1/10000为合格）与第十七条（1‱~5‱须30天内收回改正重印，超过5‱全部收回）。计错按《图书编校质量差错率计算方法》；{esc(data.get("total_chars_note",""))}</p>
  </div>

  <div class="sem">
    <h3>内容质量提升重点（语义层审校）</h3>
    <p>在规则层之外强化了对语法准确性、用词规范与逻辑性的审校，共 {n_ai} 条语义意见（必改 {len(ai_must)}、建议 {len(ai_adv)}）。此类意见不直接改动正文，以批注形式落于对应段落，供编辑逐条采纳：</p>
    {sem_rows}
  </div>

  <div class="toolbar">
    <button class="btn active" data-f="all" onclick="filterAll(this)">全部</button>
    <button class="btn" data-f="规则引擎" onclick="filterEng(this,'规则引擎')">规则引擎</button>
    <button class="btn" data-f="智能引擎" onclick="filterEng(this,'智能引擎')">智能引擎</button>
    <input class="search" id="kw" placeholder="输入关键词筛选意见（如“标点”“重复”“病句”…）" oninput="filterKw()">
  </div>

  {section_blocks}

  <div class="panel"><h3>按维度统计（必改项计错分布）</h3>{dim_rows}</div>
  <div class="panel">
    <h3>逐项修正后差错率变化路径</h3>
    <table>
      <tr><th>修正动作</th><th class="c">消除计错值</th><th class="c">剩余计错值</th><th class="c">预计差错率</th><th class="c">是否达 1‱ 合格线</th></tr>
      {fix_rows}
    </table>
  </div>
  <div class="panel">
    <h3>数据一致性校验（内部交叉核对通过）</h3>
    <ul class="ok">{data_check_html}</ul>
    <p style="font-size:13px;color:#1E7A3C;margin-top:8px;">✓ {esc(policy)}</p>
  </div>

  <div class="footer">本报告由 AI 三审三校辅助审校生成 · 政治导向与重大事实须由责任编辑/总编辑终审裁定</div>
</div>
<script>
  var issues = document.querySelectorAll('.issue');
  var curEng = 'all';
  function render() {{
    var kw = (document.getElementById('kw').value || '').trim();
    issues.forEach(function(el) {{
      var okE = curEng === 'all' || el.getAttribute('data-engine') === curEng;
      var okK = !kw || el.textContent.indexOf(kw) !== -1;
      el.style.display = (okE && okK) ? '' : 'none';
    }});
  }}
  function filterAll(btn) {{
    curEng = 'all';
    document.querySelectorAll('.btn').forEach(function(b){{ b.classList.remove('active'); }});
    btn.classList.add('active'); render();
  }}
  function filterEng(btn, eng) {{
    curEng = eng;
    document.querySelectorAll('.btn').forEach(function(b){{ b.classList.remove('active'); }});
    btn.classList.add('active'); render();
  }}
  function filterKw() {{ render(); }}
</script>
</body>
</html>'''
    with open(out, "w", encoding="utf-8") as f:
        f.write(doc)
    print("HTML 已生成: %s | %d bytes" % (out, os.path.getsize(out)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issues", required=True)
    ap.add_argument("--output", default=None)
    args = ap.parse_args()
    with open(args.issues, encoding="utf-8") as f:
        data = json.load(f)
    if args.output:
        out = args.output
    else:
        out = os.path.join(data.get("output_dir", "."),
                           os.path.splitext(os.path.basename(data.get("title", "书稿")))[0] + "_审校报告.html")
    build(data, out)


if __name__ == "__main__":
    main()
