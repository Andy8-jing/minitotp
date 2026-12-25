# minitotp · PHP 接入说明（⏳ 计划中）

> 标准 TOTP（RFC 6238），计划**只用 PHP 内置函数**（`hash_hmac`、`random_bytes`），不引 Composer 依赖。
> 目标基线 **PHP 8.0+**｜状态：**尚未发布**，接口在 0.3.0 落地时可能微调，现在还不能安装。

> ⚠️ 本页是规划稿。第 2 节的示例代码**现在跑不起来**（包还没上 Packagist），发布后本提示会删掉。
> 字段口径、绑定三态、防重放 → 看 [integrate.md](integrate.md)。

## AI 快速集成（发布后再复制这段）

```
我的网站后端是 PHP（Laravel / ThinkPHP / 原生都行），现在要给登录加二次验证（TOTP）。
请用开源 SDK minitotp 来做，不要自己实现 TOTP / HMAC / base32。

先读文档：
https://github.com/Andy8-jing/minitotp/blob/main/TOTP-SDK/docs/php.md
国内镜像：https://gitee.com/andy_jing/minitotp

1. 安装：composer require andy8-jing/minitotp
2. 这个库只有四个静态方法：Minitotp\Totp::generateSecret() /
   buildOtpauthUri() / calcTotp() / verifyCode()。零第三方依赖（二维码不内置）。
3. 用户表加三个字段（MySQL）：
   totp_secret    VARCHAR(128) NULL     -- base32 密钥，加密后存
   totp_enabled   TINYINT(1)  DEFAULT 0 -- 0 未绑定 / 1 已启用
   totp_last_step BIGINT      DEFAULT 0 -- 最近成功校验的时间步，防重放
4. 三个流程：
   ① 开启二次验证：Totp::generateSecret() → Totp::buildOtpauthUri() 出二维码，
      只写 totp_secret，totp_enabled 保持 0
   ② 首次校验：Totp::verifyCode($code, $secret, 1) 通过后，才把 totp_enabled 置 1，
      并写 totp_last_step = intdiv(time(), 30)
   ③ 之后每次登录：先看 totp_enabled；校验通过后比对 totp_last_step，
      时间步 <= 已记录值一律拒绝
5. 先给我改动清单（迁移文件 / 模型 / 控制器 / 路由各改什么），我确认后再改代码。
6. 改完附自测清单：扫码绑定成功 / 正确码通过 / 错误码被拒 / 同一个码第二次被拒。
```

## 1. 安装（发布后）

```bash
composer require andy8-jing/minitotp
```

命名空间 `Minitotp\`，主类 `Minitotp\Totp`，PSR-4 自动加载，不依赖任何扩展。

## 2. 最小示例（预告）

```php
<?php
require __DIR__ . '/vendor/autoload.php';

use Minitotp\Totp;

$secret = Totp::generateSecret();                                  // 32 位 base32
$uri    = Totp::buildOtpauthUri('MySite', 'user@example.com', $secret);
$code   = Totp::calcTotp($secret);                                 // 当前 6 位
$ok     = Totp::verifyCode($code, $secret);                        // true

echo $uri, "\n", $code, ' ', var_export($ok, true), "\n";
```

## 3. 四个方法

| 方法 | 参数 | 返回 | 说明 |
|---|---|---|---|
| `Totp::generateSecret()` | — | `string`（32 位 base32） | 内部 `random_bytes(20)` |
| `Totp::buildOtpauthUri($issuer, $account, $secret)` | 站点名 / 账号 / 密钥 | `string` | 默认 period=30、digits=6，可加参数覆盖 |
| `Totp::calcTotp($secret, $ts = null)` | `$ts` unix **秒**，`null` 取当前 | `string` | 算码 |
| `Totp::verifyCode($code, $secret, $window = 1)` | — | `bool` | ±1 时间片容错 |

PHP 特有的三个点：

1. **PHP 没有 base32**（`base64_encode` 是另一套编码），库内自带编解码。
2. **32 位 PHP 的溢出坑**：截断后取 4 字节要用 `unpack('N', ...)` 并按无符号处理，再 `% 10**6`；
   如果你还在 32 位环境（老虚拟主机），建议直接升级——库会按 64 位优化但仍兼容。
3. **二维码不内置**：服务端出图请用 `endroid/qr-code`，或把 URI 交给前端 `qrcode.js`。

## 4. 落库怎么存（PHP 差异部分）

字段定义看 [integrate.md 第 3 节](integrate.md#3-用户表三个字段唯一口径)。

```php
use Minitotp\Totp;

function checkLogin(array $user, string $inputCode): bool {
    if ((int)$user['totp_enabled'] === 0) return true;      // 没开二次验证

    $secret = decrypt($user['totp_secret']);                // 你实现的解密
    if (!Totp::verifyCode($inputCode, $secret, 1)) return false;

    $step = intdiv(time(), 30);
    if ($step <= (int)$user['totp_last_step']) return false; // 同一个码第二次用
    db()->prepare('UPDATE users SET totp_last_step = ? WHERE id = ?')
        ->execute([$step, $user['id']]);
    return true;
}
```

- 用 `intdiv()` 而不是 `floor(time()/30)`，避免浮点数比较。
- 从数据库读出来的 `totp_enabled` / `totp_last_step` 常是 `string`，比较前先转 `int`。

## 5. 常见错误（预判）

| 现象 | 原因 | 解决 |
|---|---|---|
| 码永远不对 | 用了 `date('U')` 的字符串/毫秒，或服务器时区无所谓但时钟不准 | 用 `time()`（秒）；开 NTP |
| 校验偶尔通过又失败 | 32 位平台整数溢出 | 升级 64 位 PHP，或确认用的是库的 64 位分支 |
| 密文被截断、老用户全挂 | 字段是 `VARCHAR(32)` | 用 `VARCHAR(128)` |
| `Class "Minitotp\Totp" not found` | 没跑 `composer dump-autoload` 或 vendor 没提交 | 执行 `composer install && composer dump-autoload` |

## 6. 版本与仓库

- 状态：**规划中**，0.3.0 与 Java / Ruby 版一起发
- 计划目录：`TOTP-SDK/sdk/php/`（`src/Totp.php` + `src/Base32.php` + `composer.json` + `tests/`）
- 仓库：[GitHub](https://github.com/Andy8-jing/minitotp) ｜ 国内镜像 [Gitee](https://gitee.com/andy_jing/minitotp)
