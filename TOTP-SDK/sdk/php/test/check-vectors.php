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

echo "\n";
if ($fail === 0) {
    echo "✅ {$total} 项全部通过\n";
    exit(0);
}
echo "❌ {$fail}/{$total} 项失败\n";
exit(1);
