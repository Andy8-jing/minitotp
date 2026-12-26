# minitotp · Ruby 接入说明

> 标准 TOTP（RFC 6238），**只用 Ruby 标准库**（`openssl`、`securerandom`），零运行时依赖。
> 版本 **0.3.0**｜Requires Ruby ≥ 2.6（实测 2.6.10 通过全部 42 项测试向量）
> 状态：**代码已完成并通过共用测试向量**，gem 尚未发布到 RubyGems（见第 1 节装法）。
> 字段口径、绑定三态、防重放 → 看 [integrate.md](integrate.md)，本文只讲 Ruby 怎么用。

## AI 快速集成（不想读文档，就复制下面整段）

```
我的网站后端是 Ruby（Rails / Sinatra），现在要给登录加二次验证（TOTP）。
请用开源 SDK minitotp 来做，不要自己实现 TOTP / HMAC / base32。

先读文档（读不到就按下面 1~4 条做）：
https://github.com/Andy8-jing/minitotp/blob/main/TOTP-SDK/docs/ruby.md
国内镜像：https://gitee.com/andy_jing/minitotp

1. 安装（gem 还没上线，用本地 gem）：
   git clone https://gitee.com/andy_jing/minitotp.git
   cd minitotp/TOTP-SDK/sdk/ruby && gem build minitotp.gemspec && gem install ./minitotp-0.3.0.gem
   Rails 里也可以在 Gemfile 写：gem "minitotp", path: "…/TOTP-SDK/sdk/ruby"
2. 这个库只有四个模块方法：Minitotp.generate_secret / build_otpauth_uri /
   calc_totp / verify_code。只用标准库（openssl、securerandom），二维码不内置。
3. 用户表加三个字段（MySQL）：
   totp_secret    VARCHAR(128) NULL     -- base32 密钥，加密后存
   totp_enabled   TINYINT(1)  DEFAULT 0 -- 0 未绑定 / 1 已启用
   totp_last_step BIGINT      DEFAULT 0 -- 最近成功校验的时间步，防重放
   另建表 user_recovery_codes(user_id, code_hash, used_at)：绑定成功页用
   Minitotp.generate_recovery_codes 生成 10 个一次性恢复码，只把 hash_recovery_codes 的结果落库；
   登录时 verify_recovery_code 命中则标 used_at（恢复码只展示一次，不能替代密码）。
4. 三个流程：
   ① 开启二次验证：Minitotp.generate_secret → Minitotp.build_otpauth_uri 出二维码，
      只写 totp_secret，totp_enabled 保持 0
   ② 首次校验：Minitotp.verify_code(code, secret, 1) 通过后，才把 totp_enabled 置 1，
      并写 totp_last_step = Time.now.to_i / 30
   ③ 之后每次登录：先看 totp_enabled；校验通过后比对 totp_last_step，
      时间步 <= 已记录值一律拒绝
5. 先给我改动清单（migration / model / controller / routes 各改什么），我确认后再改代码。
6. 改完附自测清单：扫码绑定成功 / 正确码通过 / 错误码被拒 / 同一个码第二次被拒。
```

## 1. 安装

gem 还没发布到 RubyGems，先按下面任一方式装：

```bash
# 方式一：打成本地 gem 再装（最接近正式用法）
git clone https://gitee.com/andy_jing/minitotp.git
cd minitotp/TOTP-SDK/sdk/ruby
gem build minitotp.gemspec
gem install ./minitotp-0.3.0.gem
```

```ruby
# 方式二：Bundler 直接指到源码目录（Rails 常用）
# Gemfile
gem "minitotp", path: "/path/to/minitotp/TOTP-SDK/sdk/ruby"
```

```bash
# 方式三：不装，直接加 load path 跑（验证用）
ruby -Ilib your_script.rb
```

自检（跑共用测试向量 42 项）：

```bash
cd TOTP-SDK/sdk/ruby && ruby -Ilib test/test_minitotp.rb
```

## 2. 最小可运行

```ruby
require "minitotp"

secret = Minitotp.generate_secret                                  # 32 位 base32
uri    = Minitotp.build_otpauth_uri("MySite", "user@example.com", secret)
code   = Minitotp.calc_totp(secret)                                # 当前 6 位
ok     = Minitotp.verify_code(code, secret)                        # true

puts uri
puts "#{code} #{ok}"
```

## 3. 四个方法

