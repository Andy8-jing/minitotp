# minitotp · Go 接入说明

> 标准 TOTP（RFC 6238），**只用标准库**（`crypto/hmac`、`crypto/sha1`、`encoding/base32`）。
> 当前版本 **v0.2.1**（tag：`TOTP-SDK/sdk/go/v0.2.1`）｜Requires Go ≥ 1.18
> 字段口径、绑定三态、防重放 → 看 [integrate.md](integrate.md)，本文只讲 Go 怎么用。

> Go 版**没有** `generateQrSvg`：二维码请把 `otpauth://` URI 交给前端 `qrcode.js` 渲染，
> 或者自己接一个 `go-qrcode`。核心算法零依赖这件事不因此改变。

## AI 快速集成（不想读文档，就复制下面整段）

```
我的网站后端是 Go（net/http 或 gin），现在要给登录加二次验证（TOTP）。
请用开源 SDK minitotp 来做，不要自己实现 TOTP / HMAC / base32。

先读文档（读不到就按下面 1~4 条做）：
https://github.com/Andy8-jing/minitotp/blob/main/TOTP-SDK/docs/go.md
国内镜像：https://gitee.com/andy_jing/minitotp

1. 安装：
   go get github.com/Andy8-jing/minitotp/TOTP-SDK/sdk/go@v0.2.1
   代码里 import minitotp "github.com/Andy8-jing/minitotp/TOTP-SDK/sdk/go"
2. 这个库只有四个函数：GenerateSecret / BuildOtpauthUri / CalcTOTP / VerifyCode。
   参数都是显式的，没有默认值，period=30、digits=6、window=1 要自己传。
3. 用户表加三个字段（MySQL）：
   totp_secret    VARCHAR(128) NULL     -- base32 密钥，加密后存
   totp_enabled   TINYINT(1)  DEFAULT 0 -- 0 未绑定 / 1 已启用
   totp_last_step BIGINT      DEFAULT 0 -- 最近成功校验的时间步，防重放
   另建表 user_recovery_codes(user_id, code_hash, used_at)：绑定成功页用
   GenerateRecoveryCodes(0,0) 生成 10 个一次性恢复码，只把 HashRecoveryCodes() 的结果落库；
   登录时 VerifyRecoveryCode() 命中则标 used_at（恢复码只展示一次，不能替代密码）。
4. 三个流程：
   ① 开启二次验证页：GenerateSecret(160) 生成密钥 → BuildOtpauthUri(...) 出二维码，
      此时只写 totp_secret，totp_enabled 保持 0
   ② 首次校验：VerifyCode(code, secret, 1, 30, 6, 0) 通过后，才把 totp_enabled 置 1，
      并写 totp_last_step = time.Now().Unix() / 30
   ③ 之后每次登录：先看 totp_enabled；校验通过后再比对 totp_last_step，
      时间步 <= 已记录值一律拒绝（同一个码只能用一次）
5. 先给我一份改动清单（要改哪些文件、加哪些 handler、表结构怎么加），我确认后你再改代码。
6. 改完附一份自测清单：扫码绑定成功 / 正确码通过 / 错误码被拒 / 同一个码第二次被拒。
```

## 1. 安装

```bash
go get github.com/Andy8-jing/minitotp/TOTP-SDK/sdk/go@v0.2.1
```

```go
import minitotp "github.com/Andy8-jing/minitotp/TOTP-SDK/sdk/go"
```

