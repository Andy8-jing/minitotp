# minitotp — TOTP 二次验证 SDK

> **minitotp** 标准 TOTP 后端 SDK：多语言实现（Python / Go / Node.js）+ Demo 站点
> MIT License | RFC4226 / RFC6238 | 兼容 otpauth:// 协议

供业务网站集成：生成密钥、生成 otpauth 二维码、校验 6 位动态验证码。用户端配套使用微信小程序：Mina令牌（也可用任意标准 TOTP 验证器）。

![Mina令牌 小程序码](../docs/mina-miniprogram-qr.png)

## 在线体验（Live Demo）

纯前端运行，**无需部署服务器**，密钥在浏览器本地生成、不上传任何数据：

- 生成绑定二维码（otpauth:// 标准协议）
- 实时查看 6 位动态验证码（RFC 6238，30s 刷新）
- 输入验证码即时校验（±1 时间片容错）

👉 **点击体验**：`https://<你的用户名>.github.io/<仓库名>/`（GitHub Pages 免费托管）

![Mina令牌 TOTP 在线体验演示](docs/demo-screenshot.png)

> 演示页源码：`demo-site/public/index.html`（单文件，无外部依赖，可放到任意静态托管）。

## 目录结构

```
TOTP-SDK/
├── README.md
├── sdk/
│   ├── nodejs/
│   │   ├── minitotp.js     # 主逻辑
│   │   ├── base32.js
│   │   ├── package.json
│   │   └── test.js         # RFC6238 测试向量
│   ├── python/
│   │   └── minitotp/       # pip 包：minitotp
│   │       ├── __init__.py # 对外导出
│   │       ├── core.py     # 主逻辑
│   │       └── base32.py   # 纯 Python base32（无三方依赖）
│   ├── ruby/
│   │   ├── lib/minitotp.rb      # 主逻辑（纯标准库）
│   │   ├── minitotp.gemspec
│   │   └── test/test_minitotp.rb
│   ├── java/
│   │   ├── src/main/java/io/github/andy8jing/minitotp/Totp.java
│   │   ├── test/io/github/andy8jing/minitotp/VectorsCheck.java
│   │   └── pom.xml              # 零依赖
│   ├── php/
│   │   ├── src/Totp.php
│   │   ├── test/check-vectors.php
│   │   └── composer.json
│   ├── test-vectors.json   # ★ 所有语言共用的唯一测试基准
│   ├── check-vectors.py    # 用上面的 JSON 校验 Python 实现（其它语言各写 adapter）
│   └── go/
│       ├── minitotp.go
│       ├── minitotp_test.go
│       └── go.mod
└── demo-site/
    ├── server.js           # Node.js 演示后端
    └── public/
        └── index.html      # 演示页面（生成二维码 + 校验）
└── docs/
    ├── integrate.md        # 接入总览：三个字段 / 绑定三态 / 防重放 / 恢复码 / 安全建议（唯一口径）
    ├── python.md           # ↓ 每种语言一页，含可复制的「AI 快速集成」提示词
    ├── nodejs.md
    ├── go.md
    ├── java.md             # ⏳ 计划中
    ├── php.md              # ⏳ 计划中
    └── ruby.md             # ⏳ 计划中
```

## 文档索引

| 语言 | 文档 | 状态 |
|---|---|---|
| Python | [docs/python.md](docs/python.md) | ✅ 0.4.0（PyPI 已发布） |
| Node.js | [docs/nodejs.md](docs/nodejs.md) | ✅ 0.2.1（npm 未上线） |
| Go | [docs/go.md](docs/go.md) | ✅ 0.2.1 |
| Java | [docs/java.md](docs/java.md) | ✅ 0.4.0（Maven Central 已发布：`io.github.andy8-jing:minitotp`） |
| PHP | [docs/php.md](docs/php.md) | ✅ 0.4.1（Packagist 已发布） |
| Ruby | [docs/ruby.md](docs/ruby.md) | ✅ 0.4.0（RubyGems 已发布） |

