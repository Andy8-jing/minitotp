// sdk/java/test/io/github/andy8jing/minitotp/VectorsCheck.java
// 用共用测试向量（sdk/test-vectors.json）校验 Java 实现
//
// 跑法（不需要 Maven / JUnit，只用 JDK）：
//   cd TOTP-SDK/sdk/java
//   javac -d /tmp/jout $(find src test -name '*.java')
//   java -cp /tmp/jout io.github.andy8jing.minitotp.VectorsCheck
//
// 放在同包内，是为了直接测包内可见的 base32Encode / base32Decode（对外不导出）。
// 基准文件与 Python / Node / Go / Ruby 同一份，别在这里另写期望值。
// 为了保持「零依赖」，JSON 解析器就写在这个文件里（只覆盖向量文件用到的语法）。

package io.github.andy8jing.minitotp;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class VectorsCheck {

    private static int total = 0;
    private static int failed = 0;

    public static void main(String[] args) throws IOException {
        Path p = Paths.get("../test-vectors.json");
        if (!Files.exists(p)) {
            System.out.println("跳过：读不到共用向量文件 " + p.toAbsolutePath()
                    + "（从 TOTP-SDK/sdk/java 目录运行，或在 git 仓库根目录找 sdk/test-vectors.json）");
            System.exit(2);
        }
        String json = new String(Files.readAllBytes(p), StandardCharsets.UTF_8);
        @SuppressWarnings("unchecked")
        Map<String, Object> vec = (Map<String, Object>) new Json(json).parse();
        @SuppressWarnings("unchecked")
        String S = (String) ((Map<String, Object>) vec.get("meta")).get("secret_b32");

        // ① RFC 6238 六组向量
        for (Object o : list(vec.get("totp"))) {
            Map<String, Object> c = map(o);
            long t = (long) num(c.get("t"));
            int digits = (int) num(c.get("digits"));
            int period = (int) num(c.get("period"));
            String code = (String) c.get("code");
            check("totp t=" + t + " digits=" + digits, Totp.calcTotp(S, t, period, digits), code);
            check("totp t=" + t + " digits=6", Totp.calcTotp(S, t, period, 6), code.substring(code.length() - 6));
        }

        // ② base32 编码（含末组补位：空串 / 1~4 字节 / 20 字节 / 全 0xFF）
        for (Object o : list(vec.get("base32_encode"))) {
            Map<String, Object> c = map(o);
            String hex = (String) c.get("bytes_hex");
            String label = hex.isEmpty() ? "(空)" : hex.substring(0, Math.min(12, hex.length()));
            check("base32 encode " + label, Totp.base32Encode(hexToBytes(hex)), c.get("b32"));
        }

        // ③ base32 解码容错（小写 / 空格 / 补位 =）
        for (Object o : list(vec.get("base32_decode_tolerant"))) {
            Map<String, Object> c = map(o);
            check("base32 decode " + c.get("input"), bytesToHex(Totp.base32Decode((String) c.get("input"))),
                    c.get("bytes_hex"));
        }

        for (Object o : list(vec.get("secret_lengths"))) {
            Map<String, Object> c = map(o);
            int bits = (int) num(c.get("bits"));
            int bytes = (int) num(c.get("bytes"));
            String sec = Totp.generateSecret(bits);
            check("generateSecret(" + bits + ") 长度", sec.length(), (bytes * 8 + 4) / 5);
            String code = Totp.calcTotp(sec, 100, 30, 6);
            check("generateSecret(" + bits + ") 可自校验", Totp.verifyCode(code, sec, 0, 30, 6, 100), true);
        }

        // ④ 校验窗口
        String code100 = Totp.calcTotp(S, 100, 30, 6);
        check("verify 当前时间片", Totp.verifyCode(code100, S, 1, 30, 6, 100), true);
        check("verify 前一个时间片", Totp.verifyCode(code100, S, 1, 30, 6, 130), true);
        check("verify 后一个时间片", Totp.verifyCode(code100, S, 1, 30, 6, 70), true);
        check("verify 窗口外(-2)", Totp.verifyCode(code100, S, 1, 30, 6, 160), false);
        check("verify 错码", Totp.verifyCode("000000", S, 1, 30, 6, 100), false);

        // ⑤ otpauth URI 结构 + 与其它语言逐字节一致
        String uri = Totp.buildOtpauthUri("MySite", "user@example.com", S);
        check("uri 前缀", uri.startsWith("otpauth://totp/MySite:user%40example.com?"), true);
        check("uri 带 secret", uri.contains("secret=" + S), true);
        check("uri 带 issuer/period/digits/algorithm",
                uri.contains("issuer=MySite") && uri.contains("period=30")
                        && uri.contains("digits=6") && uri.contains("algorithm=SHA1"), true);
        for (Object o : list(vec.get("uri_cases"))) {
            Map<String, Object> c = map(o);
            check("uri " + c.get("issuer") + ":" + c.get("account"),
                    Totp.buildOtpauthUri((String) c.get("issuer"), (String) c.get("account"), S),
                    (String) c.get("uri"));
        }

        // ⑧ 恢复码（字符集 / 长度 / 规范化 / 哈希 / 命中判定，六语言必须逐字节一致）
        Map<String, Object> R = map(vec.get("recovery"));
        check("recovery 字符集", Totp.RECOVERY_ALPHABET, R.get("alphabet"));
        check("recovery 码长", Totp.RECOVERY_CODE_LENGTH, (int) num(R.get("code_length")));
        check("recovery 每组个数", Totp.RECOVERY_CODE_COUNT, (int) num(R.get("code_count")));
        for (Object o : list(R.get("normalize"))) {
            Map<String, Object> c = map(o);
            String in = (String) c.get("input");
            check("recovery normalize " + (in.length() > 14 ? in.substring(0, 14) : in),
                    Totp.normalizeRecoveryCode(in), c.get("normalized"));
        }
        for (Object o : list(R.get("hash"))) {
            Map<String, Object> c = map(o);
            check("recovery hash " + c.get("code"), Totp.hashRecoveryCode((String) c.get("code")),
                    c.get("sha256_hex"));
        }
        for (Object o : list(R.get("verify"))) {
            Map<String, Object> c = map(o);
            List<Object> hashes = list(c.get("hashes"));
            List<String> hs = new ArrayList<String>();
            for (Object x : hashes) {
                hs.add((String) x);
            }
            Object idx = c.get("matched_index");
            Object want = idx == null ? null : hs.get((int) num(idx));
            String in = (String) c.get("input");
            check("recovery verify " + (in.length() > 14 ? in.substring(0, 14) : in),
                    Totp.verifyRecoveryCode(in, hs), want);
        }
        List<String> rCodes = Totp.generateRecoveryCodes();
        int wantCount = (int) num(R.get("code_count"));
        int wantLen = (int) num(R.get("code_length"));
        String alphabet = (String) R.get("alphabet");
        check("recovery 生成个数", rCodes.size(), wantCount);
        boolean lenOk = true;
        boolean charOk = true;
        for (String c : rCodes) {
            if (c.length() != wantLen) {
                lenOk = false;
            }
            for (int i = 0; i < c.length(); i++) {
                if (alphabet.indexOf(c.charAt(i)) < 0) {
                    charOk = false;
                }
            }
        }
        check("recovery 生成码长", lenOk, true);
        check("recovery 生成字符集", charOk, true);
        check("recovery 生成不重复", new java.util.HashSet<String>(rCodes).size(), wantCount);
        check("recovery 批量哈希后自校验",
                Totp.verifyRecoveryCode(rCodes.get(3), Totp.hashRecoveryCodes(rCodes)) != null, true);

        System.out.println();
        if (failed == 0) {
            System.out.println("✅ " + total + " 项全部通过");
            System.exit(0);
        }
        System.out.println("❌ " + failed + "/" + total + " 项失败");
        System.exit(1);
    }

    private static void check(String name, Object got, Object want) {
        total++;
        if (got == null ? want == null : got.equals(want)) {
            System.out.println("PASS " + name);
        } else {
            failed++;
            System.out.println("FAIL " + name + "  got=" + got + " want=" + want);
        }
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> map(Object o) {
        return (Map<String, Object>) o;
    }

    @SuppressWarnings("unchecked")
    private static List<Object> list(Object o) {
        return o == null ? new ArrayList<Object>() : (List<Object>) o;
    }

    private static byte[] hexToBytes(String hex) {
        byte[] out = new byte[hex.length() / 2];
        for (int k = 0; k < out.length; k++) {
            out[k] = (byte) Integer.parseInt(hex.substring(k * 2, k * 2 + 2), 16);
        }
        return out;
    }

    private static String bytesToHex(byte[] b) {
        StringBuilder sb = new StringBuilder(b.length * 2);
        for (byte x : b) {
            sb.append(String.format("%02x", x & 0xFF));
        }
        return sb.toString();
    }

    private static double num(Object o) {
        return ((Number) o).doubleValue();
    }

    /** 极简 JSON 解析器（只支持向量文件用到的语法：对象/数组/字符串/数字/true/false/null）。 */
    private static final class Json {
        private final String s;
        private int i;

        Json(String s) {
            this.s = s;
        }

        Object parse() {
            skipWs();
            char c = s.charAt(i);
            if (c == '{') {
                return obj();
            }
            if (c == '[') {
                return arr();
            }
            if (c == '"') {
                return str();
            }
            if (s.startsWith("true", i)) {
                i += 4;
                return Boolean.TRUE;
            }
            if (s.startsWith("false", i)) {
                i += 5;
                return Boolean.FALSE;
            }
            if (s.startsWith("null", i)) {
                i += 4;
                return null;
            }
            return number();
        }

        private Map<String, Object> obj() {
            Map<String, Object> m = new LinkedHashMap<String, Object>();
            i++; // {
            skipWs();
            if (s.charAt(i) == '}') {
                i++;
                return m;
            }
            while (true) {
                skipWs();
                String k = str();
                skipWs();
                i++; // :
                m.put(k, parse());
                skipWs();
                char c = s.charAt(i++);
                if (c == '}') {
                    return m;
                }
            }
        }

        private List<Object> arr() {
            List<Object> l = new ArrayList<Object>();
            i++; // [
            skipWs();
            if (s.charAt(i) == ']') {
                i++;
                return l;
            }
            while (true) {
                l.add(parse());
                skipWs();
                char c = s.charAt(i++);
                if (c == ']') {
                    return l;
                }
            }
        }

        private String str() {
            StringBuilder sb = new StringBuilder();
            i++; // "
            while (true) {
                char c = s.charAt(i++);
                if (c == '"') {
                    return sb.toString();
                }
                if (c == '\\') {
                    char e = s.charAt(i++);
                    switch (e) {
                        case 'n': sb.append('\n'); break;
                        case 't': sb.append('\t'); break;
                        case 'r': sb.append('\r'); break;
                        case 'b': sb.append('\b'); break;
                        case 'f': sb.append('\f'); break;
                        case 'u':
                            sb.append((char) Integer.parseInt(s.substring(i, i + 4), 16));
                            i += 4;
                            break;
                        default: sb.append(e);
                    }
                } else {
                    sb.append(c);
                }
            }
        }

        private Double number() {
            int start = i;
            while (i < s.length() && "+-0123456789.eE".indexOf(s.charAt(i)) >= 0) {
                i++;
            }
            return Double.valueOf(s.substring(start, i));
        }

        private void skipWs() {
            while (i < s.length() && Character.isWhitespace(s.charAt(i))) {
                i++;
            }
        }
    }
}
