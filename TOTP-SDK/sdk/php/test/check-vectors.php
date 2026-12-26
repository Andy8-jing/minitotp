<?php
declare(strict_types=1);

/**
 * sdk/php/test/check-vectors.php —— 用共用测试向量（../test-vectors.json）校验 PHP 实现
 *
 * 跑法：cd TOTP-SDK/sdk/php && php test/check-vectors.php
 * 基准文件与 Python / Node / Go / Ruby 同一份，别在这里另写期望值。
 */

require __DIR__ . '/../src/Totp.php';

use Minitotp\Totp;

$path = __DIR__ . '/../../test-vectors.json';
if (!is_file($path)) {
    fwrite(STDERR, "跳过：读不到共用向量文件 {$path}\n");
    exit(2);
}
$vec = json_decode((string) file_get_contents($path), true, 512, JSON_THROW_ON_ERROR);
$S = $vec['meta']['secret_b32'];

$total = 0;
$fail = 0;

function check(string $name, $got, $want): void
{
    global $total, $fail;
    $total++;
    if ($got === $want) {
        echo "PASS {$name}\n";
    } else {
        $fail++;
        echo 'FAIL ' . $name . '  got=' . var_export($got, true) . ' want=' . var_export($want, true) . "\n";
    }
}

// ① RFC 6238 六组向量
foreach ($vec['totp'] as $c) {
    check("totp t={$c['t']} digits={$c['digits']}",
        Totp::calcTotp($S, (int) $c['t'], $c['period'], $c['digits']), $c['code']);
    check("totp t={$c['t']} digits=6",
        Totp::calcTotp($S, (int) $c['t'], $c['period'], 6), substr($c['code'], -6));
}

// ② base32 编码（含末组补位）
foreach ($vec['base32_encode'] as $c) {
    $label = $c['bytes_hex'] === '' ? '(空)' : substr($c['bytes_hex'], 0, 12);
    check("base32 encode {$label}", Totp::base32Encode((string) hex2bin($c['bytes_hex'])), $c['b32']);
}

// ③ base32 解码容错（小写 / 空格 / 补位 =）
foreach ($vec['base32_decode_tolerant'] as $c) {
    check("base32 decode {$c['input']}", bin2hex(Totp::base32Decode($c['input'])), $c['bytes_hex']);
}

// ④ 密钥长度与自校验
foreach ($vec['secret_lengths'] as $c) {
    $sec = Totp::generateSecret($c['bits']);
    check("generateSecret({$c['bits']}) 长度", strlen($sec), intdiv($c['bytes'] * 8 + 4, 5));
    check("generateSecret({$c['bits']}) 可自校验",
        Totp::verifyCode(Totp::calcTotp($sec), $sec, 0), true);
}

// ⑤ 校验窗口
$code100 = Totp::calcTotp($S, 100, 30, 6);
check('verify 当前时间片', Totp::verifyCode($code100, $S, 1, 30, 6, 100), true);
check('verify 前一个时间片', Totp::verifyCode($code100, $S, 1, 30, 6, 130), true);
check('verify 后一个时间片', Totp::verifyCode($code100, $S, 1, 30, 6, 70), true);
check('verify 窗口外(-2)', Totp::verifyCode($code100, $S, 1, 30, 6, 160), false);
check('verify 错码', Totp::verifyCode('000000', $S, 1, 30, 6, 100), false);

// ⑥ otpauth URI 结构 + 与其它语言逐字节一致
$uri = Totp::buildOtpauthUri('MySite', 'user@example.com', $S);
check('uri 前缀', str_starts_with($uri, 'otpauth://totp/MySite:user%40example.com?'), true);
check('uri 带 secret', str_contains($uri, 'secret=' . $S), true);
check('uri 带 issuer/period/digits/algorithm',
    str_contains($uri, 'issuer=MySite') && str_contains($uri, 'period=30')
    && str_contains($uri, 'digits=6') && str_contains($uri, 'algorithm=SHA1'), true);
foreach ($vec['uri_cases'] ?? [] as $c) {
    check("uri {$c['issuer']}:{$c['account']}",
        Totp::buildOtpauthUri($c['issuer'], $c['account'], $S), $c['uri']);
}

// ⑧ 恢复码（字符集 / 长度 / 规范化 / 哈希 / 命中判定，六语言必须逐字节一致）
$R = $vec['recovery'];
check('recovery 字符集', Totp::RECOVERY_ALPHABET, $R['alphabet']);
check('recovery 码长', Totp::RECOVERY_CODE_LENGTH, $R['code_length']);
check('recovery 每组个数', Totp::RECOVERY_CODE_COUNT, $R['code_count']);
foreach ($R['normalize'] as $c) {
    check('recovery normalize ' . substr($c['input'], 0, 14),
        Totp::normalizeRecoveryCode($c['input']), $c['normalized']);
}
foreach ($R['hash'] as $c) {
    check('recovery hash ' . $c['code'], Totp::hashRecoveryCode($c['code']), $c['sha256_hex']);
}
foreach ($R['verify'] as $c) {
    $got = Totp::verifyRecoveryCode($c['input'], $c['hashes']);
    $want = $c['matched_index'] === null ? null : $c['hashes'][$c['matched_index']];
    check('recovery verify ' . substr($c['input'], 0, 14), $got, $want);
}
$codes = Totp::generateRecoveryCodes();
check('recovery 生成个数', count($codes), $R['code_count']);
check('recovery 生成码长', count(array_filter($codes, fn ($x) => strlen($x) === $R['code_length'])), $R['code_count']);
check('recovery 生成字符集', count(array_filter($codes, fn ($x) => preg_match('/^[' . $R['alphabet'] . ']+$/', $x) === 1)), $R['code_count']);
check('recovery 生成不重复', count(array_unique($codes)), $R['code_count']);
check('recovery 批量哈希后自校验', Totp::verifyRecoveryCode($codes[3], Totp::hashRecoveryCodes($codes)) !== null, true);

echo "\n";
if ($fail === 0) {
    echo "✅ {$total} 项全部通过\n";
    exit(0);
}
echo "❌ {$fail}/{$total} 项失败\n";
exit(1);
