package io.github.andy8jing.minitotp;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * TOTP (RFC 6238) 后端 SDK —— 零依赖（只用 JDK 自带的 javax.crypto / java.security）。
 *
 * <p>JDK 标准库没有 base32，按 RFC4648 §6 自己实现；otpauth URI 的 issuer / account
 * 按 RFC3986 百分号转义（空格 → %20，不能用 URLEncoder：它把空格转成 "+"）。
 *
 * <p>口径与 Python / Node / Go / Ruby 版逐字节一致，共用 {@code sdk/test-vectors.json} 校验。
 */
public final class Totp {

    private static final char[] B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".toCharArray();
    private static final SecureRandom RANDOM = new SecureRandom();

    private Totp() {
    }

    /** 生成 base32 编码随机密钥（默认 160 bit = 32 位 base32）。 */
    public static String generateSecret() {
        return generateSecret(160);
    }

    /** 生成指定比特数的密钥（加密安全随机）。 */
    public static String generateSecret(int bits) {
        if (bits <= 0) {
            bits = 160;
        }
        byte[] buf = new byte[(bits + 7) / 8];
        RANDOM.nextBytes(buf);
        return base32Encode(buf);
    }

    /** 构造 otpauth://totp URI（period=30、digits=6 的正则版）。 */
    public static String buildOtpauthUri(String issuer, String account, String secret) {
        return buildOtpauthUri(issuer, account, secret, 30, 6);
    }

    /** 构造 otpauth://totp URI（二维码的内容）。 */
    public static String buildOtpauthUri(String issuer, String account, String secret, int period, int digits) {
        return "otpauth://totp/" + pct(issuer) + ":" + pct(account)
                + "?secret=" + secret
                + "&issuer=" + pct(issuer)
                + "&period=" + period
                + "&digits=" + digits
                + "&algorithm=SHA1";
    }

    /** 用当前时间算码。 */
    public static String calcTotp(String secretB32) {
        return calcTotp(secretB32, System.currentTimeMillis() / 1000L, 30, 6);
    }

    /** 用指定 unix 秒算 6 位码。 */
    public static String calcTotp(String secretB32, long ts) {
        return calcTotp(secretB32, ts, 30, 6);
    }

    /**
     * 算码。
     *
     * @param secretB32 base32 密钥
     * @param ts        unix <b>秒</b>；{@code <=0} 视为当前时间（与其它语言一致）
     * @param period    步长（{@code <=0} → 30）
     * @param digits    位数（{@code <=0} → 6）
     */
    public static String calcTotp(String secretB32, long ts, int period, int digits) {
        if (ts <= 0) {
            ts = System.currentTimeMillis() / 1000L;
        }
        if (period <= 0) {
            period = 30;
        }
        if (digits <= 0) {
            digits = 6;
        }
        byte[] key = base32Decode(secretB32);
        long step = ts / period;
        byte[] counter = new byte[8];
        for (int i = 7; i >= 0; i--) {          // 8 字节大端
            counter[i] = (byte) (step & 0xFF);
            step >>>= 8;
        }
        byte[] digest = hmacSha1(key, counter);
        int offset = digest[19] & 0x0F;         // 动态截断：末字节低 4 位当偏移
        int bin = ((digest[offset] & 0x7F) << 24)
                | ((digest[offset + 1] & 0xFF) << 16)
                | ((digest[offset + 2] & 0xFF) << 8)
                | (digest[offset + 3] & 0xFF);
        long mod = 1;
        for (int i = 0; i < digits; i++) {
            mod *= 10;
        }
        String s = Long.toString(bin % mod);
        StringBuilder sb = new StringBuilder();
        for (int i = s.length(); i < digits; i++) {
            sb.append('0');
        }
        return sb.append(s).toString();
    }

    /** 校验当前时间的码（±1 时间片容错）。 */
    public static boolean verifyCode(String inputCode, String secretB32) {
        return verifyCode(inputCode, secretB32, 1, 30, 6, 0);
    }

