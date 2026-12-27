# minitotp · Java 接入说明

> 标准 TOTP（RFC 6238），**零依赖**（只用 JDK 自带的 `javax.crypto.Mac`、`java.security.SecureRandom`）。
> 版本 **0.4.0**｜Requires Java 8+（用 `javac --release 8` 编译验证，跑在 JDK 17 上通过全部 60 项测试向量）
> 状态：**已发布到 Maven Central**（`io.github.andy8-jing:minitotp:0.4.0`，源码包/javadoc/签名齐全）。
> 字段口径、绑定三态、防重放 → 看 [integrate.md](integrate.md)，本文只讲 Java 怎么用。

## AI 快速集成（不想读文档，就复制下面整段）

```
我的网站后端是 Java（Spring Boot / 普通 Servlet），现在要给登录加二次验证（TOTP）。
请用开源 SDK minitotp 来做，不要自己实现 TOTP / HMAC / base32。

先读文档（读不到就按下面 1~4 条做）：
https://github.com/Andy8-jing/minitotp/blob/main/TOTP-SDK/docs/java.md
国内镜像：https://gitee.com/andy_jing/minitotp

1. 安装（已发布 Maven Central，直接加依赖，不用改源码）：
   <dependency>
     <groupId>io.github.andy8-jing</groupId>
     <artifactId>minitotp</artifactId>
     <version>0.4.0</version>
   </dependency>
   Gradle：implementation 'io.github.andy8-jing:minitotp:0.4.0'
2. 这个类只有四个静态方法：Totp.generateSecret / buildOtpauthUri / calcTotp / verifyCode。
   零依赖（javax.crypto），二维码不内置。
3. 用户表加三个字段（MySQL）：
   totp_secret    VARCHAR(128) NULL     -- base32 密钥，加密后存
   totp_enabled   TINYINT(1)  DEFAULT 0 -- 0 未绑定 / 1 已启用
   totp_last_step BIGINT      DEFAULT 0 -- 最近成功校验的时间步，防重放
   另建表 user_recovery_codes(user_id, code_hash, used_at)：绑定成功页用
   Totp.generateRecoveryCodes() 生成 10 个一次性恢复码，只把 Totp.hashRecoveryCodes() 的结果落库；
   登录时 Totp.verifyRecoveryCode() 命中则标 used_at（恢复码只展示一次，不能替代密码）。
4. 三个流程：
   ① 开启二次验证：Totp.generateSecret() → Totp.buildOtpauthUri() 出二维码，
      只写 totp_secret，totp_enabled 保持 0
   ② 首次校验：Totp.verifyCode(code, secret) 通过后，才把 totp_enabled 置 1，
      并写 totp_last_step = System.currentTimeMillis() / 1000 / 30
   ③ 之后每次登录：先看 totp_enabled；校验通过后比对 totp_last_step，
      时间步 <= 已记录值一律拒绝
5. 先给我改动清单（entity / mapper / controller 各改什么），我确认后再改代码。
6. 改完附自测清单：扫码绑定成功 / 正确码通过 / 错误码被拒 / 同一个码第二次被拒。
```

## 1. 安装

已在 Maven Central 上（`io.github.andy8-jing:minitotp:0.4.0`，2026-12 发布，含 `-sources.jar` / `-javadoc.jar` / `.asc` 签名）。三种方式任选：

```xml
<!-- 方式一：直接依赖（推荐） -->
<dependency>
  <groupId>io.github.andy8-jing</groupId>
  <artifactId>minitotp</artifactId>
  <version>0.4.0</version>
</dependency>
```
```groovy
// Gradle
implementation 'io.github.andy8-jing:minitotp:0.4.0'
```

```bash
# 方式二：直接编译源码（不装任何构建工具，只要 JDK）
git clone https://gitee.com/andy_jing/minitotp.git
cd minitotp/TOTP-SDK/sdk/java
javac --release 8 -d out $(find src/main -name '*.java')
jar cf minitotp-0.4.0.jar -C out .
# 然后把 minitotp-0.4.0.jar 加进你的 classpath
```

```bash
# 方式三：把 Totp.java 一个文件拷进你的工程源码树（最省事，注意包名）
# src/main/java/io/github/andy8jing/minitotp/Totp.java
```

> 注意坐标里 groupId 是 `io.github.andy8-jing`（连字符，与 Central 命名空间一致），
> Java 包名仍是 `io.github.andy8jing.minitotp`（无连字符）。

自检（跑共用测试向量 60 项，不需要 Maven / JUnit）：

```bash
cd TOTP-SDK/sdk/java
javac --release 8 -d /tmp/jout $(find src test -name '*.java')
java -cp /tmp/jout io.github.andy8jing.minitotp.VectorsCheck
```

## 2. 最小可运行

```java
import io.github.andy8jing.minitotp.Totp;

public class Demo {
    public static void main(String[] args) {
        String secret = Totp.generateSecret();                       // 32 位 base32
        String uri = Totp.buildOtpauthUri("MySite", "user@example.com", secret);
        String code = Totp.calcTotp(secret);                         // 当前 6 位
        boolean ok = Totp.verifyCode(code, secret);                  // true

        System.out.println(uri);
        System.out.println(code + " " + ok);
    }
}
```

## 3. 四个方法

