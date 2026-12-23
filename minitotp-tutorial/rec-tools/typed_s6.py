#!/usr/bin/env python3
"""S6 Node / Go 速览（v4：加上「看源码」环节，回归稳定的静止判定）
顺序：下载 → 看示例源码（cat -n）→ 运行测试 → 换另一种语言重复。
屏幕 1920×1080 / Terminal 105×26；Go 源码 25 行，先 clear 让提示符滚出，正好铺满一屏。
用法：在已有标签页执行 `python3 -u rec-tools/typed_s6.py`
"""
import os, pty, time, sys, threading, fcntl, termios, struct

ROWS, COLS = 26, 105
HOME = '/Users/apple/work/doubao/minitotp-tutorial'
LOG = '/tmp/recdemo/pty_s6.log'
DONE = '/tmp/recdemo/s6.done'
STEPS = '/tmp/recdemo/steps_s6.log'
LAST = [time.time()]

if os.path.exists(DONE):
    os.remove(DONE)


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
        env['PROMPT_EOL_MARK'] = ''
        env['TERM'] = 'xterm-256color'
        os.execvpe('zsh', ['zsh', '-f'], env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', ROWS, COLS, 0, 0))
    threading.Thread(target=pump, args=(fd,), daemon=True).start()

    T0 = time.time()

    def mark(name):
        with open(STEPS, 'a') as f:
            f.write('%.2f\t%s\n' % (time.time() - T0, name))

    def w(b):
        os.write(fd, b)

    def type_text(text, per_char=0.11):
        for ch in text:
            w(ch.encode('utf-8'))
            time.sleep(per_char)

    def cmd(text, per_char=0.11, hold=0.55):
        type_text(text, per_char)
        time.sleep(hold)
        w(b'\r')

    def wait_idle(gap=0.9, timeout=120):
        t0 = time.time()
        while time.time() - LAST[0] < gap:
            if time.time() - t0 > timeout:
                return
            time.sleep(0.05)
        time.sleep(0.25)

    time.sleep(0.8)
    w(b'\x0c')
    time.sleep(0.5)
    mark('cleared')

    # ── Node：下载 ────────────────────────────────────────
    cmd('cd node-demo', 0.11, 0.45)
    time.sleep(0.4)
    mark('node_cd')
    cmd('npm install ../../release/minitotp-0.2.1.tgz')
    wait_idle(1.0)
    mark('node_install')
    time.sleep(1.8)

    # ── Node：看源码 ──────────────────────────────────────
    cmd('clear', 0.13, 0.35)
    time.sleep(0.35)
    cmd('cat -n index.js', 0.13, 0.45)
    wait_idle(0.8, 10)
    mark('node_src')
    time.sleep(5.5)

    # ── Node：运行测试 ────────────────────────────────────
    cmd('node index.js')
    wait_idle(1.2)
    mark('node_run')
    time.sleep(3.0)

    # ── Go：下载 ─────────────────────────────────────────
    cmd('cd ../go-demo', 0.11, 0.45)
    time.sleep(0.35)
    mark('go_cd')
    cmd('GOPROXY=https://goproxy.cn,direct go get github.com/Andy8-jing/minitotp/TOTP-SDK/sdk/go@v0.2.1', 0.05)
    wait_idle(1.8)
    mark('go_get')
    time.sleep(1.0)

    # ── Go：看源码（先 clear，让 25 行源码正好铺满）──────────
    cmd('clear', 0.13, 0.35)
    time.sleep(0.35)
    cmd('cat -n main.go', 0.13, 0.45)
    wait_idle(0.8, 10)
    mark('go_src')
    time.sleep(5.5)

    # ── Go：运行测试 ──────────────────────────────────────
    cmd('go run .')
    wait_idle(1.5)
    mark('go_run')
    time.sleep(8.0)

    time.sleep(5.0)     # 长尾定格
    mark('end')

    open(DONE, 'w').write('ok\n')
    time.sleep(3.0)
    os.kill(pid, 9)


if __name__ == '__main__':
    main()
