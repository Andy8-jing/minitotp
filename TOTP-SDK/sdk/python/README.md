# minitotp

Standard **TOTP (RFC 6238)** two-factor authentication SDK — pure Python standard library, no third-party runtime dependency.

零依赖的标准 TOTP（RFC 6238）后端 SDK：生成密钥、构造 `otpauth://` URI、生成二维码、校验 6 位动态码。可直接与 Google Authenticator、Microsoft Authenticator、1Password、微信小程序「Mina令牌」等任意 TOTP 验证器配合。

## 安装

```bash
pip install minitotp          # 核心算法（纯标准库）
pip install "minitotp[qr]"    # 需要 generate_qr_svg 时带上二维码依赖
```

## 快速开始

```python
from minitotp import generate_secret, build_otpauth_uri, verify_code

secret = generate_secret()                                   # base32 密钥（默认 160 bit）
uri = build_otpauth_uri("MySite", "user@example.com", secret)  # 给用户扫的二维码内容
print(uri)                                                   # otpauth://totp/MySite:user@example.com?secret=...

# 登录时校验用户提交的 6 位码（window=1 容错 ±30 秒）
ok = verify_code("123456", secret)
```

## API

| 函数 | 作用 |
|---|---|
| `generate_secret(bits=160)` | 生成 base32 编码的随机密钥（`os.urandom`） |
| `build_otpauth_uri(issuer, account, secret, period=30, digits=6)` | 构造 `otpauth://totp/...` |
| `generate_qr_svg(uri)` | 把 URI 转成 SVG 二维码（需 `minitotp[qr]`） |
| `calc_totp(secret_b32, ts=None, period=30, digits=6)` | 计算验证码 |
| `verify_code(input_code, secret_b32, window=1, period=30, digits=6, ts=None)` | 校验验证码 |

## 安全约束

1. 密钥来自 `os.urandom`（加密安全随机），不要用自造的随机数替代
2. SDK 不存储任何数据；`secret` 由业务方数据库加密保管
3. `verify_code` 的 `window` 不建议大于 2；校验接口应限流（如单用户 1 分钟 5 次）

## 测试向量（RFC 6238 附录 B）

```
Secret: 12345678901234567890  (base32: GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ)
T = 59         → "94287082"
T = 1111111109 → "07081804"
T = 2000000000 → "69279037"
```

## 其它语言

Node.js 与 Go 实现同仓库：<https://github.com/Andy8-jing/minitotp>

MIT License.
