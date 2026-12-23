# 交给 AI 去集成：一段提示词搞定 minitotp 接入

> 给「用 Cursor / Claude Code / Codex / 豆包等 AI 写代码、但自己不太读代码」的人。
> 用法：把下面「完整版」整段复制，只把【】里的项目信息换成你自己的，发给 AI。它会先给方案，你确认后它再改文件。

---

## 完整版（复制这一段）

```
你是我的项目开发助手。请把开源 TOTP 二次验证 SDK「minitotp」集成到我当前项目里。
先不要写代码：第一步只做勘察和方案，等我确认后再落盘。

【先读这些，不要凭记忆】
- 仓库（国内）：https://gitee.com/andy_jing/minitotp   GitHub 镜像：https://github.com/Andy8-jing/minitotp
- 接入文档：TOTP-SDK/docs/integrate.md
- 三语言 SDK 源码：TOTP-SDK/sdk/python、TOTP-SDK/sdk/nodejs、TOTP-SDK/sdk/go
- 可直接运行的示例：minitotp-tutorial/python-demo/web_demo.py（绑定页 + 校验）、minimal.py（终端最小示例）、schema.sql（三个字段）

【我的项目】
- 语言 / 框架：【例：Python 3.11 + FastAPI】
- 用户表：【例：users，主键 id】
- 登录入口文件：【例：app/routers/auth.py】
- 页面/前端：【例：Jinja2 模板 / React】

【要做的事】
1. 用户表加三列，并给出迁移脚本：
   totp_secret（base32 密钥，加密后存储，未绑定为 NULL）
   totp_enabled（0/1，默认 0，只有首次校验通过才置 1）
   totp_last_step（BIGINT，默认 0，最近一次成功校验的时间步，防同一个码重放）
2. 绑定流程：生成密钥 → 拼 otpauth 绑定链接 → 页面展示二维码 → 用户用验证器或微信小程序「Mina令牌」扫码 →
   用户提交 6 位码 → 首次校验通过才把 totp_enabled 置 1，并写入 totp_last_step。
   绑定中的密钥必须和当前登录用户（或一次性 bind_token）绑定，禁止“谁拿到 secret 谁就能提交”。
3. 登录校验：只在 totp_enabled = 1 时要求验证码；校验通过后取 step = floor(当前时间 / 30)，
   若 step <= totp_last_step 则拒绝（同一个码只能用一次），否则更新 totp_last_step。
4. 安全：secret 不写进代码、配置、日志、前端；二维码页面必须 HTTPS；连续失败要限流；
   提供「重置 2FA」入口（需密码或备用码），避免用户换手机后永久锁死。
5. 参数固定为 period=30、digits=6、SHA1、校验 window=1（容错 ±30 秒），不要改动。

【硬约束】
- 只用仓库里真实存在的函数，函数名和参数顺序以 SDK 源码为准；不确定就先读源码，不要编造。
- 密钥生成、绑定链接、二维码、校验必须调用 SDK，禁止自己实现 HMAC/TOTP 算法。
- 改动最小化：不重构无关代码，不动与登录、用户表无关的模块。
- 每处改动写一行短注释，标明对应上面第几条。

【交付方式】
- 第一阶段只给我：改动文件清单 + 迁移 SQL + 关键代码片段 + 风险点，等我确认。
- 落盘后给我一份手动测试清单，至少覆盖：绑定成功、错误码、同一个码用两次、未绑定用户登录、手机时间偏差 ±30 秒。
```

---

## 短版（B 站置顶评论用，约 200 字）

```
用 AI 写代码的看这段：把下面这段整段发给你的 AI（Cursor / Claude Code / Codex / 豆包都行），
它会把 minitotp 集成进你的项目。

请把开源 TOTP 二次验证 SDK minitotp 集成到我当前项目：先读
https://gitee.com/andy_jing/minitotp 的 TOTP-SDK/docs/integrate.md 和 sdk 源码，
再给方案、等我确认后再改代码。用户表加三列：totp_secret（加密存储）、totp_enabled（默认 0，
首次校验通过才置 1）、totp_last_step（防同一个码重放）。绑定流程：生成密钥→二维码→扫码→
提交 6 位码→首次通过才启用。登录时仅 totp_enabled=1 要求验证码，校验通过后比对时间步，
<= 上次的拒绝。参数固定 period=30、digits=6、SHA1、window=1。只用 SDK 真实存在的函数，
不要自己实现 TOTP，改动最小化并写注释。
```

---

## 为什么这么写（几个不能省的句子）

- **「先读源码、不确定就不要编造」**：AI 最容易在这里凭空造出 `TOTP.verify()` 之类的假 API，导致你对着报错改半天。
- **「先给方案、我确认后再落盘」**：非程序员最怕 AI 一把改掉十几个文件。
- **三个字段和 `totp_last_step` 的比较逻辑**：不写清楚，AI 通常只加一个 `secret` 字段，绑定完没启用状态、也做不了防重放。
- **「禁止自己实现 TOTP」**：让 AI 手写 HMAC-SHA1 的 base32 + 动态截断，出错的概率远高于直接调 SDK。
- **「手机时间偏差 ±30 秒」测试项**：TOTP 失败里最常见的原因就是手机时间没同步，让它明确写进测试清单。
