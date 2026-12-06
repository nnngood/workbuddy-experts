# dashboard-builder 数据看板搭建 · 上架材料包

## 1. 上传包说明

- **上传文件名**：`dashboard-builder.zip`
- **暂存区路径**：`/Users/liuchengshuai/WorkBuddy/技能/dashboard-builder 数据看板搭建/dashboard-builder.zip`
- **包内结构树**（内容在压缩包根目录，无目录条目）：

```
dashboard-builder.zip
├── SKILL.md                      # 技能正文（含 7 项 frontmatter）
├── scripts/
│   └── board.py                  # 看板结构方案生成器（纯标准库、离线）
├── test-samples/
│   ├── make_samples.py           # 造样本看板需求
│   ├── run_tests.py              # 离线回归测试（25 条断言）
│   └── cases.json                # 截图用例配置
└── README-SUBMIT.md              # 本文件
```

- **已排除项**：`assets/`（封面 `cover.png` 与 3 张效果截图 `screenshot-*.png`）不进上传包，仅在会话内展示；`__pycache__/`、`*.pyc`、`.DS_Store` 由打包脚本自动清理。

## 2. frontmatter 7 字段表

| 字段 | 值 |
|---|---|
| `name` | dashboard-builder |
| `version` | 1.0.0 |
| `display_name` | 数据看板搭建 |
| `display_name_en` | Dashboard Builder |
| `description_zh` | 数据看板方法论助手：按业务场景（销售、流量、财务、运营、项目）给北极星指标、一级指标、维度、布局分区与指标到图表的选型映射，附四条布局铁律与反模式自查。 |
| `description_en` | Dashboard planning methodology assistant. Detects the business scenario (sales, traffic, finance, operations, project) and provides a single north-star metric, five KPIs, dimensions, layout zones and a metric-to-chart mapping, plus four layout rules and an anti-pattern checklist. |
| `description` | 用户要规划或搭建数据看板/dashboard、确定放哪些指标、怎么分区布局、每个指标用什么图表，或想检查现有看板是否指标堆砌时使用；覆盖销售、流量、财务、运营、项目五类场景。 |

**平台表单另需填写项**：

- 分类：数据分析 / 效率助手
- 标签：`数据看板`、`BI`、`指标体系`
- 运行依赖：无（技能运行时仅依赖 Python 标准库；封面/截图所用的 Pillow 仅用于上架素材生成，不属于技能运行依赖）
- 是否联网：完全离线
- 定价：免费
- 适用人群：数据分析师 / 运营 / 中后台产品经理 / 需要搭看板但不知从何下手的业务同学

## 3. 介绍文案

**一句话版（≤60 字）**：数据看板搭建——按业务场景定北极星与 5 个一级指标，给布局分区与图表映射，四条铁律拦住指标堆砌。

**标准版（约 150 字）**：数据看板搭建把看板需求判成销售、流量、财务、运营、项目五类场景，每类给唯一北极星指标、五个一级指标、业务维度、五区布局（KPI 卡/趋势/构成/场景区/明细表）与逐区图表映射（折线、堆叠条形、漏斗、子弹图、瀑布图、甘特图等）。核心方法论：北极星唯一、KPI 卡不超 5 张、每图必带对比基准、口径先行、一屏一主题。配套 `board.py` 纯标准库离线可用，输入一句话需求输出完整结构方案，`--json` 可接流水线。不输出代码与页面，只到结构方案层。

**详细版**：一个面向数据看板规划阶段的方法论技能。四块能力——场景识别与指标分层（五场景 × 北极星/一级指标/维度）、布局分区方案（五区标准顺序）、指标到图表选型映射（每场景四条映射，与数据可视化规范同源）、看板反模式自查（指标堆砌、缺基准、口径不一致、无同期群等）。配套 `scripts/board.py` 是纯标准库、离线可用的结构方案生成器：`--scenario` 显式覆盖，`--json` 接入自动化流水线。整套技能零运行时依赖，内置 25 条离线回归断言。明确边界：不输出代码与页面、不替用户定口径、不承诺数据准确性。

**英文版**: A dashboard planning methodology skill. It detects the business scenario (sales, traffic, finance, operations, project) and returns a single north-star metric, five KPIs, business dimensions, a five-zone layout (KPI cards, trend, composition, scenario-specific, detail table) and a metric-to-chart mapping (line, stacked bar, funnel, bullet, waterfall, Gantt). Ships an offline, stdlib-only `board.py` with a `--scenario` override and `--json` mode. Produces structure plans, not code or pages. Zero runtime dependencies, 25 offline regression assertions.

## 4. 效果截图说明

截图均由 `make_screenshots.py` 对 `scripts/board.py` 的**真实运行输出**渲染（图上每一行来自实跑结果，非手写文案）：

- `screenshot-1-sales.png`：输入「各区域销售业绩看板」，判定为销售场景，北极星 GMV，五张 KPI 卡与子弹图达成展示。
- `screenshot-2-traffic.png`：输入「App 访问流量与转化漏斗」，判定为流量场景，含漏斗口径一致性避坑。
- `screenshot-3-finance.png`：输入「部门成本费用利润看板」，判定为财务场景，含瀑布图现金流与「口径与财报一致」铁律。

