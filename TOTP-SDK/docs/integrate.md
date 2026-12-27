# minitotp 接入总览

> 这页只讲**与语言无关的公用的东西**：三个数据库字段、绑定三态、防重放、安全建议。
> 具体怎么调函数，看你用的语言那一页。

用户端：**微信小程序：Mina令牌**，也可用任意标准 TOTP 验证器（微软验证器 / Authy / Google Authenticator）。

## 语言矩阵

| 语言 | 安装 | 详细文档 | 状态 |
|---|---|---|---|
| Python 3.7+ | `pip install minitotp` | [python.md](python.md) | ✅ 已发布 0.4.0（含恢复码） |
| Go 1.18+ | `go get github.com/Andy8-jing/minitotp/TOTP-SDK/sdk/go@v0.2.1` | [go.md](go.md) | ✅ 已发布 0.2.1 ｜ 0.4.0 未打 tag |
| Node.js | `npm install <本地目录或 tgz>` | [nodejs.md](nodejs.md) | ✅ 可用 0.4.0（npm 未上线） |
| Java 8+ | Maven 依赖 `io.github.andy8-jing:minitotp:0.4.0`（Maven Central 已发布） | [java.md](java.md) | ✅ 0.4.0 |
| PHP 8.0+ | `composer require andy8-jing/minitotp` | [php.md](php.md) | ✅ 已发布 0.4.1（Packagist） |
| Ruby 2.6+ | `gem install minitotp` | [ruby.md](ruby.md) | ✅ 已发布 0.4.0（RubyGems） |

不想读文档、想让 AI 直接改代码的，每一页开头那一段提示词复制走就行。

## 1. 接入前提

- 后端跑上面任一语言，**不需要任何第三方运行时依赖**
- `secret` 落库要**加密存储**（它是二次验证的凭证根，泄露等于二道门被拆）
- 登录服务走 HTTPS（保护传输中的验证码）
- 服务器时间要准（开 NTP；TOTP 全靠时间对齐，差 30 秒就全错）

## 2. 三步流程

```
① 用户点「开启二次验证」
     后端 generate_secret() 生成密钥 → build_otpauth_uri() 生成 URI → 二维码
     落库 totp_secret，totp_enabled 仍是 0
② 用户用 Mina令牌 扫码（或手输密钥），本地保存
     绑定页让用户回填一个 6 位码，后端 verify_code() 校验
③ 首次校验通过 → 才把 totp_enabled 置 1，并记下 totp_last_step
     同一页面同时生成并一次性展示「恢复码」（见第 5 节），不给恢复码的绑定页是不合格的
     之后每次登录：密码通过后再 verify_code()，同一个码只能用一次
```

## 3. 用户表三个字段（唯一口径）

```sql
-- MySQL 写法，其它库只改类型
ALTER TABLE users
  ADD COLUMN totp_secret    VARCHAR(128) NULL     COMMENT '密钥：32 位 base32，加密后存',
  ADD COLUMN totp_enabled   TINYINT(1)  NOT NULL DEFAULT 0 COMMENT '0=未绑定 / 1=已启用',
  ADD COLUMN totp_last_step BIGINT      NOT NULL DEFAULT 0 COMMENT '最近成功校验的时间步 floor(ts/30)，防重放';
```

- `totp_secret` 留 **128** 不是 32：32 是 base32 明文的长度，加密后（base64 的密文 + IV + 版本标记）会更长，留足才不会截断。
- `totp_last_step` 是**防重放**用的，不是可选装饰：没有它，同一个 6 位码在 30 秒内可以被用第二次。
- 三个字段就够，不需要建表、不需要额外服务。

## 4. 绑定三态与防重放（唯一口径）

| 状态 | 判据 | 登录时的行为 |
|---|---|---|
| 未开启 | `totp_enabled = 0` 且 `totp_secret IS NULL` | 只校验密码 |
| 待绑定 | 已有 `totp_secret`，但 `totp_enabled = 0` | 只校验密码（绑定页还在等他回填码） |
| 已开启 | `totp_enabled = 1` | 密码 + 验证码都过才放行 |

**关键：验证器是离线的，服务端无法“知道”用户扫了码。** 唯一可靠的信号是「第一次 `verify_code` 返回 true」——所以 `totp_enabled` 只能在那一刻置 1，不能更早。

防重放逻辑（每个成功校验都执行）：

