# minitotp · Node.js 接入说明

> 标准 TOTP（RFC 6238），**只用 Node 内置模块**（`crypto`），无运行时依赖（二维码除外，可选）。
> 当前版本 **0.2.1**｜Requires Node.js ≥ 12（用到 BigInt）
> 字段口径、绑定三态、防重放 → 看 [integrate.md](integrate.md)，本文只讲 Node 怎么用。

> ⚠️ **npm 包尚未上线**（账号注册受限）。现在请用下面第 1 节的本地目录方式安装，
> 等 `npm publish` 之后本文会改成 `npm install minitotp`。

## AI 快速集成（不想读文档，就复制下面整段）

```
我的网站后端是 Node.js（Express），现在要给登录加二次验证（TOTP）。
请用开源 SDK minitotp 来做，不要自己实现 TOTP / HMAC / base32。

先读文档（读不到就按下面 1~4 条做）：
https://github.com/Andy8-jing/minitotp/blob/main/TOTP-SDK/docs/nodejs.md
国内镜像：https://gitee.com/andy_jing/minitotp

1. 安装（npm 包还没上线，用本地目录装）：
   git clone https://gitee.com/andy_jing/minitotp.git
   npm install ./minitotp/TOTP-SDK/sdk/nodejs
2. 这个库只有五个函数：generateSecret / buildOtpauthUri / generateQrSvg /
   calcTOTP / verifyCode。只用 Node crypto，不需要再引入其它依赖
   （二维码需要额外装 qrcode-svg，可选）。
3. 用户表加三个字段（MySQL）：
   totp_secret    VARCHAR(128) NULL     -- base32 密钥，加密后存
   totp_enabled   TINYINT(1)  DEFAULT 0 -- 0 未绑定 / 1 已启用
   totp_last_step BIGINT      DEFAULT 0 -- 最近成功校验的时间步，防重放
   另建表 user_recovery_codes(user_id, code_hash, used_at)：绑定成功页用
   generateRecoveryCodes() 生成 10 个一次性恢复码，只把 hashRecoveryCodes() 的结果落库；
   登录时 verifyRecoveryCode() 命中则标 used_at（恢复码只展示一次，不能替代密码）。
4. 三个流程：
   ① 开启二次验证页：generateSecret() 生成密钥 → buildOtpauthUri() 出二维码，
      此时只写 totp_secret，totp_enabled 保持 0
   ② 首次校验：verifyCode(code, secret, 1) 通过后，才把 totp_enabled 置 1，
      并写 totp_last_step = Math.floor(Date.now() / 1000 / 30)
   ③ 之后每次登录：先看 totp_enabled；校验通过后再比对 totp_last_step，
      时间步 <= 已记录值一律拒绝（同一个码只能用一次）
5. 先给我一份改动清单（要改哪些文件、加哪些路由、表结构怎么加），我确认后你再改代码。
6. 改完附一份自测清单：扫码绑定成功 / 正确码通过 / 错误码被拒 / 同一个码第二次被拒。
```

## 1. 安装

```bash
# ① 拿到源码（任选一个）
git clone https://gitee.com/andy_jing/minitotp.git        # 国内快
# git clone https://github.com/Andy8-jing/minitotp.git

# ② 在你自己项目根目录装
npm install ./minitotp/TOTP-SDK/sdk/nodejs

# ③ 需要后端直接出 SVG 二维码时（可选）
npm install qrcode-svg
```

这样 `require("minitotp")` 就能拿到（`package.json` 里的 `name` 就是 `minitotp`）。

不想装包也行：把 `sdk/nodejs/minitotp.js` 和 `base32.js` **两个文件**一起复制进项目，用相对路径 `require("./lib/minitotp")`——少一个就报 `Cannot find module`。

## 2. 最小可运行

```js
const totp = require("minitotp");

const secret = totp.generateSecret();                              // 32 位 base32
const uri = totp.buildOtpauthUri("MySite", "user@example.com", secret);  // 二维码内容
const code = totp.calcTOTP(secret);                                // 当前这 30 秒的 6 位码

console.log(uri);
console.log(code, totp.verifyCode(code, secret));                  // 形如 094245 true（每次不同）
```

## 3. 基础五个函数

