// sdk/nodejs/check-vectors.js —— 用共用测试向量校验 Node 实现
// 用法：cd TOTP-SDK/sdk/nodejs && node check-vectors.js
// 基准：sdk/test-vectors.json（所有语言共用，别在这里另写期望值）
const fs = require("fs");
const path = require("path");
const m = require("./minitotp");
const b32 = require("./base32");

const VEC = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "test-vectors.json"), "utf8"));
const S = VEC.meta.secret_b32;

let fail = 0, total = 0;
function check(name, got, want) {
  total++;
  if (got === want) { console.log("PASS " + name); }
  else { fail++; console.log(`FAIL ${name}  got=${JSON.stringify(got)} want=${JSON.stringify(want)}`); }
}

// ① RFC 6238 六组向量
for (const v of VEC.totp) {
  check(`totp t=${v.t} digits=${v.digits}`, m.calcTOTP(S, v.t, v.period, v.digits), v.code);
  check(`totp t=${v.t} digits=6`, m.calcTOTP(S, v.t, v.period, 6), v.code.slice(-6));
}

// ② base32 编码
for (const e of VEC.base32_encode) {
  const raw = Buffer.from(e.bytes_hex, "hex");
  check(`base32 encode ${e.bytes_hex.slice(0, 12) || "(空)"}`, b32.encode(raw), e.b32);
}

// ③ base32 解码容错
for (const e of VEC.base32_decode_tolerant) {
  check(`base32 decode ${JSON.stringify(e.input.slice(0, 18))}`, b32.decode(e.input).toString("hex"), e.bytes_hex);
}

// ④ generateSecret 长度与自校验
for (const s of VEC.secret_lengths) {
  const sec = m.generateSecret(s.bits);
  check(`generateSecret(${s.bits}) 字节数`, b32.decode(sec).length, s.bytes);
  check(`generateSecret(${s.bits}) 可自校验`, m.verifyCode(m.calcTOTP(sec), sec), true);
}

// ⑤ 校验窗口
const code100 = m.calcTOTP(S, 100, 30, 6);
check("verify 当前时间片", m.verifyCode(code100, S, 1, 30, 6, 100), true);
check("verify 前一个时间片", m.verifyCode(code100, S, 1, 30, 6, 130), true);
check("verify 后一个时间片", m.verifyCode(code100, S, 1, 30, 6, 70), true);
check("verify 窗口外(-2)", m.verifyCode(code100, S, 1, 30, 6, 160), false);
check("verify 错码", m.verifyCode("000000", S, 1, 30, 6, 100), false);

// ⑥ otpauth URI 结构
const uri = m.buildOtpauthUri("MySite", "user@example.com", S);
check("uri 前缀", uri.startsWith("otpauth://totp/MySite:user%40example.com?"), true);
check("uri 带 secret", uri.includes("secret=" + S), true);
check("uri 带 issuer/period/digits/algorithm",
  ["issuer=MySite", "period=30", "digits=6", "algorithm=SHA1"].every(k => uri.includes(k)), true);

// ⑦ otpauth URI 逐字节一致（含空格、加号、中文——各语言转义口径必须相同）
for (const c of VEC.uri_cases || []) {
  check(`uri ${c.issuer}:${c.account}`, m.buildOtpauthUri(c.issuer, c.account, S), c.uri);
}

// ⑧ 恢复码（字符集 / 长度 / 规范化 / 哈希 / 命中判定，六语言必须逐字节一致）
const R = VEC.recovery;
check("recovery 字符集", m.RECOVERY_ALPHABET, R.alphabet);
check("recovery 码长", m.RECOVERY_CODE_LENGTH, R.code_length);
check("recovery 每组个数", m.RECOVERY_CODE_COUNT, R.code_count);
for (const c of R.normalize) {
  check(`recovery normalize ${JSON.stringify(c.input.slice(0, 14))}`, m.normalizeRecoveryCode(c.input), c.normalized);
}
for (const c of R.hash) {
  check(`recovery hash ${c.code}`, m.hashRecoveryCode(c.code), c.sha256_hex);
}
for (const c of R.verify) {
  const got = m.verifyRecoveryCode(c.input, c.hashes);
  const want = c.matched_index === null ? null : c.hashes[c.matched_index];
  check(`recovery verify ${JSON.stringify(c.input.slice(0, 14))}`, got, want);
}
const rcodes = m.generateRecoveryCodes();
check("recovery 生成个数", rcodes.length, R.code_count);
check("recovery 生成码长", rcodes.every(x => x.length === R.code_length), true);
check("recovery 生成字符集", rcodes.every(x => [...x].every(ch => R.alphabet.includes(ch))), true);
check("recovery 生成不重复", new Set(rcodes).size, R.code_count);
check("recovery 批量哈希后自校验", m.verifyRecoveryCode(rcodes[3], m.hashRecoveryCodes(rcodes)) !== null, true);

console.log();
if (fail === 0) { console.log(`✅ ${total} 项全部通过`); process.exit(0); }
console.log(`❌ ${fail}/${total} 项失败`); process.exit(1);
