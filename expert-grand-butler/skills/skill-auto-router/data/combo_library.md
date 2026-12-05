# 技能调用记忆库（自动生成）

> 更新时间：2026-11-28 19:18:35　|　累计 7 次任务记录　|　9 个技能被调用过　|　7 个任务类型

## 一、预置组合（已晋级，同类任务可走快速通道）

_暂无。同一任务类型的调用链重复达到阈值后会自动出现在这里。_

## 二、试用中的组合（次数未达晋级阈值）

- [商业融资咨询 ×1] general-purpose → verify-before-claim
- [文档梳理与质检 ×1] doc-coauthoring → webapp-testing → discernment-nudge
- [代码审计与价值评估 ×1] general-purpose → investment-value-assessment → discernment-nudge
- [价值发现与商业化 ×1] general-purpose
- [技能选型 ×1] general-purpose
- [项目评估 ×1] general-purpose → startup-idea-evaluator → discernment-nudge
- [正式方案类文档 ×1] workbuddy-docx → visual-taste

## 三、高频技能 Top 9

| 排名 | 技能 | 调用次数 |
|---|---|---|
| 1 | `general-purpose` | 5 |
| 2 | `discernment-nudge` | 3 |
| 3 | `doc-coauthoring` | 1 |
| 4 | `investment-value-assessment` | 1 |
| 5 | `startup-idea-evaluator` | 1 |
| 6 | `verify-before-claim` | 1 |
| 7 | `visual-taste` | 1 |
| 8 | `webapp-testing` | 1 |
| 9 | `workbuddy-docx` | 1 |

## 四、强关联技能对 Top 10

| 技能 A | 技能 B | 共同出现次数 |
|---|---|---|
| `discernment-nudge` | `general-purpose` | 2 |
| `discernment-nudge` | `doc-coauthoring` | 1 |
| `discernment-nudge` | `investment-value-assessment` | 1 |
| `discernment-nudge` | `startup-idea-evaluator` | 1 |
| `discernment-nudge` | `webapp-testing` | 1 |
| `doc-coauthoring` | `webapp-testing` | 1 |
| `general-purpose` | `investment-value-assessment` | 1 |
| `general-purpose` | `startup-idea-evaluator` | 1 |
| `general-purpose` | `verify-before-claim` | 1 |
| `visual-taste` | `workbuddy-docx` | 1 |

## 五、如何喂养这个记忆库

每次任务收尾执行一次（`skills` 按实际调用顺序填写）：

```bash
python scripts/record_usage.py --task-type "任务类型" \
    --forms word,ppt --skills "技能A,技能B,技能C" --success true
```

查看统计：`python scripts/record_usage.py --stats`　|　删除某类记忆：`python scripts/record_usage.py --forget "任务类型"`