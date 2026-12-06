# WorkBuddy 专家包分享

本仓库分享 WorkBuddy 专家「专家大掌柜」（技能调度大掌柜，标识 `expert-grand-butler`）。

## 专家能做什么

你派活，掌柜直接把成果做出来。**v6.0 起：装一个专家就自带全套干活技能**——包内捆绑 8 个技能（前端设计/视觉打磨/深度检索/数据看板/智能页面/代码外科/完成验证/出版校对），换干净机器也能直接用，不依赖你先去市场装技能（平台禁止 agent 静默安装，所以走随包捆绑）。Word/PPT/Excel/PDF/图片/视频由 WorkBuddy 客户端内置自带。它会：

1. **先懂你**：真实读取你的使用习惯与记忆规则（用户级强制记忆 + 工作区日志），形成画像校准需求解析——不再写死某个用户的偏好；
2. **跨领域择优**：按领域→能力闸门判定本机有无对口技能，无对口就如实说需外检，绝不拿弱相关技能硬凑主力；
3. **真交付**：排「调研→生产→加工→质检」技能链并真正执行，交付你要的材料本身；只调度技能，不调度专家；
4. **越用越准**：从真实记账统计历史效能（成功优先），只在同档内微调顺序，不改已校准阈值；弃用技能永不重推。

5. **目标不跑偏**：锁定目标与分解链，每阶段回读上下文校验，抓四类漂移；只有你当场改口才合法改锚；
6. **热度可核实**：按真实使用量 + GitHub stars 同档择优，平台安装量不可得就明说，绝不伪造。

两条铁律：只用免费技能；优先用被验证好用的技能。内置 `skill-auto-router` + 8 个随包技能，零第三方依赖。随包技能名单以 `plugin.json` 的 `skills` 数组为唯一来源生成，包内索引/统计只发空模板、不携带原作者本机数据。

## 如何安装

1. 下载 `expert-grand-butler.zip.base64`，执行还原命令：

   ```bash
   base64 -d expert-grand-butler.zip.base64 > expert-grand-butler.zip
   ```

   Windows PowerShell 可用：

   ```powershell
   [IO.File]::WriteAllBytes('expert-grand-butler.zip', [Convert]::FromBase64String((Get-Content 'expert-grand-butler.zip.base64' -Raw)))
   ```

2. 把生成的 `expert-grand-butler.zip` 拖入 WorkBuddy 对话框，说「安装这个专家」。
3. 在「专家中心 → 我的专家」中召唤「专家大掌柜」。

## 目录说明

- `expert-grand-butler/`：专家源码（plugin.json、Agent 人设、内置技能与脚本）
- `expert-grand-butler/avatars/expert.png.base64`：头像（512×512 PNG）的 base64 文本，解码方式同上
- `expert-grand-butler.zip.base64`：完整专家包（含头像）的 base64 文本，用于一键还原安装

## 注意

- 专家标识 `expert-grand-butler` 创建后不可修改。
- `plugin.json` 中的作者信息为占位值，正式上架前请替换为实际署名与邮箱。