> 与语言无关的东西（三个数据库字段、绑定三态、防重放、恢复码、安全建议）只在 [docs/integrate.md](docs/integrate.md) 写一次，各语言页只写自己那部分。

## 核心 API（三语言一致）

| 函数 | 作用 |
|---|---|
| `generateSecret(bits=160)` | 生成 base32 编码随机密钥 |
| `buildOtpauthUri(issuer, account, secret, ...)` | 生成 otpauth://totp URI |
| `generateQrSvg(uri)` | 生成二维码 SVG 文本 |
| `calcTOTP(secret, ts, period, digits)` | 计算动态验证码（内部） |
| `verifyCode(code, secret, window=1, ...)` | 校验验证码（容错 ±window 时间片） |

## 恢复码（绑定成功页必须给）

只有 TOTP 没有恢复码，用户丢手机 / 换机没导出密钥就再也进不去。SDK 直接提供生成、哈希、校验，落库只存哈希：

| 函数 | 作用 |
|---|---|
| `generateRecoveryCodes(count=10, length=10)` | 生成一次性恢复码（31 位字符集，去掉 0/O/1/I/L） |
| `hashRecoveryCodes(codes)` | 批量 SHA-256，绑定成功时直接落库 |
| `hashRecoveryCode(code)` | 单条 SHA-256 |
| `normalizeRecoveryCode(code)` | 去空格/连字符、统一大写 |
| `verifyRecoveryCode(input, hashes)` | 命中返回那条哈希（用于标 `used_at`），否则空 |

表结构与配套规则（一次性、限流、登录页入口）见 [docs/integrate.md 第 5 节](docs/integrate.md)。

## 快速接入（后端）

### Node.js
```bash
# 方式一（当前可用）：本地目录或打包文件安装，不经过 npm registry
npm install /path/to/TOTP-SDK/sdk/nodejs
npm install /path/to/minitotp-0.2.1.tgz      # npm pack 产物，见「打包与分发」

# 方式二（待发布）：npm 包尚未上线，发布后可直接 npm install minitotp
# npm install minitotp
```
> 本地开发模式：`cd sdk/nodejs && npm install && node test.js`（跑 RFC6238 测试向量）。
> 本地开发时依赖需装在 `sdk/nodejs`（SDK 文件所在目录），不要在 `demo-site` 下单独装，否则 `require` 找不到。
```js
const totp = require("minitotp");
const secret = totp.generateSecret();
const uri = totp.buildOtpauthUri("MySite", "user@test.com", secret);
const svg = totp.generateQrSvg(uri);
const ok = totp.verifyCode("123456", secret);
```

### Python
```bash
pip install minitotp        # 从 PyPI 安装（已发布 0.2.1）
pip install "minitotp[qr]"  # 需要 generate_qr_svg 时带上二维码依赖
# 本地开发模式：cd sdk/python && pip install -e .

# 离线安装：用构建产物直接装
pip install /path/to/minitotp-0.2.1-py3-none-any.whl
```
```python
from minitotp import generate_secret, build_otpauth_uri, verify_code
secret = generate_secret()
uri = build_otpauth_uri("MySite", "user@test.com", secret)
ok = verify_code("123456", secret)
```
> 注：`generate_qr_svg` 需要可选依赖 `qrcode[pil]`（`pip install minitotp[qr]`）；核心算法只用标准库。测试：`cd sdk/python && python3 test.py`

#### 端到端示例（后端 → 前端 → 后端，复制即用）

覆盖「后端生成绑定 → 验证器/前端计算动态码 → 后端校验」全链路，`pip install minitotp` 后直接运行：

**绑定流程（用户首次开启 2FA）：**

```mermaid
flowchart TB
    subgraph S1["① 你的后端"]
        A["generate_secret() 生成密钥"] --> B["build_otpauth_uri() 生成 otpauth URI"]
        A -.->|"加密保存 secret"| D["数据库"]
    end
    B -->|"二维码 otpauth://"| C
    subgraph S2["② 微信小程序：Mina令牌"]
        C["用户扫码 → 绑定成功，本地保存 secret"]
    end
```