| 方法 | 参数 | 返回 | 说明 |
|---|---|---|---|
| `Minitotp.generate_secret(bits = 160)` | 密钥位数 | `String`（32 位 base32） | 内部 `SecureRandom.random_bytes(20)` |
| `Minitotp.build_otpauth_uri(issuer, account, secret, period = 30, digits = 6)` | — | `String` | issuer/account 已按 RFC3986 转义 |
| `Minitotp.calc_totp(secret, ts = nil, period = 30, digits = 6)` | `ts` unix **秒**；`nil` 或 `<=0` 取当前 | `String` | 算码 |
| `Minitotp.verify_code(code, secret, window = 1, period = 30, digits = 6, ts = nil)` | — | `true/false` | ±1 时间片容错 |

Ruby 特有的三个点：

1. **标准库没有 base32**（`Base64.strict_encode64` 是另一套编码），库内自带编解码，用法不用管。
2. **`OpenSSL::HMAC.digest` 直接返回二进制**，别用 `hexdigest`（那会变成 40 位十六进制字符串）。
3. **二维码不内置**：服务端出图用 `rqrcode` gem，或把 URI 交给前端 `qrcode.js`。

## 4. 恢复码（绑定成功页必须给）

绑定成功页必须同时给 10 个一次性恢复码，SDK 直接提供生成/哈希/校验，不用自己造：

```ruby
codes = Minitotp.generate_recovery_codes                   # 默认 10 个 × 10 位
db.save(uid, Minitotp.hash_recovery_codes(codes))           # 落库只存 SHA-256
hit = Minitotp.verify_recovery_code(input, stored_hashes)   # 命中返回那条 hash，否则 nil
```

- 生成的明文码**只给用户看一次**，服务端只留哈希；丢了就重新生成一整组。
- 命中后用返回的那条哈希把 `used_at` 标上，**只作废这一条**，不要整批清空。
- 表结构与配套规则（一次性、限流、登录页入口）见 [integrate.md 第 5 节](integrate.md#5-恢复码绑定成功页必须给硬要求)。

## 5. 落库怎么存（Ruby 差异部分）

字段定义看 [integrate.md 第 3 节](integrate.md#3-用户表三个字段唯一口径)。

```ruby
def check_login(user, input_code)
  return true if user.totp_enabled.to_i.zero?          # 没开二次验证

  secret = decrypt(user.totp_secret)                   # 你实现的解密
  return false unless Minitotp.verify_code(input_code, secret, 1)

  step = Time.now.to_i / 30                            # 整数除法，自动取整
  return false if step <= user.totp_last_step.to_i     # 同一个码第二次用
  user.update!(totp_last_step: step)
  true
end
```

- 用 `Time.now.to_i`（wall clock 秒），不要用 `Process.clock_gettime(CLOCK_MONOTONIC)`。
- `totp_enabled` 在 ActiveRecord 里是 `true/false`，`.to_i` 后再比更稳。

## 6. 常见错误

| 现象 | 原因 | 解决 |
|---|---|---|
| `LoadError: cannot load such file -- minitotp` | gem 没装，或 `-Ilib` 没加 | 按第 1 节装；或 `ruby -Ilib` |
| 码永远不对 | 用了 `Time.now.to_f` 或单调时钟 | 用 `Time.now.to_i`（秒） |
| 验证器扫出来的账号乱码 | 自己拼 URI 时用了 `CGI.escape`（空格变 `+`） | 用 `Minitotp.build_otpauth_uri`，内部按 RFC3986 转义 |
| 密文被截断、老用户全挂 | 字段是 `VARCHAR(32)` | 用 `VARCHAR(128)` |
| Ruby 3.x 正常、2.6 报语法错 | 用了 3.0+ 语法（如 endless method） | 本库按 2.6 语法写，保持兼容 |

## 7. 版本与仓库

- 版本：**0.4.0**（gem 未发布；源码 `TOTP-SDK/sdk/ruby/`）
- 文件：`lib/minitotp.rb`（约 80 行）、`minitotp.gemspec`、`test/test_minitotp.rb`
- 测试：读 `TOTP-SDK/sdk/test-vectors.json`（与 Python / Go / Node 同一份基准），42 项全过
- 仓库：[GitHub](https://github.com/Andy8-jing/minitotp) ｜ 国内镜像 [Gitee](https://gitee.com/andy_jing/minitotp)
- 问题反馈：[Issues](https://github.com/Andy8-jing/minitotp/issues)
