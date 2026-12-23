"""minitotp 最小示例（CLI）—— 生成密钥、打印绑定 URI、计算并校验动态码。

演示用：3 步看清 SDK 的全部核心 API。
运行：python3 cli_demo.py
"""
from minitotp import generate_secret, build_otpauth_uri, calc_totp, verify_code

# ① 后端生成密钥：默认 160 bit，os.urandom 加密安全随机，返回 base32 字符串
secret = generate_secret()

# ② 拼出 otpauth:// 绑定 URI：把这个 URI 转成二维码给用户扫
uri = build_otpauth_uri("MySite", "user@example.com", secret)

# ③ 校验用户提交的 6 位码（window=1 容错前后各 1 个时间片，即 ±30 秒）
code = calc_totp(secret)          # 这里模拟"验证器里显示的那个码"
ok = verify_code(code, secret)

print("密钥 secret :", secret)
print("绑定 URI    :", uri)
print("当前动态码  :", code)
print("校验结果    :", "通过 ✓" if ok else "失败 ✗")
