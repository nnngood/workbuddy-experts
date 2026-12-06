---
name: publisher-proofreading
display_name: "书稿审校助手"
display_name_en: "Publisher Proofreading"
description_zh: '出版社图书文稿"三审三校"审校助手。一次跑完产出三份交付物：审校批注版 Word、审校意见 Excel、HTML 审校报告，覆盖规则与语义双引擎，按国标计算差错率。'
description_en: "Publisher manuscript 'three-review three-proofread' proofreading assistant. Produces three deliverables in one run—annotated Word, issues Excel, HTML report—covering rule and semantic engines with error-rate scoring per national standards."
description: '出版社图书文稿"三审三校"审校。当用户要求对图书书稿、文稿、章节初稿做三审三校/审校/校审/校对/提审校意见/检查错别字标点/审语义病句、或上传 .docx 书稿要求给出全部审校意见时使用。一次跑完产出三份交付物：① 审校批注版 Word（规则层问题用修订模式 track changes 直接改正文，语义/结构问题以批注呈现）② 审校意见 Excel（意见总表/差错率统计/三审三校台账）③ HTML 审校报告。覆盖规则引擎（错别字/标点/数字/英文大小写/中英文字符/异形词/术语统一/图序图文）与智能引擎（语法/用词/逻辑/一致性/表述风格）双通道，按《图书质量管理规定》与《图书编校质量差错率计算方法》计算差错率并给出修正路径。'
author: "同辉顾问"
version: "0.0.2"
---

# 出版社图书文稿三审三校审校

对一份书稿（.docx）一次跑完，输出三份交付物，覆盖规则层与语义层全部问题，并按国标口径计算差错率。

## 交付物（每次必产出三份）

| 文件 | 内容 |
| --- | --- |
| `{书名}_审校批注版.docx` | 规则层问题用 Word 修订模式（track changes）直接改正文；语义/结构问题以批注呈现 |
| `{书名}_审校意见.xlsx` | 3 sheet：意见总表 / 差错率统计 / 三审三校台账 |
| `{书名}_审校报告.html` | 可视化报告，可筛选，含质量判定与修正路径 |

## 工作流程（严格按序）

### 第 1 步：读取并提取书稿
用 `scripts/extract_manuscript.py` 提取带段落索引的全文：
```bash
python <skill>/scripts/extract_manuscript.py <书稿.docx> --out manuscript.txt
```
通读全文，记住段落的索引（ISSUES 的 `para` 用此索引，0 起）。正文总字数按正文字符数近似并记录口径。

### 第 2 步：规则引擎检查（确定性）
先读 `references/rules.md` 与 `references/standards.md`，按 7 类规则逐段排查：错别字、标点符号、数字用法、英文大小写、中英文字符/混排、异形词、术语与专名统一、结构与体例（重复段/图序/图文不符）。
- 可确定性修正的（错别字、标点、大小写、中英文空格）→ `fix=revise`，给出精确 `old`/`new`。
- 需人工判断的（重复段删除、图序、术语统一）→ `fix=comment`。

### 第 3 步：智能引擎语义检查（内容质量提升）
先读 `references/semantic.md`。逐段做语义审校，目标是提升书稿内容质量，不止查规则错误：
- 语法准确性（病句/成分残缺/搭配/关联词/赘余）→ 必改，计 2
- 用词规范（书面语/量词/同词重复）→ 必改或建议
- 逻辑性（歧义/指代/论证完整性）→ 必改或建议
- 前后一致性、表述风格（模板化/句式单调）
语义意见全部 `fix=comment`，suggestion 必须给出**改写后的完整句子**。

### 第 4 步：数据一致性与政治导向
- 数据一致性：汇总=分项之和、百分比可复算、条数=基数×期数等，交叉核对，把通过项写入 `data_check_notes`。
- 政治导向：扫描涉政、导向、敏感表述；无问题写入 `policy_check_note`，有问题标记需终审。

### 第 5 步：定级、计错与修正路径
- 每条意见定 `level`（必改/建议）、`stage`（初审/复审/终审/一校/二校/三校，分配见 `references/output-spec.md`）。
- 计错值按 `references/error-rate.md`：错别字 1、语法/逻辑/知识 2、整段重复 4、标点 0.1、图序 0.1、图文不符 2。
- 计算差错率 = 必改计错合计 ÷ 总字数 × 10000；生成 `fix_path`（按计错值从大到小的修正动作序列，直到归零或达标）。

### 第 6 步：生成三份交付物
把所有意见整理为 ISSUES JSON（字段与示例见 `references/output-spec.md`），依次运行：
```bash
python <skill>/scripts/generate_word.py  --issues issues.json
python <skill>/scripts/generate_excel.py --issues issues.json
python <skill>/scripts/generate_html.py  --issues issues.json
```
JSON 中 `output_dir` 指定输出目录；`title` 用于命名（如“第四章_豆包工作+Excel数据处理”）。

### 第 7 步：验证与交付
```bash
python <skill>/scripts/verify_outputs.py --issues issues.json
```
校验 Word 修订数=revise 数、批注数=comment 数、Excel 意见行数、HTML 关键内容。通过后用 `present_files` 交付三份文件，说明差错率、质量判定与优先修正项。

## 关键约定（务必遵守）
- **规则层直接在 Word 改正文（修订模式），语义层只批注**——用户要求"标点/错别字/英文大小写/中英文字符直接用修订模式改掉"。
- **英文单词首字母大写、其余小写**（`skill`→`Skill`）；**英文缩写统一全大写**（CLI/API/HTML）。
- **中英文之间空一个半角空格**（`对 Excel 进行`）；文件名/代码/URL/版本号不空格。
- 同一段落多条修订的 `old` 若重叠，合并为一条大范围修订，被覆盖的条目 `fix=none` 仅在清单记录（避免 w:del/ins 互相破坏）。
- 每条语义意见的 `suggestion` 必须可执行（给改后完整句），禁止只写"表达不佳"。
- 报告必须注明字数口径（正文字符数近似，正式质检以版面字数为准）与计错依据。

## 规范库导航（按需读取）
- `references/standards.md`：现行标准与法规版本（GB/T 7714-2025、GB/T 15834-2011、GB/T 15835-2011 等）与检查要点
- `references/rules.md`：规则引擎 7+1 类检查清单（检查点/典型错误/修正原则/计错）
- `references/semantic.md`：智能引擎语义审校 5 维（语法/用词/逻辑/一致性/风格）与输出纪律
- `references/error-rate.md`：总字数口径、逐类计错值表、质量判定分级、修正路径示例
- `references/output-spec.md`：ISSUES JSON schema、字段约定、三审三校责任环节分配、三份交付物规格

## 技能创建者

技能创建者：同辉顾问，一家AI原生咨询服务机构，以"研究—培训—咨询"闭环的业务能力与服务体系，为企事业单位提供专业的AI转型落地服务。
