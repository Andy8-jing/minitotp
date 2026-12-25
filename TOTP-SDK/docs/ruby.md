# minitotp · Ruby 接入说明（⏳ 计划中）

> 标准 TOTP（RFC 6238），计划**只用 Ruby 标准库**（`openssl`、`securerandom`），不引 gem 依赖。
> 目标基线 **Ruby 3.0+**｜状态：**尚未发布**，接口在 0.3.0 落地时可能微调，现在还不能安装。

> ⚠️ 本页是规划稿。第 2 节的示例代码**现在跑不起来**（gem 还没上 RubyGems），发布后本提示会删掉。
> 字段口径、绑定三态、防重放 → 看 [integrate.md](integrate.md)。

## AI 快速集成（发布后再复制这段）

```
我的网站后端是 Ruby（Rails / Sinatra），现在要给登录加二次验证（TOTP）。
请用开源 SDK minitotp 来做，不要自己实现 TOTP / HMAC / base32。

先读文档：
https://github.com/Andy8-jing/minitotp/blob/main/TOTP-SDK/docs/ruby.md
国内镜像：https://gitee.com/andy_jing/minitotp

1. 安装：gem install minitotp（Rails 里写进 Gemfile：gem "minitotp"）
2. 这个库只有四个模块方法：Minitotp.generate_secret / build_otpauth_uri /
   calc_totp / verify_code。只用标准库（openssl、securerandom），二维码不内置。
3. 用户表加三个字段（MySQL）：
   totp_secret    VARCHAR(128) NULL     -- base32 密钥，加密后存
   totp_enabled   TINYINT(1)  DEFAULT 0 -- 0 未绑定 / 1 已启用
   totp_last_step BIGINT      DEFAULT 0 -- 最近成功校验的时间步，防重放
4. 三个流程：
   ① 开启二次验证：Minitotp.generate_secret → Minitotp.build_otpauth_uri 出二维码，
      只写 totp_secret，totp_enabled 保持 false/0
   ② 首次校验：Minitotp.verify_code(code, secret, 1) 通过后，才把 totp_enabled 置 1，
      并写 totp_last_step = Time.now.to_i / 30
   ③ 之后每次登录：先看 totp_enabled；校验通过后比对 totp_last_step，
      时间步 <= 已记录值一律拒绝
5. 先给我改动清单（migration / model / controller / routes 各改什么），我确认后再改代码。
6. 改完附自测清单：扫码绑定成功 / 正确码通过 / 错误码被拒 / 同一个码第二次被拒。
```

## 1. 安装（发布后）

```bash
gem install minitotp
```

Rails 项目：

```ruby
# Gemfile
gem "minitotp"
```

模块 `Minitotp`，方法都是模块方法（`module_function`），不需要 new。

## 2. 最小示例（预告）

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
| `Minitotp.build_otpauth_uri(issuer, account, secret, period: 30, digits: 6)` | — | `String` | 关键字参数带默认值 |
| `Minitotp.calc_totp(secret, ts = nil)` | `ts` unix **秒**，`nil` 取当前 | `String` | 算码 |
| `Minitotp.verify_code(code, secret, window = 1)` | — | `true/false` | ±1 时间片容错 |

Ruby 特有的三个点：

1. **Ruby 标准库没有 base32**（`Base64.strict_encode64` 是另一套），库内自带编解码；
   注意 `Base64.strict_encode64` 不带换行，`encode64` 会每 60 字符插换行——自己写一定要用 `strict_`。
2. **`OpenSSL::HMAC.digest("SHA1", key, msg)` 直接返回二进制**，不要再 `hexdigest`（那会变成 40 位十六进制字符串）。
3. **二维码不内置**：服务端出图请用 `rqrcode` gem，或把 URI 交给前端 `qrcode.js`。

## 4. 落库怎么存（Ruby 差异部分）

字段定义看 [integrate.md 第 3 节](integrate.md#3-用户表三个字段唯一口径)。

```ruby
def check_login(user, input_code)
  return true if user.totp_enabled.to_i.zero?          # 没开二次验证

  secret = decrypt(user.totp_secret)                   # 你实现的解密
  return false unless Minitotp.verify_code(input_code, secret, 1)

  step = Time.now.to_i / 30
  return false if step <= user.totp_last_step.to_i     # 同一个码第二次用
  user.update!(totp_last_step: step)
  true
end
```

- 用整数除法 `Time.now.to_i / 30`（Ruby 整数相除自动取整），不要用 `Time.now.to_f`。
- `totp_enabled` 在 ActiveRecord 里会变成 `true/false`，`.to_i` 后再比更稳。

## 5. 常见错误（预判）

| 现象 | 原因 | 解决 |
|---|---|---|
| 码永远不对 | 用了 `Time.now.to_f` 或 `Process.clock_gettime`（单调时钟） | 用 `Time.now.to_i`（wall clock 秒） |
| `LoadError: cannot load such file -- minitotp` | Gemfile 里加了但没 `bundle install`，或用了不同 Ruby 版本 | `bundle install`；`bundle exec` 跑 |
| 密钥末尾字符丢失 | 自己实现时 base32 没用 5-bit 分组补零 | 直接用库，别自己拼 |
| 密文被截断 | 字段 `VARCHAR(32)` | 用 `VARCHAR(128)` |

## 6. 版本与仓库

- 状态：**规划中**，0.3.0 与 Java / PHP 版一起发
- 计划目录：`TOTP-SDK/sdk/ruby/`（`lib/minitotp.rb` + `minitotp.gemspec` + `test/`）
- 仓库：[GitHub](https://github.com/Andy8-jing/minitotp) ｜ 国内镜像 [Gitee](https://gitee.com/andy_jing/minitotp)
