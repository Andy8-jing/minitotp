# minitotp —— 标准 TOTP（RFC6238）二次验证 SDK（纯标准库）
"""Standard TOTP (RFC6238) two-factor authentication SDK.

Pure standard-library implementation. Provides secret generation, otpauth
URI building, optional QR SVG, TOTP calculation and verification, plus
one-time recovery codes (generate / hash / verify) for the bind-success page.
"""

from .core import (
    generate_secret,
    build_otpauth_uri,
    generate_qr_svg,
    calc_totp,
    verify_code,
)
from .recovery import (
    ALPHABET as RECOVERY_ALPHABET,
    CODE_LENGTH as RECOVERY_CODE_LENGTH,
    CODE_COUNT as RECOVERY_CODE_COUNT,
    generate_recovery_codes,
    hash_recovery_code,
    hash_recovery_codes,
    normalize_recovery_code,
    verify_recovery_code,
)

__version__ = "0.4.0"
__all__ = [
    "generate_secret",
    "build_otpauth_uri",
    "generate_qr_svg",
    "calc_totp",
    "verify_code",
    "RECOVERY_ALPHABET",
    "RECOVERY_CODE_LENGTH",
    "RECOVERY_CODE_COUNT",
    "generate_recovery_codes",
    "hash_recovery_code",
    "hash_recovery_codes",
    "normalize_recovery_code",
    "verify_recovery_code",
]
