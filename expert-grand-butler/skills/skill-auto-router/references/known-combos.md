# 预置推荐组合（本机实存版 · 2026-12-06 重建）

> **重建说明**：此前该文件列出了约 40 个技能名，逐条与本机索引核对后发现**几乎全部不存在**
> （如 `formal-doc-dual-delivery`、`office-preview-qc`、`deai-promax` 等来自另一台机器的旧库）。
> 大掌柜按它推荐会调出「幽灵技能」。本版已全部替换为**本机 `data/skill_index.json` 中实存的技能名**，
> 每行都经过可用性校验。今后每次升级，都必须跑一次校验：
>
> ```bash
> python scripts/verify_combos.py
> ```
>
> 该脚本只校验**本文件自身**是否自洽，发现幽灵技能直接报错。
> **边界**：本机索引零命中 ≠ 幽灵，只说明"我这儿没记录"。
> 用户提供的归档/点名成员按"用户已验证"处理，不得用本脚本的结果去否定或推翻。

---

## 使用纪律

1. **本文件是兜底参考，不是圣经**：优先跑 `match_skills.py` / `dispatch.py` 实测打分；
   只有在匹配结果离散、拿不准时才用这里的组合兜底。
   **本调度只含技能，不含专家**——agent 型专家无法调用其他专家，专业判断也用技能链完成。
2. **带 `(?)` 的环节有明确触发条件才纳入**，不要无脑全上。
3. **同能力只留一个**：这是**同一阶段内**去重，不是删阶段（详见 `matching-rules.md` 第四节）。
4. **四阶段必须覆盖**：调研 → 生产 → 加工 → 质检，一个技能可覆盖多阶段；
   **覆盖优先于数量上限**——"≤ 6 个"是同阶段去重的上限，必要时可超过 6 个，
   绝不出现只有"生产→质检"两节点却声称完成四阶段的情况。
5. **质检不许跳**：任何交付链的最后一环必须是真实质检技能。
6. **用户指令优先**：用户指定了既有链路或输出形态时，直接沿用/严格照办，不用本文件重排。

---

## 高频任务组合

### 1. 正式文档 / 方案报告（Word）
```text
workbuddy-docx                    主力：专业 Word 创作与美化
  → tdoc-orchestrator (?)         需要按写作/美化/转换三阶段编排时
  → publisher-proofreading (?)    出版社级三审三校场景
  → verify-before-claim           交付前落地校验（必过）
```
适用：项目建议书、可研报告、白皮书、制度文件。
注意：形态判定为 `word`；不要再把 PPT 硬塞进同一条链，PPT 走第 2 条。

### 2. 演示文稿 / 汇报（PPT）
```text
workbuddy-pptx                    主力：从主题/大纲/材料生成 .pptx
  → design-router (?)             需要先判定设计风格路线时
  → visual-taste (?)              用户说「做得好看点」时必上
  → verify-before-claim           交付前校验
```

### 3. 行业研究 / 深度调研
```text
deep-research-pro                 主力：查找→判断→交付的检索闭环
  → wechat-article-search (?)     需要公众号高质量信源时
  → tavily-search (?)             需要英文/全球信源时
  → report-composer               汇总成报告产物（md/html/docx）
  → verify-before-claim           事实与链接核验
```
适用：行业报告、竞品分析、政策梳理、市场调研。

### 4. 数据分析 / 报表
```text
data-query                        主力：对 CSV/JSON/Excel 直接跑 SQL
  → workbuddy-sheetagent (?)      需要读取或编辑现有 xlsx 时
  → intelligent-kanban (?)        需要交互式看板时
  → report-composer               产出报告形态
  → verify-before-claim           口径与数字核验
```

### 5. 微信小程序开发
```text
miniprogram-development           主力：开发/调试/预览/测试/发布全流程
  → wechat-mp-change-acceptance   改动后逐条验证真的改对了
  → wechat-mp-full-audit (?)      上线前四维全量体检
  → wechat-mp-release-rollout (?) 提审与发版阶段
```
任务含「团队协作/从0到1」时：用 `miniprogram-dev-pipeline` 做阶段拆解，全程技能链，不派专家。

