"""Send the current terminal colors to one pane."""


def deliver(io, fd, frame):
    remaining = frame
    while remaining:
        try:
            n = io.write(fd, remaining)
        except InterruptedError:
            continue
        except BlockingIOError:
            io.wait_writable([fd], 30_000)
        except OSError:
            return "gone"
        else:
            remaining = remaining[n:]
    return "sent"
