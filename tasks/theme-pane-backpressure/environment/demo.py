"""After repair, only the paused pane times out. Foot gets one palette and the hook runs."""

import os
import select
import signal
import termios
import time
import tty
from contextlib import ExitStack

from switch import apply_theme


class TerminalIO:
    write = staticmethod(os.write)

    def now_ms(self):
        return time.monotonic_ns() // 1_000_000

    def wait_writable(self, fds, timeout_ms):
        return set(select.select([], list(fds), [], timeout_ms / 1000)[1])

    def publish(self, name, value):
        print(f"Published {name!r} = {value!r}")

    def hook(self):
        print("Theme hook ran")


def terminal(stack):
    master, slave = os.openpty()
    for fd in (slave, master):
        stack.callback(os.close, fd)
        os.set_blocking(fd, False)
    tty.setraw(slave)
    return master, slave


def pause(fd):
    termios.tcflow(fd, termios.TCOOFF)
    # Some PTYs still accept a little output after flow control stops.
    for _ in range(128):
        try:
            os.write(fd, b"." * 4096)
        except BlockingIOError:
            return
    raise RuntimeError("Could not stall the private output queue")


def watchdog(*_):
    raise SystemExit("Stopped after 2 seconds. The theme switch exceeded its 150 ms budget.")


def main():
    frame = b"\x1b]10;#eceff4\x07\x1b]11;#2e3440\x07"
    with ExitStack() as stack:
        _, pane = terminal(stack)
        reader, foot = terminal(stack)
        pause(pane)
        print("Paused the first tmux pane. Foot is ready and appears twice.", flush=True)
        result = apply_theme("dark", frame, [pane], [foot, foot], TerminalIO(), 150)
        print(f"tmux {result[pane]!r}, Foot {result[foot]!r}")
        data = bytearray()
        while select.select([reader], [], [], 0.02)[0]:
            chunk = os.read(reader, 4096)
            if not chunk:
                break
            data.extend(chunk)
        print(f"Foot received exactly one intact palette = {data == frame}")


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, watchdog)
    signal.alarm(2)
    try:
        main()
    finally:
        signal.alarm(0)