```python
# 伪代码，各语言同理
step = int(ts // 30)                 # 这次验证码所属的时间步
if step <= user.totp_last_step:      # 同一个码（或更早的码）
    reject("验证码已使用")
user.totp_last_step = step           # 校验通过后立刻落库
```

注意 `<=` 而不是 `<`：等于说明就是刚才那个码，必须拒。

## 5. 恢复码：绑定成功页必须给（硬要求）

**这一节不是安全建议，是合格线。** 只有 TOTP 没有恢复码，等于：用户手机丢了、或者换机时没导出密钥，就再也进不去自己的账号——而密码明明是对的。真实事故里最常见的死法就是这个。

规则只有一条：**在 `totp_enabled` 置 1 的同一个绑定成功页上，一次性生成并展示 10 个恢复码，离开页面后不再展示。**

### 5.1 单独一张表，不动三字段口径

三个字段（第 3 节）仍然是唯一口径，恢复码**不进用户表**，另开一张：

```sql
-- MySQL 写法，其它库只改类型
CREATE TABLE user_recovery_codes (
  user_id   BIGINT     NOT NULL,
  code_hash CHAR(64)   NOT NULL COMMENT 'SHA-256(规范化后的码)，不存明文',
  used_at   DATETIME   NULL     COMMENT '非 NULL = 已使用；用过就作废',
  PRIMARY KEY (user_id, code_hash)
);
```

- 只存哈希，和存密码一个道理：恢复码等价于「免验证码的登录凭证」，明文入库等于把二道门钥匙写在门上。
- 10 个码各自独立，用一个作废一个；**不做整批作废**，否则用户用掉一个就得重新生成全套。
- 重新生成（用户主动重置 TOTP 时）先删该 user 的旧行再插入新的一批。

### 5.2 码的形态

- 10 个，每个 10 位，字符集去掉易混的 `0/O/1/I/l`，例如用 `23456789ABCDEFGHJKLMNPQRSTUVWXYZ` 的 Crockford 变体。
- 展示时用等宽字体、可一键复制、可下载成 txt；**页面明确写「这些码只显示这一次」**。
- 服务端把用户输入的码做规范化（去掉空格和连字符、统一大写）后再哈希比对，别因为用户打了空格就判错。

### 5.3 使用与限流（SDK 已内置，别自己写）

绑定成功页三步，用的是 SDK 里同名的一组函数：

```python
from minitotp import generate_recovery_codes, hash_recovery_codes, verify_recovery_code

codes = generate_recovery_codes()        # ['K7QM3XPD9R', ...] 只在这一刻展示给用户
db.save(uid, hash_recovery_codes(codes)) # 落库只存 SHA-256，明文不落任何存储

# 登录时用恢复码
hit = verify_recovery_code(user_input, stored_hashes)   # 命中返回那条 hash，否则 None
if hit is None:
    reject("恢复码无效")
db.mark_used(uid, hit)                   # 只作废这一条
```

跨语言函数名（语义、返回值完全一致）：

| 语言 | 生成 | 批量哈希 | 单条哈希 | 规范化 | 校验 |
|---|---|---|---|---|---|
| Python | `generate_recovery_codes` | `hash_recovery_codes` | `hash_recovery_code` | `normalize_recovery_code` | `verify_recovery_code` |
| Node.js | `generateRecoveryCodes` | `hashRecoveryCodes` | `hashRecoveryCode` | `normalizeRecoveryCode` | `verifyRecoveryCode` |
| Go | `GenerateRecoveryCodes` | `HashRecoveryCodes` | `HashRecoveryCode` | `NormalizeRecoveryCode` | `VerifyRecoveryCode` |
| Java | `generateRecoveryCodes` | `hashRecoveryCodes` | `hashRecoveryCode` | `normalizeRecoveryCode` | `verifyRecoveryCode` |
| PHP | `generateRecoveryCodes` | `hashRecoveryCodes` | `hashRecoveryCode` | `normalizeRecoveryCode` | `verifyRecoveryCode` |
| Ruby | `generate_recovery_codes` | `hash_recovery_codes` | `hash_recovery_code` | `normalize_recovery_code` | `verify_recovery_code` |

约定（六语言逐字节一致，基准是 `sdk/test-vectors.json` 的 `recovery` 段）：

