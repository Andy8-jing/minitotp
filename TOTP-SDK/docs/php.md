# minitotp · PHP 接入说明

> 标准 TOTP（RFC 6238），**零依赖**（只用 PHP 内置的 `hash_hmac`、`random_bytes`，不需要 composer 装任何包）。
> 版本 **0.3.0**｜Requires PHP ≥ 8.0（实测 8.6.1 通过全部 42 项测试向量）
> 状态：**代码已完成并通过共用测试向量**，未发布到 Packagist（见第 1 节装法）。
> 字段口径、绑定三态、防重放 → 看 [integrate.md](integrate.md)，本文只讲 PHP 怎么用。

## AI 快速集成（不想读文档，就复制下面整段）

```
我的网站后端是 PHP（Laravel / ThinkPHP / 原生），现在要给登录加二次验证（TOTP）。
请用开源 SDK minitotp 来做，不要自己实现 TOTP / HMAC / base32。

先读文档（读不到就按下面 1~4 条做）：
https://github.com/Andy8-jing/minitotp/blob/main/TOTP-SDK/docs/php.md
国内镜像：https://gitee.com/andy_jing/minitotp

1. 安装（未上 Packagist，先把源码拷进来）：
   git clone https://gitee.com/andy_jing/minitotp.git
   把 minitotp/TOTP-SDK/sdk/php/src/Totp.php 拷到你的项目（例如 app/Support/Totp.php），
   保留 namespace Minitotp 并配好 autoload，或改成你自己的命名空间
2. 这个类只有四个静态方法：Totp::generateSecret / buildOtpauthUri / calcTotp / verifyCode。
   零依赖（hash_hmac + random_bytes），二维码不内置。
3. 用户表加三个字段（MySQL）：
   totp_secret    VARCHAR(128) NULL     -- base32 密钥，加密后存
   totp_enabled   TINYINT(1)  DEFAULT 0 -- 0 未绑定 / 1 已启用
   totp_last_step BIGINT      DEFAULT 0 -- 最近成功校验的时间步，防重放
   另建表 user_recovery_codes(user_id, code_hash, used_at)：绑定成功页用
   Totp::generateRecoveryCodes() 生成 10 个一次性恢复码，只把 Totp::hashRecoveryCodes() 的结果落库；
   登录时 Totp::verifyRecoveryCode() 命中则标 used_at（恢复码只展示一次，不能替代密码）。
4. 三个流程：
   ① 开启二次验证：Totp::generateSecret() → Totp::buildOtpauthUri() 出二维码，
      只写 totp_secret，totp_enabled 保持 0
   ② 首次校验：Totp::verifyCode($code, $secret, 1) 通过后，才把 totp_enabled 置 1，
      并写 totp_last_step = intdiv(time(), 30)
   ③ 之后每次登录：先看 totp_enabled；校验通过后比对 totp_last_step，
      时间步 <= 已记录值一律拒绝
5. 先给我改动清单（migration / model / controller / route 各改什么），我确认后再改代码。
6. 改完附自测清单：扫码绑定成功 / 正确码通过 / 错误码被拒 / 同一个码第二次被拒。
```

## 1. 安装

未发布到 Packagist，三种方式任选：

```bash
# 方式一：拷单个文件（最省事，适合老项目）
git clone https://gitee.com/andy_jing/minitotp.git
# 把 TOTP-SDK/sdk/php/src/Totp.php 复制到项目里，保留 namespace Minitotp 并配 autoload
```

```json
// 方式二：composer 从本地路径引入（不改命名空间）
// composer.json 里加（未打 tag 的包只有 dev-main 版本，所以这里必须写 dev-main 或 "*@dev"，
// 写 "*" 会报 "does not match your minimum-stability"）：
{
  "repositories": [{ "type": "path", "url": "../minitotp/TOTP-SDK/sdk/php" }],
  "require": { "andy8-jing/minitotp": "dev-main" }
}
```
```bash
composer install     # 或 composer update andy8-jing/minitotp
```

```json
// 方式三：composer 从 GitHub 拉（需要能访问 GitHub）
{ "repositories": [{ "type": "vcs", "url": "https://github.com/Andy8-jing/minitotp" }] }
```
> 方式三拉的是整仓（含教程、视频脚本），体积大；发布 Packagist 后改成 `composer require andy8-jing/minitotp` 即可。

自检（跑共用测试向量 42 项）：

```bash
cd TOTP-SDK/sdk/php && php test/check-vectors.php
```

## 2. 最小可运行

```php
<?php
require __DIR__ . '/src/Totp.php';
use Minitotp\Totp;

$secret = Totp::generateSecret();                                  // 32 位 base32
$uri    = Totp::buildOtpauthUri('MySite', 'user@example.com', $secret);
$code   = Totp::calcTotp($secret);                                 // 当前 6 位
$ok     = Totp::verifyCode($code, $secret);                        // true

echo $uri, PHP_EOL, $code, ' ', $ok ? 'ok' : 'fail', PHP_EOL;
```

## 3. 四个方法

