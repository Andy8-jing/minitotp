"""minitotp 最小示例：终端里 4 行核心调用，先跑通再谈别的。

运行：python3 minimal.py
说明：不需要 Web 服务、不需要二维码，只验证「同一个密钥两端算出的码能对上」。
      真实项目里 secret 存数据库（见 schema.sql 的三个字段），这里只是打印出来。
"""
from minitotp import build_otpauth_uri, calc_totp, generate_secret, verify_code

secret = generate_secret()                                        # ① 密钥：存数据库的 totp_secret
uri = build_otpauth_uri("MySite", "user@example.com", secret)     # ② 绑定链接：转二维码给手机扫
print("绑定链接（粘进浏览器或用小程序扫，也可以先手抄 secret 到验证器）：\n" + uri + "\n")
print("本机此刻应该出现的 6 位码：" + calc_totp(secret) + "   ← 用来自测，手机上应显示同一个数\n")

code = input("输入手机上显示/上面打印的 6 位码：").strip()           # ③ 校验：返回 True / False
print("校验通过 ✓" if verify_code(code, secret) else "校验失败 ✗  （先看手机时间是否自动同步）")