**使用流程（每次登录验证）：**

```mermaid
flowchart TB
    subgraph S1["微信小程序：Mina令牌（用户手机）"]
        A["本地计算 6 位动态码"] --> B["显示验证码"]
    end
    B -->|"用户输入验证码"| C
    subgraph S2["你的后端"]
        C["verify_code() 校验"] --> D{"通过 ?"}
        D -->|"是"| E["登录成功 ✓"]
        D -->|"否"| F["拒绝 ✗"]
    end
```

```python
from minitotp import generate_secret, build_otpauth_uri, verify_code

# ① 后端（你的服务器）：为用户开启 2FA → 生成密钥 + otpauth URI（把 URI 转成二维码给用户扫）
secret = generate_secret()
uri = build_otpauth_uri("MySite", "user@example.com", secret)
print("绑定 URI:", uri)   # 用户用验证器（如 微信小程序：Mina令牌）扫描这个 URI 绑定

# ② 验证器（小程序 / App）负责计算 6 位动态码——**不是你的后端**。
#    生产中后端绝不运行 calc_totp；下面这行仅示意"用户在小程序里看到的验证码"。
#    你的用户实际用的是 **微信小程序：Mina令牌**：扫码绑定后，小程序自动显示动态码，无需后端参与。
from minitotp import calc_totp
code = calc_totp(secret)
print("验证器显示:", code)

# ③ 后端（你的服务器）：登录时校验用户提交的 6 位码
print("后端校验:", "通过 ✓" if verify_code(code, secret) else "失败 ✗")
```

### Go
```bash
go get github.com/Andy8-jing/minitotp/TOTP-SDK/sdk/go@v0.2.1
```
> 模块位于仓库子目录 `TOTP-SDK/sdk/go`，因此 tag 形如 `TOTP-SDK/sdk/go/v0.2.1`（Go 模块规范）。
> 本地开发：`cd sdk/go && go test ./...`
```go
import minitotp "github.com/Andy8-jing/minitotp/TOTP-SDK/sdk/go"

secret, _ := minitotp.GenerateSecret(160)
uri := minitotp.BuildOtpauthUri("MySite", "user@test.com", secret, 30, 6)
ok, _ := minitotp.VerifyCode("123456", secret, 1, 30, 6, 0)
```

## 校验窗口说明

`window=1` 代表校验当前时间片及其前后各 1 个（共 3 个，容错 ±30s）。业务方可按需调整，但**不推荐大于 2**（增加重放风险）。

## 安全约束

1. 密钥必须使用加密安全随机数（`crypto.randomBytes` / `os.urandom` / `crypto/rand`）
2. SDK 本身不存储数据；secret 由业务方数据库保管，**必须加密存储**
3. 校验接口建议限流：同一用户 1 分钟内最多 5 次尝试，防暴力枚举

## 测试向量（RFC6238）

```
Secret: 12345678901234567890
T = 59   → "287082"
T = 1111111109 → "081804"
T = 2000000000 → "692790"
```

## 打包与分发

```bash
# Node：产出 minitotp-0.2.1.tgz，可本地安装或作为 Release 附件分发
cd sdk/nodejs && npm pack

# Python：产出 wheel + sdist（需 build、twine）
cd sdk/python && python3.13 -m build && python3.13 -m twine upload dist/*
```

各语言分发状态：Go 走 Git tag（`TOTP-SDK/sdk/go/v0.2.1`）；Python 已发布到 PyPI（0.4.0）；PHP 已发布到 Packagist（0.4.1）；Ruby 已发布到 RubyGems（0.4.0）；Java 已发布到 Maven Central（`io.github.andy8-jing:minitotp:0.4.0`）；Node 目前用 tgz / 本地目录安装，npm 包待上线。

## 协议

MIT License