    /** 校验指定时间的码（±window 时间片容错）。 */
    public static boolean verifyCode(String inputCode, String secretB32, int window) {
        return verifyCode(inputCode, secretB32, window, 30, 6, 0);
    }

    /**
     * 校验验证码。
     *
     * @param window ±时间片容错数（0 = 不容错）
     * @param ts     unix 秒；{@code <=0} 用当前时间
     */
    public static boolean verifyCode(String inputCode, String secretB32,
                                     int window, int period, int digits, long ts) {
        if (inputCode == null) {
            return false;
        }
        if (ts <= 0) {
            ts = System.currentTimeMillis() / 1000L;
        }
        for (int i = -window; i <= window; i++) {
            // 常量时间比较，避免按位比较泄漏信息
            if (constantTimeEquals(calcTotp(secretB32, ts + (long) i * period, period, digits), inputCode.trim())) {
                return true;
            }
        }
        return false;
    }

    // ---------- 恢复码（一次性备用码）----------
    //
    // 口径与 Python / Node / Go / Ruby / PHP 版逐字节一致，共用 sdk/test-vectors.json 的 recovery 段。
    // 字符集 31 位：去掉 0/O/1/I/L 这些手抄易错字符；10 位码 ≈ 49.6 bit 熵；10 个一组。

    /** 恢复码字符集（无 0/O/1/I/L）。 */
    public static final String RECOVERY_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ";
    /** 单个恢复码长度。 */
    public static final int RECOVERY_CODE_LENGTH = 10;
    /** 每次绑定的恢复码个数。 */
    public static final int RECOVERY_CODE_COUNT = 10;

    /** 规范化用户输入的恢复码：去掉空格和连字符、统一大写。 */
    public static String normalizeRecoveryCode(String code) {
        if (code == null) {
            return "";
        }
        StringBuilder sb = new StringBuilder(code.length());
        for (int i = 0; i < code.length(); i++) {
            char c = code.charAt(i);
            if (c == ' ' || c == '-' || c == '\t' || c == '\r' || c == '\n') {
                continue;
            }
            sb.append(Character.toUpperCase(c));
        }
        return sb.toString();
    }

