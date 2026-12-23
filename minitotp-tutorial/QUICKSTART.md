# minitotp 照着做：5 步跑通（约 5 分钟）

前提：Python 3.9 以上，电脑能上网。所有命令都在本文件所在目录执行。

> 仓库：国内用 Gitee https://gitee.com/andy_jing/minitotp （网页可直接下 ZIP，不用装 git）；
> GitHub 镜像 https://github.com/Andy8-jing/minitotp 。两者内容一致。

**第 1 步 · 装 SDK**（二维码是可选依赖，一起装上，省得后面报错）

```bash
pip install minitotp "qrcode[pil]"
```
→ 应该看到 `Successfully installed minitotp-0.2.1`

**第 2 步 · 终端里先成功一次**（不需要 Web、不需要手机）

```bash
python3 python-demo/minimal.py
```
→ 打印一条 `otpauth://totp/MySite:...&period=30&digits=6&algorithm=SHA1` 和一行「本机此刻应该出现的 6 位码」。
把那个 6 位码原样输回去 → `校验通过 ✓`。这一步证明 SDK 在你机器上是好的。

**第 3 步 · 网页版 + 手机绑定**（S4 演示的就是这个程序）

```bash
python3 python-demo/web_demo.py
```
→ `绑定页： http://127.0.0.1:8080/`，浏览器打开它
用微信小程序「Mina令牌」扫页面上的二维码 → 小程序开始每 30 秒跳一个 6 位码 → 把码填进输入框 → `校验通过 ✓`

**第 4 步 · 接进自己的项目**：用户表加三列，SQL 直接抄 `python-demo/schema.sql`
`totp_secret`（密钥）· `totp_enabled`（有没有绑定成功）· `totp_last_step`（防同一个码重放）

**第 5 步 · 想读代码**：`minimal.py` 只有 4 行核心调用，`web_demo.py` 整份 69 行，从上面读起。

## 三个常见报错

| 报错 / 现象 | 原因 | 处理 |
|---|---|---|
| `ModuleNotFoundError: No module named 'qrcode'` | 只装了 SDK，没装二维码依赖 | `pip install "qrcode[pil]"` |
| `OSError: [Errno 48] Address already in use` | 8080 端口被别的程序占了 | 改 `web_demo.py` 最后一行里的 `8080` |
| 二维码扫了，但一直校验失败 | 手机时间没同步，或 period/digits 与服务端不一致 | 手机开「自动设置时间」；确认 `period=30`、`digits=6`、`SHA1` |
