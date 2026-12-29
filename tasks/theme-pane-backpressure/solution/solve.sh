#!/bin/bash
set -eu
cd /app
cat > palette.py <<'PY'
"""Deliver a frame to all reachable terminals within one deadline."""


def broadcast(io, descriptors, frame, deadline):
    pending = dict.fromkeys(descriptors, 0)
    ready = set(pending)
    result = {}
    while pending:
        remaining = deadline - io.now_ms()
        if remaining <= 0:
            break
        if not ready:
            try:
                ready.update(io.wait_writable(list(pending), remaining))
            except InterruptedError:
                pass
            continue

        for fd in tuple(ready):
            if io.now_ms() >= deadline:
                break
            try:
                pending[fd] += io.write(fd, frame[pending[fd]:])
            except InterruptedError:
                continue
            except BlockingIOError:
                ready.remove(fd)
                continue
            except OSError:
                result[fd] = "gone"
            else:
                if pending[fd] < len(frame):
                    continue
                result[fd] = "sent"
            del pending[fd]
            ready.remove(fd)

    result.update(dict.fromkeys(pending, "timeout"))
    return result
PY
cat > switch.py <<'PY'
"""Last stage of a desktop theme switch."""

from palette import broadcast


def apply_theme(mode, frame, tmux, foot, io, budget_ms):
    deadline = io.now_ms() + budget_ms
    outcomes = broadcast(io, [*tmux, *foot], frame, deadline)
    io.publish("COLORFGBG", "15;0" if mode == "dark" else "0;15")
    io.hook()
    return outcomes
PY
