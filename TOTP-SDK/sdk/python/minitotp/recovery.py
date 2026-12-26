# sdk/python/minitotp/recovery.py —— 恢复码（一次性备用码），仅用标准库
#
# 口径（六语言共用 sdk/test-vectors.json 的 recovery 段，改这里必须同步向量）：
#   字符集 31 位：去掉 0/O/1/I/L 这几个手抄易错字符
#   长度  10 位，每个码约 49.6 bit 熵，10 个码一次性展示、用一个作废一个
#   存库  只存 normalize 之后的 SHA-256 十六进制（64 字符），不存明文
import hmac
import hashlib
import secrets

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_LENGTH = 10
CODE_COUNT = 10


def normalize_recovery_code(code):
    """规范化用户输入的恢复码：去掉空格和连字符、统一大写。

    用户抄写时常带空格或 '-'，规范化后再哈希，才不会因为格式差异判错。
    """
    return "".join(ch for ch in str(code).upper() if ch not in " -\t\r\n")


def hash_recovery_code(code):
    """恢复码 → SHA-256 十六进制（64 字符），这是唯一允许入库的形态。"""
    return hashlib.sha256(normalize_recovery_code(code).encode("utf-8")).hexdigest()


def hash_recovery_codes(codes):
    """批量哈希：绑定成功时把 generate_recovery_codes() 的结果直接落库用。"""
    return [hash_recovery_code(c) for c in codes]


def generate_recovery_codes(count=CODE_COUNT, length=CODE_LENGTH):
    """生成 count 个 length 位恢复码（加密安全随机）。

    用拒绝采样避开取模偏置（31 不是 256 的约数，直接 % 会让前几个字符概率偏高）。
    """
    codes = []
    for _ in range(count):
        buf = []
        while len(buf) < length:
            b = secrets.token_bytes(1)[0]
            if b < 248:  # 248 = 31 * 8，落在完整区间才取，其余丢弃重抽
                buf.append(ALPHABET[b % 31])
        codes.append("".join(buf))
    return codes


def verify_recovery_code(input_code, stored_hashes):
    """校验恢复码；命中则返回 stored_hashes 里那一条（调用方据此标 used_at），否则 None。

    返回命中的那条哈希而不是 True：恢复码是一次性的，调用方需要知道该把哪一行作废。
    比较用 hmac.compare_digest 走常数时间，避免按字节比较泄露时序。
    """
    if not input_code or not stored_hashes:
        return None
    h = hash_recovery_code(input_code)
    matched = None
    for stored in stored_hashes:
        if stored and hmac.compare_digest(h, str(stored).lower()):
            matched = stored
    return matched
