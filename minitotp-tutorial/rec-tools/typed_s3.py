#!/usr/bin/env python3
"""S3 代码演示：在真实 zsh(pty) 里用 vim 逐段敲代码、跑起来，按真人节奏。
绕过输入法（字符直接写 pty 主设备），中文字符同样直写 UTF-8，不经过候选词。
用法：新开标签页后 `python3 -u rec-tools/typed_s3.py`
"""
import os, pty, time, sys, threading, fcntl, termios, struct

ROWS, COLS = 26, 105          # 与当前 Terminal 窗口 105×26 一致（字号已调大两档）
HOME = '/tmp/totp-demo'
VENV = os.path.join(HOME, '.venv')
LOG = '/tmp/recdemo/pty_s3.log'
DONE = '/tmp/recdemo/s3.done'
STEPS = '/tmp/recdemo/steps_s3.log'
LAST = [time.time()]

for p in (DONE,):
    if os.path.exists(p):
        os.remove(p)


def pump(fd):
    with open(LOG, 'ab', buffering=0) as log:
        while True:
            try:
                data = os.read(fd, 4096)
            except OSError:
                return
            if not data:
                return
            LAST[0] = time.time()
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
            log.write(data)


def main():
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(HOME)
        env = dict(os.environ)
        env['PS1'] = '$ '
        env['PROMPT'] = '%F{green}$%f '
        env['PATH'] = os.path.join(VENV, 'bin') + ':' + env.get('PATH', '')
        env['VIRTUAL_ENV'] = VENV
        env['TERM'] = 'xterm-256color'
        env['PIP_DISABLE_PIP_VERSION_CHECK'] = '1'
        env['PROMPT_EOL_MARK'] = ''   # 去掉 zsh 的“部分行”百分号记号，画面更干净
        env['VIMINIT'] = 'set fillchars=eob:\\ '   # 隐藏缓冲区末尾的 ~ 空行标记（vim9 支持 eob）
        os.execvpe('zsh', ['zsh', '-f'], env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', ROWS, COLS, 0, 0))
    threading.Thread(target=pump, args=(fd,), daemon=True).start()

    T0 = time.time()

    def mark(name):
        with open(STEPS, 'a') as f:
            f.write('%.2f\t%s\n' % (time.time() - T0, name))

    def w(b):
        os.write(fd, b)

    def type_text(text, per_char=0.13):
        for ch in text:
            w(ch.encode('utf-8'))
            time.sleep(per_char)

    def line(text, per_char=0.05, after=0.25):
        """敲一行代码（含行尾回车），after 为该行敲完后的停顿"""
        type_text(text, per_char)
        time.sleep(after)
        w(b'\r')
        time.sleep(0.18)

    def wait_idle(gap=0.9, timeout=90):
        t0 = time.time()
        while time.time() - LAST[0] < gap:
            if time.time() - t0 > timeout:
                return
            time.sleep(0.05)
        time.sleep(0.25)

    time.sleep(0.8)
    w(b'\x0c')                      # Ctrl-L：让 shell 自己清屏并重绘提示符
    time.sleep(0.8)
    mark('cleared')

    # ① 打开 vim（新建文件）
    type_text('vim demo.py', 0.13)
    time.sleep(0.55)
    w(b'\r')
    time.sleep(1.6)                 # vim 启动
    mark('vim_open')
    w(b'i')                         # 进入插入模式

    # ② 导入四个函数
    line('from minitotp import generate_secret, build_otpauth_uri, calc_totp, verify_code', 0.045, 0.4)
    mark('import_done')
    time.sleep(3.0)
    w(b'\r'); time.sleep(0.4)

    # ③ 生成密钥
    line('# 生成密钥：160bit，返回 base32', 0.055, 0.35)
    line('secret = generate_secret()', 0.05, 0.4)
    mark('secret_done')
    time.sleep(4.5)
    w(b'\r'); time.sleep(0.4)

    # ④ 拼绑定 URI
    line('# 拼绑定 URI：转成二维码给用户扫', 0.055, 0.35)
    line('uri = build_otpauth_uri("MySite", "user@example.com", secret)', 0.045, 0.4)
    mark('uri_done')
    time.sleep(5.0)
    w(b'\r'); time.sleep(0.4)

    # ⑤ 算码 + 校验
    line('# 算当前码并校验：window=1 即 ±30 秒', 0.055, 0.35)
    line('code = calc_totp(secret)', 0.05, 0.4)
    line('ok = verify_code(code, secret)', 0.05, 0.4)
    mark('verify_done')
    time.sleep(5.0)
    w(b'\r'); time.sleep(0.4)

    # ⑥ 打印结果
    line('print("密钥   :", secret)', 0.05, 0.3)
    line('print("绑定URI:", uri)', 0.05, 0.3)
    line('print("当前码 :", code)', 0.05, 0.3)
    line('print("校验   :", "通过 ✓" if ok else "失败 ✗")', 0.05, 0.3)
    mark('print_done')

    # ⑦ 保存退出
    time.sleep(1.0)
    w(b'\x1b')
    time.sleep(0.6)
    type_text(':wq', 0.14)
    time.sleep(0.35)
    w(b'\r')
    time.sleep(1.2)
    mark('vim_quit')

    # ⑧ 运行
    type_text('python3 demo.py', 0.13)
    time.sleep(0.55)
    w(b'\r')
    mark('run')
    wait_idle(1.2)
    mark('run_done')

    # ⑨ 长尾定格：画面停在输出上，给后期讲 %40 与旁白收尾留时间
    time.sleep(48.0)
    mark('end')

    open(DONE, 'w').write('ok\n')
    time.sleep(3.0)
    os.kill(pid, 9)


if __name__ == '__main__':
    main()
