# minitotp · Java 接入说明（⏳ 计划中）

> 标准 TOTP（RFC 6238），计划**只用 JDK 自带**（`javax.crypto.Mac`），不引 commons-codec。
> 目标基线 **Java 8+**｜状态：**尚未发布**，接口在 0.3.0 落地时可能微调，现在还不能安装。

> ⚠️ 本页是规划稿。第 2 节的示例代码**现在跑不起来**（包还没进仓库），等发布后本提示会删掉。
> 字段口径、绑定三态、防重放 → 看 [integrate.md](integrate.md)。

## AI 快速集成（发布后再复制这段）

```
我的后台是 Java（Spring Boot），现在要给登录加二次验证（TOTP）。
请用开源 SDK minitotp 来做，不要自己实现 TOTP / HMAC / base32。

先读文档：
https://github.com/Andy8-jing/minitotp/blob/main/TOTP-SDK/docs/java.md
国内镜像：https://gitee.com/andy_jing/minitotp

1. 依赖（Maven）：
   <dependency>
     <groupId>io.github.andy8-jing</groupId>
     <artifactId>minitotp</artifactId>
     <version>0.3.0</version>
   </dependency>
2. 这个库只有四个静态方法：Totp.generateSecret() / Totp.buildOtpauthUri(...) /
   Totp.calcTotp(...) / Totp.verifyCode(...)。零第三方依赖（二维码不内置）。
3. 用户表加三个字段（MySQL）：
   totp_secret    VARCHAR(128) NULL     -- base32 密钥，加密后存
   totp_enabled   TINYINT(1)  DEFAULT 0 -- 0 未绑定 / 1 已启用
   totp_last_step BIGINT      DEFAULT 0 -- 最近成功校验的时间步，防重放
4. 三个流程：
   ① 开启二次验证：Totp.generateSecret() → Totp.buildOtpauthUri() 出二维码，
      只写 totp_secret，totp_enabled 保持 0
   ② 首次校验：Totp.verifyCode(code, secret, 1) 通过后，才把 totp_enabled 置 1，
      并写 totp_last_step = System.currentTimeMillis() / 1000 / 30
   ③ 之后每次登录：先看 totp_enabled；校验通过后比对 totp_last_step，
      时间步 <= 已记录值一律拒绝
5. 先给我改动清单（Entity / Mapper / Service / Controller 各改什么），我确认后再改代码。
6. 改完附自测清单：扫码绑定成功 / 正确码通过 / 错误码被拒 / 同一个码第二次被拒。
```

## 1. 安装（发布后）

```xml
<dependency>
  <groupId>io.github.andy8-jing</groupId>
  <artifactId>minitotp</artifactId>
  <version>0.3.0</version>
</dependency>
```

包名（Java 不允许连字符）：`io.github.andy8jing.minitotp`，主类 `Totp`。
Maven Central 走通之前，先用 JitPack 过渡（仓库打 tag 即可拉取）。

## 2. 最小示例（预告）

```java
import io.github.andy8jing.minitotp.Totp;

public class Demo {
    public static void main(String[] args) {
        String secret = Totp.generateSecret();                          // 32 位 base32
        String uri = Totp.buildOtpauthUri("MySite", "user@example.com", secret);
        String code = Totp.calcTotp(secret, System.currentTimeMillis() / 1000);
        boolean ok = Totp.verifyCode(code, secret);                     // true
        System.out.println(uri + "\n" + code + " " + ok);
    }
}
```

## 3. 四个方法

| 方法 | 参数 | 返回 | 说明 |
|---|---|---|---|
| `Totp.generateSecret()` | — | `String`（32 位 base32） | 内部 `SecureRandom` 取 20 字节 |
| `Totp.buildOtpauthUri(issuer, account, secret)` | 站点名 / 账号 / 密钥 | `String` | 另有 `(…, int period, int digits)` 重载 |
| `Totp.calcTotp(secret, ts)` | `long ts` = unix **秒** | `String` | `ts <= 0` 视为当前时间 |
| `Totp.verifyCode(code, secret)` | — | `boolean` | 默认 `window=1`，另有 `(code, secret, int window)` |

Java 特有的三个点：

1. **JDK 没有 base32**（`java.util.Base64` 只有 base64），库内自带 `Base32` 编解码，用法不用管。
2. **时间用 `long` 秒**：`System.currentTimeMillis() / 1000`，别直接传毫秒。
3. **二维码不内置**：需要服务端出图请自己接 zxing（`com.google.zxing:core`），或把 URI 交给前端 `qrcode.js`。

## 4. 落库怎么存（Java 差异部分）

字段定义看 [integrate.md 第 3 节](integrate.md#3-用户表三个字段唯一口径)。

```java
public boolean checkLogin(User u, String inputCode) {
    if (u.getTotpEnabled() == 0) return true;          // 没开二次验证

    String secret = crypto.decrypt(u.getTotpSecret());  // 你自己实现的解密
    if (!Totp.verifyCode(inputCode, secret, 1)) return false;

    long step = System.currentTimeMillis() / 1000 / 30;
    if (step <= u.getTotpLastStep()) return false;      // 同一个码第二次用
    userMapper.updateLastStep(u.getId(), step);
    return true;
}
```

实体字段类型建议：`totp_secret` → `String`，`totp_enabled` → `Integer`（或 `Boolean` + 自定义 TypeHandler），
`totp_last_step` → `Long`。

## 5. 常见错误（预判）

| 现象 | 原因 | 解决 |
|---|---|---|
| 码永远不对 | 传了毫秒时间戳 | 用 `System.currentTimeMillis() / 1000` |
| 服务器集群里偶尔错 | 某台机器时钟漂移 | 开 NTP / chrony，容器里注意宿主时间 |
| 密文被截断 | 按"32 位"给了 `VARCHAR(32)` | 字段用 `VARCHAR(128)`，密文比明文长 |
| `NoClassDefFoundError` | 用了 shade/assembly 但没打进去 | 直接依赖，不要在 uber-jar 里 exclude |

## 6. 版本与仓库

- 状态：**规划中**，0.3.0 与 PHP / Ruby 版一起发
- 计划目录：`TOTP-SDK/sdk/java/`（`Totp.java` + `Base32.java` + JUnit5 测试）
- 仓库：[GitHub](https://github.com/Andy8-jing/minitotp) ｜ 国内镜像 [Gitee](https://gitee.com/andy_jing/minitotp)
