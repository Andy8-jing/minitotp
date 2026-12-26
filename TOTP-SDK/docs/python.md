# minitotp · Python 接入说明

> 标准 TOTP（RFC 6238），**纯标准库**，不依赖任何第三方包（二维码除外，可选）。
> 当前版本 **0.4.0**（PyPI 已发布，含恢复码）｜Requires Python ≥ 3.7
> 字段口径、绑定三态、防重放 → 看 [integrate.md](integrate.md)，本文只讲 Python 怎么用。

## AI 快速集成（不想读文档，就复制下面整段）

把下面这段整块复制给 Cursor / Claude Code / 通义灵码 / Copilot，它会先给方案、再改代码。

```
我的网站后端是 Python（Flask），现在要给登录加二次验证（TOTP）。
请用开源 SDK minitotp 来做，不要自己实现 TOTP / HMAC / base32。

先读文档（读不到就按下面 2~4 条做）：
https://github.com/Andy8-jing/minitotp/blob/main/TOTP-SDK/docs/python.md
国内镜像：https://gitee.com/andy_jing/minitotp

1. 安装：pip install minitotp
2. 这个库只有五个函数：generate_secret / build_otpauth_uri / generate_qr_svg /
   calc_totp / verify_code。纯标准库实现，不需要再引入其它依赖
   （二维码需要额外装 minitotp[qr]，可选）。
3. 用户表加三个字段（MySQL）：
   totp_secret    VARCHAR(128) NULL     -- base32 密钥，加密后存
   totp_enabled   TINYINT(1)  DEFAULT 0 -- 0 未绑定 / 1 已启用
   totp_last_step BIGINT      DEFAULT 0 -- 最近成功校验的时间步，防重放
   另建表 user_recovery_codes(user_id, code_hash, used_at)：绑定成功页用
   generate_recovery_codes() 生成 10 个一次性恢复码，只把 hash_recovery_codes() 的结果落库；
   登录时 verify_recovery_code() 命中则标 used_at（恢复码只展示一次，不能替代密码）。
4. 三个流程：
   ① 开启二次验证页：generate_secret() 生成密钥 → build_otpauth_uri() 出二维码，
      此时只写 totp_secret，totp_enabled 保持 0
   ② 首次校验：verify_code(code, secret, window=1) 通过后，才把 totp_enabled 置 1，
      并写 totp_last_step = int(ts // 30)
   ③ 之后每次登录：先看 totp_enabled；校验通过后再比对 totp_last_step，
      时间步 <= 已记录值一律拒绝（同一个码只能用一次）
5. 先给我一份改动清单（要改哪些文件、加哪些路由、表结构怎么加），我确认后你再改代码。
6. 改完附一份自测清单：扫码绑定成功 / 正确码通过 / 错误码被拒 / 同一个码第二次被拒。
```

## 1. 安装

```bash
pip install minitotp            # 只要算法（纯标准库）
pip install "minitotp[qr]"      # 还需要后端直接出二维码 SVG 时
```

验证装好了：

```bash
python3 -c "import minitotp; print(minitotp.__version__)"
```

## 2. 最小可运行

```python
from minitotp import generate_secret, build_otpauth_uri, calc_totp, verify_code

secret = generate_secret()                                  # 32 位 base32 密钥
uri = build_otpauth_uri("MySite", "user@example.com", secret)   # 二维码内容
code = calc_totp(secret)                                    # 当前这 30 秒的 6 位码

print(uri)
print(code, verify_code(code, secret))                      # 形如 900524 True（每次不同）
```

跑通这一小段，说明环境和算法都没问题，剩下的就是把它接到你的登录流程里。

## 3. 基础五个函数

| 函数 | 参数 | 返回 | 作用 |
|---|---|---|---|
| `generate_secret(bits=160)` | 密钥位数 | `str`，32 位 base32 | 生成新密钥，落库前记得加密 |
| `build_otpauth_uri(issuer, account, secret, period=30, digits=6)` | 站点名 / 账号 / 密钥 | `str` | 拼 `otpauth://totp/...`，二维码就画它 |
| `generate_qr_svg(uri)` | URI | `str`（SVG 文本） | 后端直接出二维码（需 `minitotp[qr]`） |
| `calc_totp(secret_b32, ts=None, period=30, digits=6)` | `ts` = unix 秒，`None` 取当前 | `str` | 算某时刻的验证码（主要给测试用） |
| `verify_code(input_code, secret_b32, window=1, period=30, digits=6, ts=None)` | `window=1` 表示容忍前后各一个时间片 | `bool` | 校验用户输入的码 |