| 方法 | 参数 | 返回 | 说明 |
|---|---|---|---|
| `Totp.generateSecret()` / `generateSecret(int bits)` | 密钥位数（<=0 → 160） | `String`（32 位 base32） | 内部 `SecureRandom` |
| `Totp.buildOtpauthUri(issuer, account, secret)` / `(…, period, digits)` | — | `String` | issuer/account 按 RFC3986 转义（空格 → `%20`） |
| `Totp.calcTotp(secret)` / `(secret, ts)` / `(secret, ts, period, digits)` | `ts` unix **秒**（`long`），`<=0` 取当前 | `String` | 算码 |
| `Totp.verifyCode(code, secret)` / `(code, secret, window)` / `(code, secret, window, period, digits, ts)` | `window` = ± 时间片 | `boolean` | 内部常量时间比较 |

Java 特有的四个点：

1. **`ts` 是 `long` 秒**：`System.currentTimeMillis()` 是毫秒，必须 `/1000`。传毫秒是最常见的错。
2. **`Mac.doFinal()` 返回 `byte[]`**，不要用 `MessageDigest` 走十六进制中转过一道（会变慢也容易错）。
3. **JDK 没有 base32**（`java.util.Base64` 是另一套编码），库内自带编解码，不用管。
4. **二维码不内置**：用 `com.google.zxing:core` 出图，或把 URI 交给前端 `qrcode.js`。

## 4. 恢复码（绑定成功页必须给）

绑定成功页必须同时给 10 个一次性恢复码，SDK 直接提供生成/哈希/校验，不用自己造：

```java
List<String> codes = Totp.generateRecoveryCodes();          // 默认 10 个 × 10 位
db.save(uid, Totp.hashRecoveryCodes(codes));                // 落库只存 SHA-256
String hit = Totp.verifyRecoveryCode(input, storedHashes);  // 命中返回那条 hash，否则 null
```

- 生成的明文码**只给用户看一次**，服务端只留哈希；丢了就重新生成一整组。
- 命中后用返回的那条哈希把 `used_at` 标上，**只作废这一条**，不要整批清空。
- 表结构与配套规则（一次性、限流、登录页入口）见 [integrate.md 第 5 节](integrate.md#5-恢复码绑定成功页必须给硬要求)。

## 5. 落库怎么存（Java 差异部分）

字段定义看 [integrate.md 第 3 节](integrate.md#3-用户表三个字段唯一口径)。

```java
public boolean checkLogin(User user, String inputCode) {
    if (user.getTotpEnabled() == 0) {
        return true;                                       // 没开二次验证
    }
    String secret = decrypt(user.getTotpSecret());         // 你实现的解密
    if (!Totp.verifyCode(inputCode, secret)) {
        return false;                                      // 默认 ±1 时间片
    }
    long step = System.currentTimeMillis() / 1000L / 30L;
    if (step <= user.getTotpLastStep()) {
        return false;                                      // 同一个码第二次用
    }
    user.setTotpLastStep(step);
    userMapper.updateById(user);
    return true;
}
```

- 数据库 `totp_enabled` 是 `TINYINT`、`totp_last_step` 是 `BIGINT`：MyBatis 里后者用 `Long`，别用 `Integer`（时间步已到 5×10⁷ 量级，将来还会涨）。
- 时区不用管：TOTP 用的是 unix 时间戳，和时区无关。

## 6. 常见错误

| 现象 | 原因 | 解决 |
|---|---|---|
| 码永远不对 | 传了毫秒（`System.currentTimeMillis()` 没 `/1000`） | 传秒；或用 `calcTotp(secret)` |
| `NoClassDefFoundError: javax/crypto/Mac` | 用了精简 JRE / Android 早期版本缺 JCE | 用标准 JDK；Android 需 API 26+ |
| `UnsupportedClassVersionError` | 项目 JDK 比编译产物低 | 本库是 `--release 8` 产物，JDK 8+ 都能跑 |
| 验证器里的账号乱码 | 自己拼 URI 时用了 `URLEncoder`（空格变 `+`） | 用 `Totp.buildOtpauthUri` |
| 密文被截断、老用户全挂 | 字段是 `VARCHAR(32)` | 用 `VARCHAR(128)` |
| `compile` 报 lambda/var 语法错 | 工程 source level 是 1.6/1.7 | 本库按 Java 8 语法写，最低 1.8 |

## 7. 版本与仓库

- 版本：**0.4.0**（已发 Maven Central；源码 `TOTP-SDK/sdk/java/`）
- 坐标：`io.github.andy8-jing:minitotp:0.4.0`（groupId 与 Central 命名空间一致；Java 包名仍为 `io.github.andy8jing.minitotp`）
- 文件：`src/main/java/io/github/andy8jing/minitotp/Totp.java`（约 250 行含注释）、`test/…/VectorsCheck.java`、`pom.xml`（无任何依赖）
- 测试：读 `TOTP-SDK/sdk/test-vectors.json`（与 Python / Node / Go / Ruby / PHP 同一份基准），60 项全过
- 仓库：[GitHub](https://github.com/Andy8-jing/minitotp) ｜ 国内镜像 [Gitee](https://gitee.com/andy_jing/minitotp)
- 问题反馈：[Issues](https://github.com/Andy8-jing/minitotp/issues)
