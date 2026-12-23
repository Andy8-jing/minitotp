// minitotp Node.js 最小示例
// 安装：npm install ../../release/minitotp-0.2.1.tgz  （npm 包发布后可用 npm install minitotp）
const totp = require("minitotp");

const secret = totp.generateSecret();                                  // base32 密钥
const uri = totp.buildOtpauthUri("MySite", "user@example.com", secret); // 绑定 URI
const code = totp.calcTOTP(secret);                                    // 当前动态码
const ok = totp.verifyCode(code, secret);                              // 校验（window=1）

console.log("密钥 secret :", secret);
console.log("绑定 URI    :", uri);
console.log("当前动态码  :", code);
console.log("校验结果    :", ok ? "通过 ✓" : "失败 ✗");