两个容易记错的点：
- Python 的时间参数叫 **`ts`**（Node 叫 `now`、Go 叫 `ts float64`），传错关键字会直接 `TypeError`。
- `window=1` 是 ±30 秒；调大只是"容忍用户手慢"，不增加安全性。

## 4. 恢复码（绑定成功页必须给）

绑定成功页必须同时给 10 个一次性恢复码，SDK 直接提供生成/哈希/校验，不用自己造：

```python
from minitotp import generate_recovery_codes, hash_recovery_codes, verify_recovery_code

codes = generate_recovery_codes()                       # ['K7QM3XPD9R', ...] 只在这一刻展示
db.save(uid, hash_recovery_codes(codes))                # 落库只存 SHA-256，明文不落存储
hit = verify_recovery_code(user_input, stored_hashes)   # 命中返回那条 hash，否则 None
```

- 生成的明文码**只给用户看一次**，服务端只留哈希；丢了就重新生成一整组。
- 命中后用返回的那条哈希把 `used_at` 标上，**只作废这一条**，不要整批清空。
- 表结构与配套规则（一次性、限流、登录页入口）见 [integrate.md 第 5 节](integrate.md#5-恢复码绑定成功页必须给硬要求)。

## 5. 落库怎么存（Python 差异部分）

字段定义看 [integrate.md 第 3 节](integrate.md#3-用户表三个字段唯一口径)，这里只说 Python 侧的写法。

```python
import time
from minitotp import verify_code

def check_login(user, input_code):
    """密码校验通过后调用。返回 True/False。"""
    if not user["totp_enabled"]:
        return True                                   # 没开二次验证，直接过

    secret = decrypt(user["totp_secret"])             # 你自己实现的解密
    if not verify_code(input_code, secret, window=1):
        return False

    step = int(time.time() // 30)                     # 这次验证码的时间步
    if step <= user["totp_last_step"]:                # 同一个码第二次用
        return False
    db.execute("UPDATE users SET totp_last_step=? WHERE id=?", (step, user["id"]))
    return True
```

- `totp_secret` 存的是**密文**，读出来先解密再传给 `verify_code`。
- `totp_last_step` 用 `BIGINT` 存 `int(ts // 30)`，不用存时间戳。
- 想自己出二维码又不想装依赖：把 `uri` 交给前端 `qrcode.js` 渲染，效果一样。

## 6. 常见错误

| 现象 | 原因 | 解决 |
|---|---|---|
| `ModuleNotFoundError: No module named 'minitotp'` | 装到了另一个解释器（如 IDE 的 venv） | `python3 -m pip install minitotp`，在**同一个**解释器里装 |
| `RuntimeError: 可选依赖 qrcode 未安装` | 用了 `generate_qr_svg` 但没装二维码依赖 | `pip install "minitotp[qr]"` |
| 用户输入的码永远不对 | 服务器时间不准 / 容器时区漂移 | 开 NTP；容器里对时（`timedatectl` / `chrony`） |
| 换了服务器后老用户全部校验失败 | `totp_secret` 字段太短被截断，或加解密密钥换了 | 字段用 `VARCHAR(128)`；加密密钥要跟数据库一起备份 |
| `TypeError: calc_totp() got an unexpected keyword argument 'now'` | 把 Node 的参数名记成 Python 了 | Python 用 `ts=` |

## 7. 版本与仓库

- 版本：**0.4.0**（PyPI 已发布：`pip install minitotp==0.4.0`，含恢复码 API）
- 源码：`TOTP-SDK/sdk/python/`（核心 `core.py` 68 行，`base32.py` 自实现）
- 自检：`cd TOTP-SDK/sdk && PYTHONPATH=python python3 check-vectors.py`（读 `sdk/test-vectors.json`）
- 仓库：[GitHub](https://github.com/Andy8-jing/minitotp) ｜ 国内镜像 [Gitee](https://gitee.com/andy_jing/minitotp)
- 问题反馈：[Issues](https://github.com/Andy8-jing/minitotp/issues)
