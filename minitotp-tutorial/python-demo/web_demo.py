"""minitotp 端到端示例（Web）—— 只用 Python 标准库，无任何 Web 框架。

流程：
  1. 打开 http://127.0.0.1:8080/       → 后端生成密钥，页面显示 otpauth URI（手机扫码绑定）
  2. 手机验证器（或微信小程序「Mina令牌」）扫码后显示 6 位动态码
  3. 页面下方输入这 6 位码提交           → 后端 verify_code 校验

运行：python3 web_demo.py   （需先 pip install minitotp）
"""
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from minitotp import build_otpauth_uri, generate_qr_svg, generate_secret, verify_code

# 演示用内存存储：生产中 secret 必须加密后写数据库（见 README「安全约束」）
STATE = {"secret": generate_secret(), "last": ""}

PAGE = """<!doctype html><meta charset="utf-8">
<title>minitotp 演示</title>
<style>body{{font-family:-apple-system,"PingFang SC",sans-serif;max-width:640px;margin:40px auto;padding:0 16px;line-height:1.7}}
code{{background:#f4f4f5;padding:2px 6px;border-radius:4px;word-break:break-all}}
.ok{{color:#16a34a}}.bad{{color:#dc2626}}</style>
<h2>minitotp 演示：后端绑定 + 校验</h2>
<p><b>① 密钥（存数据库，别丢）</b><br><code>{secret}</code></p>
<p><b>② 绑定 URI（转二维码给用户扫）</b><br><code>{uri}</code></p>
<p>{qr}</p>
<p><b>③ 在验证器里输入当前 6 位动态码</b></p>
<form method="post" action="/verify">
  <input name="code" placeholder="6 位数字" autofocus>
  <button type="submit">校验</button>
</form>
<p>{result}</p>"""


class Handler(BaseHTTPRequestHandler):
    def _render(self, result=""):
        uri = build_otpauth_uri("MySite", "user@example.com", STATE["secret"])
        body = PAGE.format(
            secret=STATE["secret"],      # ① 密钥：generate_secret() 产出，存库别丢
            uri=uri,                     # ② 绑定链接：build_otpauth_uri() 拼出来的 otpauth://
            qr=generate_qr_svg(uri),     # ③ 二维码：同一个 uri 交给 generate_qr_svg() 出 SVG
            result=result,
        )
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._render()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        code = (form.get("code") or [""])[0].strip()
        ok = verify_code(code, STATE["secret"])      # window=1：容错 ±30 秒
        STATE["last"] = code
        self._render(f'<span class="{"ok" if ok else "bad"}">'
                     f'{"校验通过 ✓" if ok else "校验失败 ✗"}（输入：{code}）</span>')

    def log_message(self, fmt, *args):                # 终端里安静一点
        print("  %s" % (fmt % args))


if __name__ == "__main__":
    print("绑定页： http://127.0.0.1:8080/")
    HTTPServer(("127.0.0.1", 8080), Handler).serve_forever()
