# GitHub 智能体技能生态盘点（2026-12-06）

> 用途：当本机技能库覆盖不了某任务时，按本文件的「外部候选清单」定向检索，
> 而不是漫无目的地全网搜。本文件只记录**方向与入口**，安装任何外部技能前仍须遵守两条铁律：
> **免费优先**、**先验证再安装**（逐字读 SKILL.md、确认无付费/外链依赖、确认来源可信）。
> v3.0 起本调度器**只调度技能、不调度专家**，外检的目的也是补技能，不是找专家。

---

## 一、本机能力盘点基线

| 层 | 数量 | 说明 |
|---|---|---|
| 用户级技能 | 98 | `~/.workbuddy/skills/`，含 CloudBase 全家桶、微信小程序、文档写作等 |
| 插件级技能 | 254 去重 | `~/.workbuddy/plugins/cache/` |
| 内置级技能 | 4 独有（69 原始，其余被上层同名去重） | 随 WorkBuddy 版本安装，路径含 `versions/<ver>/` |
| **技能合计** | **356 去重** | `data/skill_index.json`（v3.0 实测：用户 98 / 插件 254 / 内置独有 4） |

> v3.0 移除专家索引与专家调度：agent 型专家无法调用其他专家，这条路已彻底关闭。

---

## 二、本机已覆盖的能力（不必外检）

- 文档：docx / pptx / xlsx / pdf / 思维导图 / 智能页面 / 排版美化
- 开发：Web 前端 / 微信小程序（含 30+ 专项排障技能）/ CloudBase 全栈 / 云函数
- 研究：多引擎搜索 / 公众号检索 / ArXiv / 深度研究报告
- 金融：行情数据 / 条件选股 / 回测 / BP 评审 / 创业评估
- 质检：verify-before-claim / verification-before-completion / webapp-testing / discernment-nudge
- 运营：专家包管理 / 技能创建 / 自改进 / 项目交接

---

## 三、本机相对薄弱、值得从 GitHub 补的方向

按「与当前用户业务相关度 × 本机缺口」排序（业务领域在运行时从画像卡 `domain_context` 读取，本文件不写死）。2026-12-06 二次检索到 HotSkills 每日榜（hotskillsdev/awesome-agent-skills，追踪 4.9k 技能仓库，按真实增长排名），以下为当期新星方向：

| 当期新星（2026-12-04 榜） | stars / 7日增长 | 补什么 |
|---|---|---|
| `DeadInternetStudios/100x-engineer-skill` | 4k / +634% | 把提示词转成形式化验证的生产级代码 |
| `erkamyaman/unslop-anything` | 2.7k / +481% | 识别并修复 AI 味/模板感的 UI/UX |
| `xikhar/papercraft` | 2.8k / +202% | 游戏、互动场景、动画、视频生成 |
| `dickwu/apple-design-skill` | 5.3k / +35% | 按 Apple HIG 审查改进 iOS/macOS UI |
| `elementalsouls/Claude-BugHunter` | 34.5k / +35% | 85 个 bug  hunting 技能 + 16 命令 |

高星常青仓库（仅登记，安装前仍需过准入检查）：`mattpocock/skills` (338k)、`obra/superpowers` (332k，TDD 开发方法论)、`affaan-m/ECC` (182k，28 agents + 119 skills)、`anthropics/skills` (官方)、`pbakaus/impeccable` (27.6k，前端设计)。

按与用户业务相关度排序的本机缺口：

| 优先级 | 方向 | 代表仓库（ stars 为 2026-12-06 检索值） | 补什么 |
|---|---|---|---|
| P0 | 电商/短视频运营 | `feichanggege/ecommerce-visual-copywriting-skill` (1.6k) | 商品图文案 SOP、A+/PDP、本地化 |
| P0 | SEO / GEO | `Illyism/seo-skills` (2.3k) | 技术 SEO、Ahrefs/DataForSEO、外链、GEO |
| P1 | 产品工程 | `Trystan-SA/product-engineer-skills` (2.1k) | 点击路径计数、UX 预算测试、A/B 实验 |
| P1 | 设计系统 | `bergside/awesome-design-skills` (3.9k) | 67 个 DESIGN.md/SKILL.md 设计技能 |
| P1 | 研究工作流 | `WenyuChiou/ai-research-skills` (723) | 文献综述、研究设计、跨代理委派 |
| P2 | 技能生态总索引 | `VoltAgent/awesome-agent-skills` (37.8k)、`seb1n/awesome-ai-agent-skills` (268) | 1000+ 技能目录，按需检索 |
| P2 | 技能自我进化 | `Tencent/SkillHone` (203) | 持久决策历史驱动的整技能优化 |
| P2 | 技能校验 | `agent-sh/agnix` (512)、`skillland-io/skills` (161) | SKILL.md 静态检查/修复 |
| P3 | 3D 打印 | `arpitg1304/robotics-agent-skills` (443)、`heyixuan2/bambu-studio-ai` (304) | 与车姑姑业务无关，仅记录 |

---

## 四、使用外部技能的准入检查（安装前必过）

1. **免费确认**：仓库 README 与 SKILL.md 均不得要求付费 API Key / 订阅 / 内购；
   若依赖外部 API，必须确认有免费额度且用户同意。
2. **逐字核验**：至少读 SKILL.md 全文 + 入口脚本头部，确认无隐藏下载/外传/执行任意代码。
3. **重复性检查**：先跑 `scan_skills.py --query "<候选技能名>"`，本机已有同名/同能力就不装。
4. **来源可信**：优先官方组织（Tencent / Anthropic）或高星且近期活跃仓库。
5. **安装后重建索引**：装完必须重跑 `scan_skills.py`，让新技能进入打分池，否则等于没装。
6. **实测验证**：用真实任务跑一次 `dispatch.py`，确认新技能能进主选档（≥55）再正式采用。

---

## 五、检索入口速查

```bash
# 通过 GitHub 连接器搜索（MCP 工具 search_repositories）
# query 示例：
#   "agent skills SKILL.md claude"
#   "awesome claude skills collection"
#   "ecommerce SKILL.md agent"
#
# 本机检索对照（安装前必做）
python scripts/scan_skills.py --query "<候选能力词>" --top 10
```

**v4.0：先用领域择优脚本生成"定向"外检词，不要把上表所有方向倒出来**：

```bash
python scripts/domain_skill_discovery.py --domain "<领域>" --task "<任务>" --forms "<形态>"
# 它只在领域命中标签时给对应方向（最多 4 条）；本机对口可用时直接给候选，不外检。
```

---

## 六、历史教训（不要重犯）

- 2026-11-28 曾装 `investment-value-assessment`，套 20 条负面清单误判用户的项目，
  用户明确指出「连小程序功能都没搞懂」，已弃用并备份到 `_backup_investment-value-assessment_20261128`。
  **教训**：外部技能「看起来专业」不等于懂用户业务，安装后必须用真实任务验证，
  一旦误导决策或产出不可信，立即弃用并从组合库移除；该技能已列入 `DEPRECATED_SKILLS` 永不重推。
- 用户已明确弃用的技能/专家，不得因为匹配分高就重新推荐。这类偏好记入 `usage_stats.json` 的 notes。
