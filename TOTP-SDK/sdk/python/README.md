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

## 恢复码（绑定成功页必须给）

只有动态码没有恢复码：用户丢手机、或换机没导出密钥，密码对也进不去。绑定成功的那一刻就该同时给一组**一次性恢复码**——生成、哈希、校验都在这个包里，不用自己写。

```python
from minitotp import (generate_recovery_codes, hash_recovery_codes,
                      normalize_recovery_code, verify_recovery_code)

# ① 绑定成功页：生成 10 个码，明文只给用户看这一次
codes = generate_recovery_codes()            # ['K7QM3XPD9R', 'B4NV7TZW2M', ...]
hashes = hash_recovery_codes(codes)          # 入库只存这个（SHA-256 hex）

# ② 用户换机登录时：输入一个码，命中就作废
matched = verify_recovery_code(user_input, hashes)   # 返回命中的那条哈希，没命中返回 None
if matched:
    mark_used(matched)                       # 把这一行 used_at 打上时间戳
```

| 函数 | 作用 |
|---|---|
| `generate_recovery_codes(count=10, length=10)` | 生成恢复码，字符集 31 位（去 0/O/1/I/L），拒绝采样避免取模偏置 |
| `hash_recovery_codes(codes)` | 批量转 SHA-256 hex |
| `hash_recovery_code(code)` | 单个转 SHA-256 hex |
| `normalize_recovery_code(code)` | 去空格/连字符、统一大写（用户手输容错） |
| `verify_recovery_code(input_code, hashes)` | 常数时间比对，**返回命中的那条哈希**（恢复码一次性，调用方要知道作废哪行） |

恢复码不进用户表，单独建表 `user_recovery_codes(user_id, code_hash CHAR(64), used_at)`。完整说明见 <https://github.com/Andy8-jing/minitotp/blob/main/TOTP-SDK/docs/integrate.md> 第 5 节。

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
