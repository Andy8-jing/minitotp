#!/usr/bin/env python3
"""在真实 zsh（pty）里按真人节奏"打字"执行演示命令。
绕过 macOS 输入法：字符直接写入伪终端主设备，不经过键盘事件。
等待策略：输出静止（0.9s 无新输出）才继续下一条，避免与 pip 网络重试交错。"""
import os, pty, time, sys, threading, fcntl, termios, struct

ROWS, COLS = 24, 110
HOME = '/tmp/totp-demo'
VENV = os.path.join(HOME, '.venv')
LOG = '/tmp/recdemo/pty.log'
LAST = [time.time()]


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
            sys.stdout.buffer.write(data); sys.stdout.buffer.flush()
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
        # 使用官方 PyPI（与文档一致）；不要设镜像，清华源尚未收录 minitotp
        os.execvpe('zsh', ['zsh', '-f'], env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', ROWS, COLS, 0, 0))
    threading.Thread(target=pump, args=(fd,), daemon=True).start()

    def w(b):
        os.write(fd, b)

    def type_text(text, per_char=0.15):
        for ch in text:
            w(ch.encode()); time.sleep(per_char)

    def wait_idle(gap=0.9, timeout=60):
        t0 = time.time()
        while time.time() - LAST[0] < gap:
            if time.time() - t0 > timeout:
                return
            time.sleep(0.05)
        time.sleep(0.25)

    T0 = time.time()
    def mark(name):
        with open('/tmp/recdemo/steps.log', 'a') as f:
            f.write(f'{time.time()-T0:.2f}\t{name}\n')

    time.sleep(0.6)
    w(b'\x0c')          # Ctrl-L 清屏并重绘提示符
    time.sleep(0.5)

    mark('type1_start'); type_text('pip install minitotp'); time.sleep(0.55); w(b'\r')
    wait_idle(1.0); mark('install1_done')
    time.sleep(4.0)      # 让观众看清结果

    mark('type2_start'); type_text('pip install "minitotp[qr]"'); time.sleep(0.55); w(b'\r')
    wait_idle(1.0); mark('install2_done')
    time.sleep(4.5)

    mark('type3_start'); type_text('pip show minitotp'); time.sleep(0.55); w(b'\r')
    wait_idle(1.0); mark('show_done')
    time.sleep(15.0)  # 结尾留白，避免退出后露出外壳提示符被录进来      # 结尾留白，便于剪到旁白结束
    os.kill(pid, 9)


if __name__ == '__main__':
    main()
