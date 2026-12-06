---
加载条件: "需要判断「该加载哪一份」时（phase 3 选读之前 / phase 9 交付之前）——先看体量列估算 token 成本，再决定读哪份"
核心主题: "references 索引：每份的加载条件 + 命中标签 + 体量列（N 行 / ~M 词）"
命中标签: [索引, 路由, 体量估算]
不回答: "本文件只做索引与体量对照，具体规则一律去对应分册（每份的「加载条件」写在各自 frontmatter 里）"
---

# references 索引（先读这页，再决定读哪份）

**用法**：按「取决于当前阶段」找到对应行 → 对照体量列估算成本 → 只读需要的那份，**不为单一意图加载无关分册**。

| 当你需要 | 读哪份 | 体量 |
|---|---|---|
| 判断加载哪一份（体量 / token 估算） | [`README.md`] | 28 行 / ~400 词 |
| 把用户口语 Query 变成检索就绪查询集、判定先搜什么 | [`retrieval-playbook.md`] | 153 行 / ~1900 词 |
| 判定用什么后端搜：无向量后端 / 多库 / 副本去重 / 文件数 >50 | [`retrieval-backends.md`] | 91 行 / ~1300 词 |
| 本地缺口需联网补证、或主题涉外部变化时 | [`external-search.md`] | 61 行 / ~900 词 |
| phase 9 整理交付：来源标注 / 证据表 / 条件块清理 / 冲突处理 | [`delivery.md`] | 206 行 / ~2000 词 |
| phase 0 提炼画像先验、或用户提到「上次 / 之前」要翻历史对话 | [`user-context.md`] | 66 行 / ~1000 词 |
| phase 10 写学习条目、或要确认闭环有没有真的执行 | [`learnings-loop.md`] | 74 行 / ~950 词 |
| 用户要归档/沉淀/入库/写经验 Wiki/建专题索引（phase 10.5） | [`knowledge-sedimentation.md`] | 77 行 / ~1300 词 |
| 遇到症状要排障、要查为什么这次不准 | [`faq.md`] | 64 行 / ~1000 词 |

> **phase 10.5 说明**：`knowledge-sedimentation.md` 是「知识沉淀 / 双端归档」的轻量 SOP，只在用户要求归档 / 沉淀时加载；它引用本目录外的工作区日志与 Obsidian 知识库，但**不写死**任何一次性 nodeId 或个人路径。

> **不在本目录的两类东西**：
> - `state/learnings.md` —— **运行态产物**（已挪出 `references/`），写入规则见 [`learnings-loop.md`]；
> - `assets/report-template.{md,html}` —— 模板，phase 9 由 `init_report.py` 复制后填坑，见 [`delivery.md`]。

> 体量列是 agent 估算加载成本的唯一依据，**改完分册必须同步这张表**（`sd_cli validate` 第 10 项机器查漂移，±5 行内才算一致）。