### 6. Web 应用 / 站点
```text
web-development                   主力：前端工程规范
  → ui-design-guide (?)           需要视觉方向时
  → webapp-testing                浏览器实测（质检）
  → verify-before-claim           交付前落地校验
```

### 7. 小程序/网页上线前体检
```text
wechat-mp-full-audit              主力：安全/Bug/功能/速度四维
  → wechat-mp-change-acceptance   改动后销项验证
  → verify-before-claim           结论落地校验
```

### 8. 学术论文 / 科研写作
```text
academic-paper-writing            主力：十维深挖→调研→大纲→成稿→质量门禁
  → sci-paper-writing (?)         SCI 投稿场景改用这一支
  → publisher-proofreading (?)   书稿/论文审校
  → verify-before-claim           引用与事实核验
```

### 9. 技术图书 / 长文写作
```text
tech-book-writing                 主力：技术书一站式写作
  → book-cover-design (?)         需要封面时
  → content-distiller (?)         需要从笔记/课程蒸馏成书时
  → publisher-proofreading        三审三校（必过）
```

### 10. 商业计划 / 融资评估
```text
master-bp-review                  主力：投资人视角审 BP
  → startup-idea-evaluator (?)    早期项目/创意评估
  → workbuddy-finance-skill (?)   涉及行情/财报/估值数据时
  → discernment-nudge             结论前核查三问（必过）
```
**注意**：若用户已明确弃用某个评估技能，以记忆库为准，不要硬派。

### 11. 技能运营 / 新建技能
```text
skill-creator                     主力：新建或改造技能
  → self-improving-agent (?)      需要沉淀经验规则时
  → verify-before-claim           校验落地核验
```
（如需创建/打包专家包，那是 `expert-manager` 的职责，属于"造专家"而非"调度专家"，不在本链路内。）

### 12. 图片 / 视觉资产
```text
miora-image-generation            主力：静态图片生成（含 prompt/尺寸/一致性）
  → design-master (?)             需要先诊断视觉问题时
  → buddy-image-processing (?)    需要去水印/增强/修复时
  → visual-taste                  审美质检（必过）
```

### 13. 视频 / 动态内容
```text
miora-video-generation            主力：镜头、运动、时长、一致性
  → design-router (?)             需要先定风格时
  → visual-taste                  成片质检
```

### 14. 思维导图
```text
tencent-xmind                     主力：创建/编辑/读取 .xmind
  → verify-before-claim           文件可打开性校验
```

---

## 专业判断类任务怎么走（v3.0：纯技能）

agent 型专家无法调用其他专家，专业判断类任务也**用技能链完成**，不"找专家来判"：

| 任务特征 | 技能链（调研 → 生产 → 质检） |
|---|---|
| 团队协作 / 从0到1交付 | `miniprogram-dev-pipeline` 拆解 → 开发技能 → `wechat-mp-change-acceptance` 验收 |
| 值不值 / 该不该 / 融资评估 | `deep-research-pro` 调研 → `workbuddy-finance-skill` / `master-bp-review` 分析 → `discernment-nudge` 核查 |
| 深度研究 | `deep-research-pro` → `report-composer` → `verify-before-claim`（第 3 条） |
| 明确出件（Word/PPT/表格） | 直接走第 1 / 2 / 4 条 |

**形态判定提醒**：判断类任务形态判 `research`，不判 `html`——判错会让建站技能靠形态词虚高挤掉对口技能。
**绝不硬凑**：技能匹配分过低时不硬塞，用最接近的承担并内部标注缺口。

---

## 如何喂养统计组合库

每次任务收尾执行（`skills` 按实际调用顺序）：

```bash
python scripts/record_usage.py --task-type "任务类型" \
  --forms word,ppt --skills "技能A,技能B,技能C" --success true
```

同一任务类型相同链条重复 2 次会自动晋级到 `data/combo_library.md` 的「预置组合」。
查看统计：`python scripts/record_usage.py --stats`