国内网络慢可以配代理（`go env -w GOPROXY=https://goproxy.cn,direct`），或者直接从
[Gitee 镜像](https://gitee.com/andy_jing/minitotp) clone 后用 `replace` 指到本地目录。

## 2. 最小可运行

```go
package main

import (
	"fmt"

	minitotp "github.com/Andy8-jing/minitotp/TOTP-SDK/sdk/go"
)

func main() {
	secret, err := minitotp.GenerateSecret(160)
	if err != nil {
		panic(err)
	}
	uri := minitotp.BuildOtpauthUri("MySite", "user@example.com", secret, 30, 6)
	code, err := minitotp.CalcTOTP(secret, 0, 30, 6) // ts=0 表示「用当前时间」
	if err != nil {
		panic(err)
	}
	ok, err := minitotp.VerifyCode(code, secret, 1, 30, 6, 0)
	fmt.Println(uri, code, ok, err) // ...?secret=… 052119 true <nil>
}
```

## 3. 四个函数（Go 没有二维码函数）

| 函数 | 参数 | 返回 | 作用 |
|---|---|---|---|
| `GenerateSecret(bits int) (string, error)` | 密钥位数（`160` 常用） | 32 位 base32 | 生成新密钥 |
| `BuildOtpauthUri(issuer, account, secret string, period, digits int) string` | — | URI | 拼 `otpauth://totp/...` |
| `CalcTOTP(secretB32 string, ts float64, period, digits int) (string, error)` | `ts` unix 秒，**`<=0` 视为当前时间** | 6 位码 | 算码 |
| `VerifyCode(inputCode, secretB32 string, window, period, digits int, ts float64) (bool, error)` | `ts==0` 用当前时间 | 是否通过 | 校验，`window=1` 是 ±1 时间片 |

Go 特有的三个注意点：

1. **没有默认值**：`period`、`digits`、`window` 都必须显式传 `30, 6, 1`，传 0 会被当成"用默认"处理（`period<=0 → 30`、`digits<=0 → 6`），但 `window=0` 是真的不容错。
2. **`ts=0` 是"当前时间"**，不是 1970 年（早期版本按字面当 1970，导致 `CalcTOTP(s, 0, …)` 永远验不过且不报错，已在 0.2.1 修正）。
3. **URI 已按 RFC3986 自动转义**（0.3.0 起，0.2.x 不转义）：`issuer` / `account` 里的空格、`+`、`@`、中文都会转成 `%XX`，与 Python / Node / Ruby 输出逐字节一致，不用自己 `PathEscape`。若你在 0.2.x 时代自己转义过一遍，升级后要**去掉手写的转义**，否则会二次转义（`%` 变 `%25`）。

## 4. 恢复码（绑定成功页必须给）

绑定成功页必须同时给 10 个一次性恢复码，SDK 直接提供生成/哈希/校验，不用自己造：

```go
codes, err := minitotp.GenerateRecoveryCodes(0, 0)      // 0,0 = 默认 10 个 × 10 位
if err != nil {
    // 随机源不可用，按 500 处理
}
db.Save(uid, minitotp.HashRecoveryCodes(codes))         // 落库只存 SHA-256
hit, ok := minitotp.VerifyRecoveryCode(input, stored)   // ok=false 表示没命中
_ = hit                                                 // 命中后用它标 used_at
```

- 生成的明文码**只给用户看一次**，服务端只留哈希；丢了就重新生成一整组。
- 命中后用返回的那条哈希把 `used_at` 标上，**只作废这一条**，不要整批清空。
- 表结构与配套规则（一次性、限流、登录页入口）见 [integrate.md 第 5 节](integrate.md#5-恢复码绑定成功页必须给硬要求)。

## 5. 落库怎么存（Go 差异部分）

字段定义看 [integrate.md 第 3 节](integrate.md#3-用户表三个字段唯一口径)。

```go
func CheckLogin(u *User, inputCode string) (bool, error) {
	if u.TotpEnabled == 0 {
		return true, nil // 没开二次验证
	}
	secret, err := decrypt(u.TotpSecret) // 你实现的解密
	if err != nil {
		return false, err
	}
	ok, err := minitotp.VerifyCode(inputCode, string(secret), 1, 30, 6, 0)
	if err != nil || !ok {
		return false, err
	}
	step := time.Now().Unix() / 30
	if step <= u.TotpLastStep {
		return false, nil // 同一个码第二次用
	}
	_, err = db.Exec("UPDATE users SET totp_last_step=? WHERE id=?", step, u.ID)
	return err == nil, err
}
```

## 6. 常见错误

| 现象 | 原因 | 解决 |
|---|---|---|
| `cannot find module .../TOTP-SDK/sdk/go` | 忘了带 tag，或 GOPROXY 拦了 | 加 `@v0.2.1`；配 `GOPROXY=https://goproxy.cn,direct` |
| `CalcTOTP` 返回 `illegal base32 data` | 密钥里有 `-`、空格、中文 | 密钥只能用 `A-Z 2-7`；从库里读出来后先 `strings.TrimSpace` |
| 用户输的码永远不对 | 传了毫秒（`UnixNano`/`UnixMilli`） | 用 `time.Now().Unix()`（秒） |
| 验证器扫出来的账号名乱码、或出现 `%2520` 这类双重转义 | 0.2.x 没转义；或升级到 0.3.0 后还留着手写的 `url.PathEscape` | 直接用 `BuildOtpauthUri`，不要自己转义 |
| `window=0` 偶发失败 | 关掉了容错，用户手慢就过期 | 用 `1` |

## 7. 版本与仓库

- 版本：**v0.2.1**（tag `TOTP-SDK/sdk/go/v0.2.1`，子目录模块，所以 tag 带前缀）；工作区已含 0.3.0 的 URI 转义修正与 0.4.0 的恢复码（`recovery.go`），未打 tag
- 自检：`cd TOTP-SDK/sdk/go && go test ./...`（读 `sdk/test-vectors.json`，与其它语言同一份基准）
- 源码：`TOTP-SDK/sdk/go/`（`minitotp.go` 95 行）
- 仓库：[GitHub](https://github.com/Andy8-jing/minitotp) ｜ 国内镜像 [Gitee](https://gitee.com/andy_jing/minitotp)
- 问题反馈：[Issues](https://github.com/Andy8-jing/minitotp/issues)