| 函数 | 参数 | 返回 | 作用 |
|---|---|---|---|
| `generateSecret(bits = 160)` | 密钥位数 | `string`（32 位 base32） | 生成新密钥，落库前加密 |
| `buildOtpauthUri(issuer, account, secret, period = 30, digits = 6)` | — | `string` | 拼 `otpauth://totp/...` |
| `generateQrSvg(uri)` | URI | `string`（SVG 文本） | 出二维码，需 `qrcode-svg` |
| `calcTOTP(secretB32, ts = 当前秒, period = 30, digits = 6)` | `ts` 是 **unix 秒** | `string` | 算某时刻的码 |
| `verifyCode(inputCode, secretB32, window = 1, period = 30, digits = 6, now = 当前秒)` | `now` 是 **unix 秒** | `boolean` | 校验，容忍 ±1 时间片 |

两个坑：
- 时间全部是**秒**，传 `Date.now()`（毫秒）会算出完全随机的码。
- 校验函数的第六个参数叫 **`now`**（Python 叫 `ts`），别记混。

## 4. 恢复码（绑定成功页必须给）

绑定成功页必须同时给 10 个一次性恢复码，SDK 直接提供生成/哈希/校验，不用自己造：

```js
const { generateRecoveryCodes, hashRecoveryCodes, verifyRecoveryCode } = require("minitotp");

const codes = generateRecoveryCodes();                 // 只在这一刻展示给用户
db.save(uid, hashRecoveryCodes(codes));                // 落库只存 SHA-256
const hit = verifyRecoveryCode(userInput, storedHashes);  // 命中返回那条 hash，否则 null
```

- 生成的明文码**只给用户看一次**，服务端只留哈希；丢了就重新生成一整组。
- 命中后用返回的那条哈希把 `used_at` 标上，**只作废这一条**，不要整批清空。
- 表结构与配套规则（一次性、限流、登录页入口）见 [integrate.md 第 5 节](integrate.md#5-恢复码绑定成功页必须给硬要求)。

## 5. 落库怎么存（Node 差异部分）

字段定义看 [integrate.md 第 3 节](integrate.md#3-用户表三个字段唯一口径)。

```js
const totp = require("minitotp");

async function checkLogin(user, inputCode) {
  if (!user.totp_enabled) return true;                 // 没开二次验证

  const secret = decrypt(user.totp_secret);            // 你实现的解密
  if (!totp.verifyCode(inputCode, secret, 1)) return false;

  const step = Math.floor(Date.now() / 1000 / 30);
  if (step <= user.totp_last_step) return false;       // 同一个码第二次用
  await db.query("UPDATE users SET totp_last_step = ? WHERE id = ?", [step, user.id]);
  return true;
}
```

`totp_last_step` 用 `BIGINT` 存整数，别存毫秒时间戳（`Number` 能装下，但对不齐）。

## 6. 常见错误

| 现象 | 原因 | 解决 |
|---|---|---|
| `Cannot find module 'minitotp'` | 装到了子目录（如 `demo-site/`） | 在**项目根**执行 `npm install ./…/sdk/nodejs` |
| `Cannot find module 'base32'` | 手动复制时只拿了 `minitotp.js` | 两个文件都要（`minitotp.js` + `base32.js`） |
| `缺少可选依赖 qrcode-svg` | 用了 `generateQrSvg` 没装依赖 | `npm install qrcode-svg` |
| 码永远是错的 | 传了毫秒时间戳，或服务器时间不准 | 传秒；开 NTP |
| `BigInt` 相关报错 | Node < 12 | 升级 Node（建议 16 LTS 以上） |

## 7. 版本与仓库

- 版本：**0.4.0**（npm 未上线，本地/tgz 安装）
- 源码：`TOTP-SDK/sdk/nodejs/`（`minitotp.js` 98 行 + `base32.js` 39 行）
- 自检：`cd TOTP-SDK/sdk/nodejs && node check-vectors.js`（读 `sdk/test-vectors.json`）
- 仓库：[GitHub](https://github.com/Andy8-jing/minitotp) ｜ 国内镜像 [Gitee](https://gitee.com/andy_jing/minitotp)
- 问题反馈：[Issues](https://github.com/Andy8-jing/minitotp/issues)