封面图 `cover.png`（1280×720）由 `make_cover.py` 生成，含三张卡片：五类场景 / 指标分层 / 四条铁律。

## 5. 使用示例

```bash
# 直接给需求
python3 scripts/board.py "各区域销售业绩看板"

# 显式指定场景
python3 scripts/board.py --scenario finance "部门费用看板"

# 机器可读输出
python3 scripts/board.py --json "App 访问流量与转化漏斗"

# 跑回归测试
python3 test-samples/run_tests.py
```

## 6. 安全声明（逐条列明不做什么）

- 不输出代码与页面：产出结构方案，落地交给 BI 工具或开发。
- 不替用户定指标口径：口径由业务确认，本技能只给分层框架与示例。
- 不承诺数据准确性：数据质量取决于源系统，接入前先做数据校验。
- 不做单张图表的绘制细节：图表绘制规范由数据可视化方法论承接。
- 不承诺看板效果：方法论提升下限，决策价值须以真实使用验证。
- 场景判定是确定性关键词规则的启发式产物，一句话可含多重意图，执行时结合上下文复核。

## 7. 实测记录

- **环境**：macOS (darwin)，Python 3.13.12（WorkBuddy 托管运行时），Pillow 12.3.0（仅上架素材用）。
- **回归测试**：`python3 test-samples/run_tests.py` → **25/25 通过**，退出码 0（托管 Python 与系统 /usr/bin/python3 双跑均过）。

| 断言分组 | 条数 | 结果 |
|---|---|---|
| 五类场景判定 | 5 | 通过 |
| 等价性与边界（大写归一 / 无场景词 / None） | 3 | 通过 |
| 输出契约（KPI/分区/映射/维度/避坑/北极星/铁律） | 7 | 通过 |
| 关键结论抽检（GMV/瀑布图/燃尽甘特/漏斗/基准铁律） | 5 | 通过 |
| build_plan 契约（键齐全/场景恒五/自动识别/显式覆盖/KPI 恒 5） | 5 | 通过 |

**开发中发现并修复的问题（如实记录）**：

1. 脚手架生成的 `SKILL.md` frontmatter 对 3 个 description 字段包了双引号；`pack_skill.sh` 的 YAML 风险校验会拒收 → 落盘后直接生成无引号版本。
2. 自查发现 `render()` 里 `enumerate(zones)` 漏写起始序号 1，分区编号会从 0 开始 → 修复为 `enumerate(zones, 1)`。教训：带序号的输出必须肉眼核对首行编号，不能只看「不报错」。
3. 场景词表沿用本会话撞库纪律：特异指标词优先、避免跨场景误命中（如「成交转化率」按 sales 场景优先），测试用例「各区域销售业绩看板」等预先验证无跨类误命中，本期零返工。

## 8. 审核常见问题应答口径

- **Q：它能直接生成看板页面或代码吗？** A：不能也不打算。它输出结构方案（指标分层、分区、图表映射），落地交给 BI 工具或开发；这条边界写进了 SKILL.md。
- **Q：技能是否联网 / 读用户数据？** A：完全离线；`board.py` 只处理传入的需求文本，不读工作区文件、不联网、不接触任何业务数据。
- **Q：五类场景外的需求怎么办？** A：回退到最通用的运营场景模板并给出绘制提示；模型会结合上下文按五场景方法推导。
- **Q：为什么强调每图必带基准？** A：没有目标线、同比或行业值的图只是数字陈列，读者无法判断「好不好」——这是看板与报表的核心区别。

## 9. 提交材料清单

- [x] `dashboard-builder.zip`（内容在根目录、无目录条目、非 ASCII 路径 0 处）
- [x] `SKILL.md`（7 项 frontmatter 齐全，无引号、无 ASCII 冒号+空格）
- [x] `scripts/board.py`（纯标准库、离线）
- [x] `test-samples/`（make_samples.py / run_tests.py / cases.json，25/25 通过）
- [x] 封面 `cover.png` + 3 张真实运行截图
- [x] `README-SUBMIT.md`（本文件，十一节齐全）

## 10. 上架后维护建议

- **版本路线**：v1.0.0 覆盖五场景结构方案 + 四条铁律。后续可加：更多场景（客服、供应链、内容）、移动端看板布局变体、现有看板诊断模式（输入已有指标清单做取舍建议）。
- **要盯的变化源**：主流 BI 工具的组件形态演进、平台 frontmatter 校验规则更新（尤其 `description_en` 长度与 YAML 写法）。
- **回归纪律**：改 `board.py` 的 SCENARIO_KEYWORDS / SCENARIOS 后必须重跑 `run_tests.py`；新增场景要补齐北极星/KPI/维度/分区/映射/避坑并同步五场景契约循环。

## 11. 边界声明

本技能产出可安装的技能包与上架材料，不代替平台审核，上传动作由用户本人完成。技能内的场景判定与结构方案是**确定性关键词规则**的启发式产物，一句话可含多重意图，模型执行时应结合上下文复核；指标口径由业务方确认，数据准确性取决于源系统。涉及经营决策时，严格遵守「看板给证据、决策归业务」的纪律。