| 方法 | 参数 | 返回 | 说明 |
|---|---|---|---|
| `Totp::generateSecret(int $bits = 160)` | 密钥位数 | `string`（32 位 base32） | 内部 `random_bytes(intdiv($bits+7,8))` |
| `Totp::buildOtpauthUri(string $issuer, string $account, string $secret, int $period = 30, int $digits = 6)` | — | `string` | 内部 `rawurlencode`（空格 → `%20`） |
| `Totp::calcTotp(string $secretB32, ?int $ts = null, int $period = 30, int $digits = 6)` | `$ts` unix **秒**；`null` 或 `<=0` 取当前 | `string` | 算码 |
| `Totp::verifyCode(string $inputCode, string $secretB32, int $window = 1, int $period = 30, int $digits = 6, ?int $ts = null)` | — | `bool` | ±1 时间片容错，内部 `hash_equals` 常量时间比较 |

PHP 特有的四个点：

1. **`hash_hmac` 第四个参数必须传 `true`**，否则拿到的是 40 位十六进制字符串，截出来的码全错。
2. **转义要用 `rawurlencode` 不是 `urlencode`**：后者把空格转成 `+`，扫码方不按表单解码，验证器里的账号名就乱了。库内部已用对，别自己再拼 URI。
3. **`pack('J', $step)`** 是 64 位大端（PHP 5.6.3+ 才有）；基线 8.0 环境都是 64 位。
4. **二维码不内置**：服务端用 `endroid/qr-code`，或把 URI 交给前端 `qrcode.js`。

## 4. 恢复码（绑定成功页必须给）

绑定成功页必须同时给 10 个一次性恢复码，SDK 直接提供生成/哈希/校验，不用自己造：

```php
$codes = Totp::generateRecoveryCodes();                    // 默认 10 个 × 10 位
$db->save($uid, Totp::hashRecoveryCodes($codes));          // 落库只存 SHA-256
$hit = Totp::verifyRecoveryCode($input, $storedHashes);    // 命中返回那条 hash，否则 null
```

- 生成的明文码**只给用户看一次**，服务端只留哈希；丢了就重新生成一整组。
- 命中后用返回的那条哈希把 `used_at` 标上，**只作废这一条**，不要整批清空。
- 表结构与配套规则（一次性、限流、登录页入口）见 [integrate.md 第 5 节](integrate.md#5-恢复码绑定成功页必须给硬要求)。

## 5. 落库怎么存（PHP 差异部分）

字段定义看 [integrate.md 第 3 节](integrate.md#3-用户表三个字段唯一口径)。

```php
function checkLogin(PDO $pdo, array $user, string $inputCode): bool
{
    if ((int) $user['totp_enabled'] === 0) {
        return true;                                   // 没开二次验证
    }
    $secret = decrypt($user['totp_secret']);           // 你实现的解密
    if (!Totp::verifyCode($inputCode, $secret, 1)) {
        return false;
    }
    $step = intdiv(time(), 30);                        // 用 time()（wall clock 秒）
    if ($step <= (int) $user['totp_last_step']) {
        return false;                                  // 同一个码第二次用
    }
    $stmt = $pdo->prepare('UPDATE users SET totp_last_step = ? WHERE id = ?');
    $stmt->execute([$step, $user['id']]);
    return true;
}
```

- 用 `time()`，不要用 `microtime(true)`（浮点，`intdiv()` 会报 TypeError）。
- 从库里读出来的 `totp_secret` 建议 `trim()`；本类解码时也会忽略空格和 `=`。

## 6. 常见错误

| 现象 | 原因 | 解决 |
|---|---|---|
| `Class "Minitotp\Totp" not found` | 没引入文件 / autoload 没配对 | `require` 那个文件，或配 PSR-4 到 `src/` |
| 码永远不对 | `hash_hmac(..., true)` 少了 `true`；或自己拼了 URI | 用库的方法，别自己实现 |
| 验证器里的账号名乱码 | 用了 `urlencode`（空格变 `+`） | 用 `Totp::buildOtpauthUri` |
| `intdiv()` 报 TypeError | 传了 `microtime(true)` 浮点 | 传 `time()` 整数 |
| 密文被截断、老用户全挂 | 字段是 `VARCHAR(32)` | 用 `VARCHAR(128)` |
| 报函数不存在 | PHP < 8.0 | 升级 PHP（本库用到 `str_contains`、`?int`） |

## 7. 版本与仓库

- 版本：**0.4.0**（未发 Packagist；源码 `TOTP-SDK/sdk/php/`）
- 文件：`src/Totp.php`（约 130 行）、`test/check-vectors.php`、`composer.json`
- 测试：读 `TOTP-SDK/sdk/test-vectors.json`（与 Python / Node / Go / Ruby / Java 同一份基准），42 项全过
- 仓库：[GitHub](https://github.com/Andy8-jing/minitotp) ｜ 国内镜像 [Gitee](https://gitee.com/andy_jing/minitotp)
- 问题反馈：[Issues](https://github.com/Andy8-jing/minitotp/issues)
