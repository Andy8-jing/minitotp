<?php
declare(strict_types=1);

/**
 * minitotp —— TOTP (RFC 6238) 后端 SDK，零依赖（只用 PHP 内置的 hash_hmac / random_bytes）。
 *
 * PHP 内置没有 base32，也不该用 base64（那是另一套编码），本类自带 RFC4648 §6 编解码。
 * otpauth URI 的 issuer / account 用 rawurlencode（RFC3986：空格 → %20，
 * 不能用 urlencode —— 它把空格转成 "+"，扫码方不按表单解码会解析错）。
 *
 * 口径与 Python / Node / Go / Ruby 版逐字节一致，共用 sdk/test-vectors.json 校验。
 */

namespace Minitotp;

final class Totp
{
    public const VERSION = '0.4.0';

    private const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';

    /** 生成 base32 编码随机密钥（默认 160 bit = 32 位 base32）。 */
    public static function generateSecret(int $bits = 160): string
    {
        if ($bits <= 0) {
            $bits = 160;
        }
        return self::base32Encode(random_bytes(intdiv($bits + 7, 8)));
    }

    /** 构造 otpauth://totp URI（二维码的内容）。 */
    public static function buildOtpauthUri(
        string $issuer,
        string $account,
        string $secret,
        int $period = 30,
        int $digits = 6
    ): string {
        return 'otpauth://totp/' . rawurlencode($issuer) . ':' . rawurlencode($account)
            . '?secret=' . $secret
            . '&issuer=' . rawurlencode($issuer)
            . '&period=' . $period
            . '&digits=' . $digits
            . '&algorithm=SHA1';
    }

    /**
     * 计算 TOTP 验证码。
     *
     * @param string   $secretB32 base32 密钥
     * @param int|null $ts        unix 秒；null 或 <=0 用当前时间（与其它语言一致）
     * @param int      $period    步长，<=0 → 30
     * @param int      $digits    位数，<=0 → 6
     */
    public static function calcTotp(string $secretB32, ?int $ts = null, int $period = 30, int $digits = 6): string
    {
        if ($ts === null || $ts <= 0) {
            $ts = time();
        }
        if ($period <= 0) {
            $period = 30;
        }
        if ($digits <= 0) {
            $digits = 6;
        }

        $key = self::base32Decode($secretB32);
        $step = intdiv($ts, $period);
        // 8 字节大端时间步；pack('J') 是 64 位大端（PHP 5.6.3+）
        $counter = pack('J', $step);
        $digest = hash_hmac('sha1', $counter, $key, true);   // true = 二进制，不是十六进制
        $offset = ord($digest[19]) & 0x0F;                   // 动态截断：末字节低 4 位当偏移
        $bin = unpack('N', substr($digest, $offset, 4))[1] & 0x7FFFFFFF;

        return str_pad((string) ($bin % (10 ** $digits)), $digits, '0', STR_PAD_LEFT);
    }

    /**
     * 校验验证码。
     *
     * @param string   $inputCode 用户输入的码
     * @param string   $secretB32 base32 密钥
     * @param int      $window    ±时间片容错（0 = 不容错）
     * @param int|null $ts        unix 秒；null 或 <=0 用当前时间
     */
    public static function verifyCode(
        string $inputCode,
        string $secretB32,
        int $window = 1,
        int $period = 30,
        int $digits = 6,
        ?int $ts = null
    ): bool {
        if ($ts === null || $ts <= 0) {
            $ts = time();
        }
        $inputCode = trim($inputCode);
        for ($i = -$window; $i <= $window; $i++) {
            if (hash_equals(self::calcTotp($secretB32, $ts + $i * $period, $period, $digits), $inputCode)) {
                return true;
            }
        }
        return false;
    }

    // ── 恢复码（一次性备用码）────────────────────────────────────────────
    // 口径与 Python / Node / Go / Ruby / Java 版逐字节一致，共用 test-vectors.json 的 recovery 段。
    // 字符集 31 位：去掉 0/O/1/I/L 这些手抄易错字符；10 位码 ≈ 49.6 bit 熵；10 个一组。
    public const RECOVERY_ALPHABET = '23456789ABCDEFGHJKMNPQRSTUVWXYZ';
    public const RECOVERY_CODE_LENGTH = 10;
    public const RECOVERY_CODE_COUNT = 10;

