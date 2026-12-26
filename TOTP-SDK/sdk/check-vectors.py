#!/usr/bin/env python3
# sdk/check-vectors.py —— 用 test-vectors.json 校验 Python 实现
#
# 这份 JSON 是所有语言实现的唯一测试基准；每个语言各写一个 adapter 读它，
# 谁不过谁红。改算法/改 base32 之前先跑这个。
#
# 用法：
#   cd TOTP-SDK/sdk && PYTHONPATH=python python3 check-vectors.py
#   （装了 pip 包也行：python3 check-vectors.py）
import json
import os
import sys

from minitotp import generate_secret, build_otpauth_uri, calc_totp, verify_code
from minitotp.recovery import (
    ALPHABET as R_ALPHABET,
    CODE_LENGTH as R_LEN,
    CODE_COUNT as R_COUNT,
    generate_recovery_codes,
    hash_recovery_code,
    hash_recovery_codes,
    normalize_recovery_code,
    verify_recovery_code,
)
from minitotp.base32 import b32encode, b32decode

HERE = os.path.dirname(os.path.abspath(__file__))
VEC = json.load(open(os.path.join(HERE, "test-vectors.json"), encoding="utf-8"))

fail = 0
total = 0


def check(name, got, want):
    global fail, total
    total += 1
    if got != want:
        fail += 1
        print("FAIL %-46s got=%r want=%r" % (name, got, want))
    else:
        print("PASS %s" % name)


# ① RFC 6238 六组向量（8 位），以及 6 位 = 末 6 位
for v in VEC["totp"]:
    t, d, code = v["t"], v["digits"], v["code"]
    check("totp t=%d digits=%d" % (t, d), calc_totp(VEC["meta"]["secret_b32"], t, v["period"], d), code)
    check("totp t=%d digits=6" % t, calc_totp(VEC["meta"]["secret_b32"], t, v["period"], 6), code[-6:])

# ② base32 编码（含末组补位：空串 / 1~4 字节 / 20 字节 / 全 0xFF）
for e in VEC["base32_encode"]:
    raw = bytes.fromhex(e["bytes_hex"])
    check("base32 encode %s" % (e["bytes_hex"][:12] or "(空)"), b32encode(raw), e["b32"])

# ③ base32 解码容错（小写 / 空格 / 补位 =）
for e in VEC["base32_decode_tolerant"]:
    check("base32 decode %r" % e["input"][:18], b32decode(e["input"]).hex(), e["bytes_hex"])

# ④ generate_secret 长度与自校验（bits 非 40 倍数时曾生成坏密钥）
for s in VEC["secret_lengths"]:
    sec = generate_secret(s["bits"])
    check("generate_secret(%d) 字节数" % s["bits"], len(b32decode(sec)), s["bytes"])
    check("generate_secret(%d) 可自校验" % s["bits"], verify_code(calc_totp(sec), sec), True)

# ⑤ 校验窗口：窗口内相邻时间片的码要通过，窗口外/错码要拒
S = VEC["meta"]["secret_b32"]
code_100 = calc_totp(S, 100, 30, 6)
check("verify 当前时间片", verify_code(code_100, S, 1, 30, 6, 100), True)
check("verify 前一个时间片", verify_code(code_100, S, 1, 30, 6, 130), True)
check("verify 后一个时间片", verify_code(code_100, S, 1, 30, 6, 70), True)
check("verify 窗口外(-2)", verify_code(code_100, S, 1, 30, 6, 160), False)
check("verify 错码", verify_code("000000", S, 1, 30, 6, 100), False)

# ⑥ otpauth URI 结构（二维码内容，验证器就是按这个解析的）
uri = build_otpauth_uri("MySite", "user@example.com", S)
check("uri 前缀", uri.startswith("otpauth://totp/MySite:user%40example.com?"), True)
check("uri 带 secret", "secret=" + S in uri, True)
check("uri 带 issuer/period/digits/algorithm",
      all(k in uri for k in ("issuer=MySite", "period=30", "digits=6", "algorithm=SHA1")), True)

# ⑦ otpauth URI 逐字节一致（含空格、加号、中文——各语言转义口径必须相同）
for c in VEC.get("uri_cases", []):
    check('uri %s:%s' % (c["issuer"], c["account"]), build_otpauth_uri(c["issuer"], c["account"], S), c["uri"])

# ⑧ 恢复码（字符集 / 长度 / 规范化 / 哈希 / 命中判定，六语言必须逐字节一致）
R = VEC["recovery"]
check("recovery 字符集", R_ALPHABET, R["alphabet"])
check("recovery 码长", R_LEN, R["code_length"])
check("recovery 每组个数", R_COUNT, R["code_count"])
for c in R["normalize"]:
    check("recovery normalize %r" % c["input"][:14], normalize_recovery_code(c["input"]), c["normalized"])
for c in R["hash"]:
    check("recovery hash %s" % c["code"], hash_recovery_code(c["code"]), c["sha256_hex"])
for c in R["verify"]:
    got = verify_recovery_code(c["input"], c["hashes"])
    want = None if c["matched_index"] is None else c["hashes"][c["matched_index"]]
    check("recovery verify %r" % (c["input"][:14] or "(空)"), got, want)
codes = generate_recovery_codes()
check("recovery 生成个数", len(codes), R["code_count"])
check("recovery 生成码长", all(len(x) == R["code_length"] for x in codes), True)
check("recovery 生成字符集", all(ch in R["alphabet"] for x in codes for ch in x), True)
check("recovery 生成不重复", len(set(codes)), R["code_count"])
check("recovery 批量哈希后自校验", verify_recovery_code(codes[3], hash_recovery_codes(codes)) is not None, True)

print("\n%s" % ("✅ %d 项全部通过" % total if fail == 0 else "❌ %d/%d 项失败" % (fail, total)))
sys.exit(1 if fail else 0)
