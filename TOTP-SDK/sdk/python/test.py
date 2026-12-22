# sdk/python/test.py —— RFC6238 官方测试向量
from minitotp.base32 import b32encode, b32decode
from minitotp import calc_totp, verify_code

# RFC6238 附录 B 测试向量
# secret 字节 = b"12345678901234567890"
SECRET_B32 = b32encode(b"12345678901234567890")  # => GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ
# 官方向量为 8 位输出：
VECTORS = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (2000000000, "69279037"),
]

for t, expect in VECTORS:
    got = calc_totp(SECRET_B32, t, 30, 8)        # RFC 向量为 8 位
    got6 = calc_totp(SECRET_B32, t, 30, 6)       # 本项目默认 6 位
    assert got == expect, f"T={t} 8位失败: {got} != {expect}"
    assert got6 == expect[-6:], f"T={t} 6位失败"
    print(f"PASS T={t} -> {got}")

# 校验窗口
assert verify_code(calc_totp(SECRET_B32, 100, 30, 6), SECRET_B32, 3, 30, 6, 100)
assert not verify_code("000000", SECRET_B32, 1, 30, 6, 100)

# base32 roundtrip
raw = b"12345678901234567890"
assert b32decode(b32encode(raw)) == raw

# base32 长度回归：编码端末组补位（RFC4648 §6），长度 1..33 必须全部往返一致。
# 曾经的 bug：24bit(3 字节) -> "MFRG"（应 "MFRGG"），解码只剩 b"ab"。
assert b32encode(b"abc") == "MFRGG", b32encode(b"abc")
for n in range(1, 34):
    buf = bytes((i * 37 + 11) & 0xFF for i in range(n))
    enc = b32encode(buf)
    assert b32decode(enc) == buf, f"base32 n={n} 往返失败 enc={enc}"
    assert len(enc) == -(-n * 8 // 5), f"base32 n={n} 长度错误 {enc}"
print("PASS base32 长度 1..33 往返")

# 密钥生成后必须能被自己的校验函数识别（bits 非 40 倍数时曾生成坏密钥）
from minitotp import generate_secret
for bits in (128, 160, 256):
    s = generate_secret(bits)
    assert len(b32decode(s)) == -(-bits // 8), f"generate_secret({bits}) 长度错误"
    assert verify_code(calc_totp(s), s), f"generate_secret({bits}) 生成后无法自校验"
print("PASS generate_secret 128/160/256 位可自校验")

# 二维码 SVG（回归：0.1.0 的 generate_qr_svg 用 PIL 工厂输出 SVG 会 KeyError）
# 二维码依赖可选包 qrcode，未安装时跳过而不是整体失败。
from minitotp import build_otpauth_uri
uri = build_otpauth_uri("minitotp", "demo", SECRET_B32)
try:
    from minitotp import generate_qr_svg
    svg = generate_qr_svg(uri)
    assert isinstance(svg, str) and "<svg" in svg, "generate_qr_svg 应返回合法 SVG"
    print("PASS generate_qr_svg ->", len(svg), "bytes")
except RuntimeError as e:
    print(f"SKIP generate_qr_svg（缺少可选依赖 qrcode: {e}）")

print("\n✅ 全部 RFC6238 测试通过")