    /** 恢复码 → SHA-256 十六进制（64 字符），这是唯一允许入库的形态。 */
    public static String hashRecoveryCode(String code) {
        try {
            java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest(normalizeRecoveryCode(code).getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder(d.length * 2);
            for (byte b : d) {
                sb.append(Character.forDigit((b >> 4) & 0xF, 16));
                sb.append(Character.forDigit(b & 0xF, 16));
            }
            return sb.toString();
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 不可用: " + e.getMessage(), e);
        }
    }

    /** 批量哈希：绑定成功时把 {@link #generateRecoveryCodes()} 的结果直接落库用。 */
    public static java.util.List<String> hashRecoveryCodes(java.util.Collection<String> codes) {
        java.util.List<String> out = new java.util.ArrayList<String>(codes.size());
        for (String c : codes) {
            out.add(hashRecoveryCode(c));
        }
        return out;
    }

    /** 生成默认个数/长度（10 / 10）的恢复码。 */
    public static java.util.List<String> generateRecoveryCodes() {
        return generateRecoveryCodes(RECOVERY_CODE_COUNT, RECOVERY_CODE_LENGTH);
    }

    /**
     * 生成 count 个 length 位恢复码（加密安全随机）。
     * 用拒绝采样避开取模偏置：31 不是 256 的约数，直接取模会让前几个字符概率偏高。
     */
    public static java.util.List<String> generateRecoveryCodes(int count, int length) {
        if (count <= 0) {
            count = RECOVERY_CODE_COUNT;
        }
        if (length <= 0) {
            length = RECOVERY_CODE_LENGTH;
        }
        java.util.List<String> codes = new java.util.ArrayList<String>(count);
        byte[] one = new byte[1];
        for (int i = 0; i < count; i++) {
            StringBuilder sb = new StringBuilder(length);
            while (sb.length() < length) {
                RANDOM.nextBytes(one);
                int b = one[0] & 0xFF;
                if (b < 248) {                       // 248 = 31*8，完整区间才取
                    sb.append(RECOVERY_ALPHABET.charAt(b % 31));
                }
            }
            codes.add(sb.toString());
        }
        return codes;
    }

    /**
     * 校验恢复码；命中则返回 hashes 里那一条（调用方据此标 used_at），否则返回 null。
     * 返回命中的哈希而不是 boolean：恢复码是一次性的，调用方需要知道该把哪一行作废。
     */
    public static String verifyRecoveryCode(String input, java.util.Collection<String> hashes) {
        if (input == null || input.isEmpty() || hashes == null || hashes.isEmpty()) {
            return null;
        }
        String h = hashRecoveryCode(input);
        String matched = null;
        for (String stored : hashes) {
            if (stored == null || stored.isEmpty()) {
                continue;
            }
            if (constantTimeEquals(h, stored.toLowerCase(java.util.Locale.ROOT))) {
                matched = stored;
            }
        }
        return matched;
    }

    // ---------- 内部工具 ----------

    private static boolean constantTimeEquals(String a, String b) {
        if (a.length() != b.length()) {
            return false;
        }
        int r = 0;
        for (int i = 0; i < a.length(); i++) {
            r |= a.charAt(i) ^ b.charAt(i);
        }
        return r == 0;
    }

    private static byte[] hmacSha1(byte[] key, byte[] data) {
        try {
            Mac mac = Mac.getInstance("HmacSHA1");
            mac.init(new SecretKeySpec(key, "HmacSHA1"));
            return mac.doFinal(data);
        } catch (Exception e) {
            throw new IllegalStateException("HmacSHA1 不可用: " + e.getMessage(), e);
        }
    }

    /** base32 编码，无填充；末组不足 5 bit 时右侧补 0。 */
    static String base32Encode(byte[] buf) {
        StringBuilder sb = new StringBuilder((buf.length * 8 + 4) / 5);
        int buffer = 0;
        int bitsLeft = 0;
        for (byte b : buf) {
            buffer = (buffer << 8) | (b & 0xFF);
            bitsLeft += 8;
            while (bitsLeft >= 5) {
                sb.append(B32[(buffer >>> (bitsLeft - 5)) & 0x1F]);
                bitsLeft -= 5;
            }
        }
        if (bitsLeft > 0) {
            sb.append(B32[(buffer << (5 - bitsLeft)) & 0x1F]);
        }
        return sb.toString();
    }

    /** base32 解码：忽略大小写、空格、'=' 等非字母表字符（与其它语言实现一致）。 */
    static byte[] base32Decode(String str) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        int buffer = 0;
        int bitsLeft = 0;
        for (int i = 0; i < str.length(); i++) {
            char c = Character.toUpperCase(str.charAt(i));
            int v = index(c);
            if (v < 0) {
                continue;
            }
            buffer = (buffer << 5) | v;
            bitsLeft += 5;
            if (bitsLeft >= 8) {
                out.write((buffer >>> (bitsLeft - 8)) & 0xFF);
                bitsLeft -= 8;
            }
        }
        return out.toByteArray();
    }

    private static int index(char c) {
        for (int i = 0; i < B32.length; i++) {
            if (B32[i] == c) {
                return i;
            }
        }
        return -1;
    }

    /** RFC3986 百分号转义：unreserved（A-Za-z0-9-._~）之外按 UTF-8 逐字节 %XX。 */
    static String pct(String s) {
        if (s == null) {
            return "";
        }
        StringBuilder sb = new StringBuilder();
        for (byte b : s.getBytes(StandardCharsets.UTF_8)) {
            int c = b & 0xFF;
            if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')
                    || c == '-' || c == '.' || c == '_' || c == '~') {
                sb.append((char) c);
            } else {
                sb.append('%').append(Character.toUpperCase(Character.forDigit(c >> 4, 16)))
                        .append(Character.toUpperCase(Character.forDigit(c & 0x0F, 16)));
            }
        }
        return sb.toString();
    }
}