- `verify_*` 返回**命中的那条哈希**，不是 `true`——调用方要拿它去标 `used_at`。
- 生成用拒绝采样，避掉 31 进制取模偏置；不要自己 `random() % 31`。
- 码的字符集与长度是常量（`RECOVERY_ALPHABET` / `RECOVERY_CODE_LENGTH` / `RECOVERY_CODE_COUNT`），跨语言相同，方便多语言站点共用一份库表。

配套规则：

- 恢复码**不能替代登录密码**，它替代的是那个 6 位验证码这一步。
- 限流与验证码同一档：同一用户 1 分钟内最多 5 次，防枚举。
- 用掉一个之后，页面上应提醒「还剩 9 个恢复码」，并在剩余 ≤3 个时提示重新生成。
- 恢复码被用过就应该提示用户去重绑 TOTP——因为「用恢复码」本身就意味着他原来的第二因素丢了。

### 5.4 登录页入口

登录页验证码输入框下方必须有一行小字：**「手机丢了 / 换手机了？用恢复码登录」**。这行字是给已经慌了的人看的，别藏在帮助中心里。

## 6. 接口返回码建议

```json
{ "success": true,  "msg": "校验成功" }
{ "success": false, "msg": "验证码错误或已过期" }
```

对外**不要**区分「码错了」和「码重放了」，统一一句，避免给攻击者试探的信息。

## 7. 安全建议

1. `secret` 必须加密存储，日志里不要打印。
2. 校验接口限流：同一用户 1 分钟内最多 5 次，防暴力枚举。
3. `window` 不要大于 2（默认 1 就是 ±30 秒），窗口越大重放面越大。
4. 绑定页展示明文 base32 密钥，引导用户离线备份（换手机是常见丢号原因）。
5. **绑定成功页必须给 10 个一次性恢复码**——这是合格线，不是建议项，见第 5 节。
6. 提供「重置二次验证」流程，需人工核验身份（如邮箱验证码）。
7. 记录登录 IP / UA，异常登录告警。

## 8. 用户端提示文案（建议）

> 绑定页：
> 「请使用 **微信小程序：Mina令牌**（或微软验证器 / Authy）扫描二维码完成绑定。绑定后每次登录需输入 6 位动态验证码。」

> 登录页：
> 「打开 **微信小程序：Mina令牌**，查看对应账号的 6 位动态验证码并输入。」

> 绑定成功页（恢复码）：
> 「请立即保存下面 10 个恢复码。手机丢失或更换后，用其中一个即可登录并重新绑定。这些码只显示这一次；每个只能用一次。」

## 9. 兼容性与边界

- 标准 TOTP（RFC 6238），与所有支持 `otpauth://` 的验证器互通。
- 这是**第二因素**，不替代密码、也不替代风控。
- 高安全场景（防钓鱼、免密登录）请上 FIDO2 / Passkey，TOTP 不在这个层级上。

## 10. 文档维护约定（给贡献者）

- **本节之前的内容（三字段、三态、防重放、安全建议）只在这页写一次。**
- 各语言页只写：安装、最小示例、基础五个函数、恢复码用法、本语言差异、本语言坑。
- 改字段口径时改这一页 + 所有语言页里的 SQL 片段，别只改一处。
- **算法口径的基准是 `sdk/test-vectors.json`（唯一标准），不写在文档里**：任何语言的实现都必须跑同一份向量（60 项：RFC6238 六组、base32 编解码、密钥长度、`uri_cases` 逐字节一致、恢复码 alphabet/长度/哈希/命中/未命中/大小写容错）—— **六语言**（Python / Node / Go / Ruby / Java / PHP）。改算法或加语言时先改向量，再让各语言 adapter 全绿。
  - Python：`cd sdk && PYTHONPATH=python python3 check-vectors.py`
  - Node：`cd sdk/nodejs && node check-vectors.js`
  - Go：`cd sdk/go && go test ./...`
  - Ruby：`cd sdk/ruby && ruby -Ilib test/test_minitotp.rb`
  - Java：`cd sdk/java && javac --release 8 -d /tmp/jout $(find src test -name '*.java') && java -cp /tmp/jout io.github.andy8jing.minitotp.VectorsCheck`
  - PHP：`cd sdk/php && php test/check-vectors.php`
- `uri_cases` 要求**各语言输出逐字节一致**（空格→`%20` 而不是 `+`，中文按 UTF-8 逐字节转义），否则同一账号在不同语言站点扫出来的结果会不同。