    /** 规范化用户输入的恢复码：去掉空格和连字符、统一大写。 */
    public static function normalizeRecoveryCode(string $code): string
    {
        return preg_replace('/[ \-\t\r\n]/', '', strtoupper($code)) ?? '';
    }

    /** 恢复码 → SHA-256 十六进制（64 字符），这是唯一允许入库的形态。 */
    public static function hashRecoveryCode(string $code): string
    {
        return hash('sha256', self::normalizeRecoveryCode($code));
    }

    /**
     * 批量哈希：绑定成功时把 generateRecoveryCodes() 的结果直接落库用。
     *
     * @param string[] $codes
     * @return string[]
     */
    public static function hashRecoveryCodes(array $codes): array
    {
        return array_map([self::class, 'hashRecoveryCode'], $codes);
    }

    /**
     * 生成 count 个 length 位恢复码（加密安全随机）。
     * 用拒绝采样避开取模偏置：31 不是 256 的约数，直接取模会让前几个字符概率偏高。
     *
     * @return string[]
     */
    public static function generateRecoveryCodes(int $count = self::RECOVERY_CODE_COUNT, int $length = self::RECOVERY_CODE_LENGTH): array
    {
        if ($count <= 0) {
            $count = self::RECOVERY_CODE_COUNT;
        }
        if ($length <= 0) {
            $length = self::RECOVERY_CODE_LENGTH;
        }
        $codes = [];
        for ($i = 0; $i < $count; $i++) {
            $out = '';
            while (strlen($out) < $length) {
                $b = ord(random_bytes(1));
                if ($b < 248) {                 // 248 = 31*8，完整区间才取
                    $out .= self::RECOVERY_ALPHABET[$b % 31];
                }
            }
            $codes[] = $out;
        }
        return $codes;
    }

    /**
     * 校验恢复码；命中则返回 $hashes 里那一条（调用方据此标 used_at），否则返回 null。
     * 返回命中的哈希而不是 true：恢复码是一次性的，调用方需要知道该把哪一行作废。
     *
     * @param string[] $hashes
     */
    public static function verifyRecoveryCode(string $input, array $hashes): ?string
    {
        if ($input === '' || $hashes === []) {
            return null;
        }
        $h = self::hashRecoveryCode($input);
        $matched = null;
        foreach ($hashes as $stored) {
            if ($stored === '') {
                continue;
            }
            if (hash_equals(strtolower((string) $stored), $h)) {   // 常数时间比较
                $matched = $stored;
            }
        }
        return $matched;
    }

    /** base32 编码，无填充；末组不足 5 bit 时右侧补 0。 */
    public static function base32Encode(string $raw): string
    {
        $buffer = 0;
        $bitsLeft = 0;
        $out = '';
        $len = strlen($raw);
        for ($i = 0; $i < $len; $i++) {
            $buffer = (($buffer << 8) | ord($raw[$i])) & 0xFFFF;  // 只保留够用的低位
            $bitsLeft += 8;
            while ($bitsLeft >= 5) {
                $out .= self::ALPHABET[($buffer >> ($bitsLeft - 5)) & 0x1F];
                $bitsLeft -= 5;
            }
        }
        if ($bitsLeft > 0) {
            $out .= self::ALPHABET[($buffer << (5 - $bitsLeft)) & 0x1F];
        }
        return $out;
    }

    /** base32 解码：忽略大小写、空格、"=" 等非字母表字符（与其它语言实现一致）。 */
    public static function base32Decode(string $b32): string
    {
        $b32 = strtoupper($b32);
        $buffer = 0;
        $bitsLeft = 0;
        $out = '';
        $len = strlen($b32);
        for ($i = 0; $i < $len; $i++) {
            $pos = strpos(self::ALPHABET, $b32[$i]);
            if ($pos === false) {
                continue;
            }
            $buffer = (($buffer << 5) | $pos) & 0xFFFF;
            $bitsLeft += 5;
            if ($bitsLeft >= 8) {
                $out .= chr(($buffer >> ($bitsLeft - 8)) & 0xFF);
                $bitsLeft -= 8;
            }
        }
        return $out;
    }
}
