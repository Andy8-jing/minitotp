// sdk/nodejs/minitotp.js —— TOTP 后端 SDK（RFC6238）
const crypto = require("crypto");
const base32 = require("./base32");

// qrcode-svg 是可选依赖：用于生成 SVG 二维码
let QRCodeSvg = null;
try {
  QRCodeSvg = require("qrcode-svg");
} catch (e) {
  /* 可选，未安装则 generateQrSvg 不可用 */
}

/**
 * 生成 base32 编码随机密钥（加密安全随机）。
 * @param {number} bits 默认 160
 * @returns {string}
 */
function generateSecret(bits = 160) {
  const buf = crypto.randomBytes(Math.ceil(bits / 8));
  return base32.encode(buf).replace(/=+$/, "");
}

/**
 * 构造 otpauth://totp URI。
 */
function buildOtpauthUri(issuer, account, secret, period = 30, digits = 6) {
  return (
    "otpauth://totp/" +
    encodeURIComponent(issuer) +
    ":" +
    encodeURIComponent(account) +
    "?secret=" +
    secret +
    "&issuer=" +
    encodeURIComponent(issuer) +
    "&period=" +
    period +
    "&digits=" +
    digits +
    "&algorithm=SHA1"
  );
}

/**
 * 生成二维码 SVG 文本（可选依赖 qrcode-svg）。
 */
function generateQrSvg(uri) {
  if (!QRCodeSvg) {
    throw new Error("缺少可选依赖 qrcode-svg，请执行 npm install");
  }
  return new QRCodeSvg({ content: uri, padding: 2, width: 220, height: 220 }).svg();
}

/**
 * 计算 TOTP 验证码。
 * @param {string} secretB32
 * @param {number} ts      unix 秒
 * @param {number} period  默认 30
 * @param {number} digits  默认 6
 * @returns {string}
 */
function calcTOTP(secretB32, ts = Date.now() / 1000, period = 30, digits = 6) {
  const keyBuf = base32.decode(secretB32);
  const T = BigInt(Math.floor(ts / period));

  const tBuf = Buffer.alloc(8);
  tBuf.writeBigUInt64BE(T, 0);

  const hmac = crypto.createHmac("sha1", keyBuf);
  hmac.update(tBuf);
  const hash = hmac.digest();

  const offset = hash[19] & 0x0f;
  const bin = hash.readUInt32BE(offset) & 0x7fffffff;

  const mod = Math.pow(10, digits);
  return (bin % mod).toString().padStart(digits, "0");
}

/**
 * 校验验证码，支持时间窗口容错。
 * @param {string} inputCode
 * @param {string} secretB32
 * @param {number} window  默认 1
 * @param {number} period
 * @param {number} digits
 * @param {number} now     unix 秒（默认当前）
 * @returns {boolean}
 */
function verifyCode(inputCode, secretB32, window = 1, period = 30, digits = 6, now = Date.now() / 1000) {
  for (let i = -window; i <= window; i++) {
    const c = calcTOTP(secretB32, now + i * period, period, digits);
    if (c === inputCode) return true;
  }
  return false;
}

// ── 恢复码（一次性备用码）──────────────────────────────────────────────
// 口径与 Python / Go / Ruby / Java / PHP 版逐字节一致，共用 test-vectors.json 的 recovery 段。
// 字符集 31 位：去掉 0/O/1/I/L 这些手抄易错字符；10 位码 ≈ 49.6 bit 熵；10 个一组。
const RECOVERY_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ";
const RECOVERY_CODE_LENGTH = 10;
const RECOVERY_CODE_COUNT = 10;

/** 规范化用户输入的恢复码：去掉空格和连字符、统一大写。 */
function normalizeRecoveryCode(code) {
  return String(code).toUpperCase().replace(/[ \-\t\r\n]/g, "");
}

/** 恢复码 → SHA-256 十六进制（64 字符），这是唯一允许入库的形态。 */
function hashRecoveryCode(code) {
  return crypto.createHash("sha256").update(normalizeRecoveryCode(code), "utf8").digest("hex");
}

/** 批量哈希：绑定成功时把 generateRecoveryCodes() 的结果直接落库用。 */
function hashRecoveryCodes(codes) {
  return codes.map(hashRecoveryCode);
}

/** 生成 count 个 length 位恢复码（加密安全随机，拒绝采样避开取模偏置）。 */
function generateRecoveryCodes(count = RECOVERY_CODE_COUNT, length = RECOVERY_CODE_LENGTH) {
  const codes = [];
  for (let i = 0; i < count; i++) {
    let s = "";
    while (s.length < length) {
      const b = crypto.randomBytes(1)[0];
      if (b < 248) s += RECOVERY_ALPHABET[b % 31]; // 248 = 31*8，完整区间才取
    }
    codes.push(s);
  }
  return codes;
}

/**
 * 校验恢复码；命中则返回 storedHashes 里那一条（调用方据此标 used_at），否则 null。
 * 返回命中的哈希而不是 true：恢复码一次性，调用方需要知道作废哪一行。
 */
function verifyRecoveryCode(inputCode, storedHashes) {
  if (!inputCode || !storedHashes || !storedHashes.length) return null;
  const h = Buffer.from(hashRecoveryCode(inputCode), "hex");
  let matched = null;
  for (const stored of storedHashes) {
    if (!stored) continue;
    const cand = Buffer.from(String(stored).toLowerCase(), "hex");
    // 常数时间比较，避免按字节短路泄露命中位置
    if (cand.length === h.length && crypto.timingSafeEqual(cand, h)) matched = stored;
  }
  return matched;
}

module.exports = {
  generateSecret,
  buildOtpauthUri,
  generateQrSvg,
  calcTOTP,
  verifyCode,
  RECOVERY_ALPHABET,
  RECOVERY_CODE_LENGTH,
  RECOVERY_CODE_COUNT,
  generateRecoveryCodes,
  hashRecoveryCode,
  hashRecoveryCodes,
  normalizeRecoveryCode,
  verifyRecoveryCode,
};
