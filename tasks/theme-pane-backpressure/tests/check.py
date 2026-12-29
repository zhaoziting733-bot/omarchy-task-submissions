"""Drive the two terminal helpers with scripted queues and a monotonic clock."""

import sys
from collections import deque
from itertools import permutations

sys.path.insert(0, "/app")
from switch import apply_theme

DARK = b"\x1b]10;#f8f8f2\x07\x1b]11;#282a36\x07"
LIGHT = b"\x1b]10;#343434\x1b\\\x1b]11;#fcfcfc\x1b\\"


class Desk:
    def __init__(self, frame, fds, budget, plans, events):
        self.frame = frame
        self.elapsed = 0
        self.budget = budget
        self.plans = {fd: deque(plan) for fd, plan in plans.items()}
        self.events = deque(events)
        self.ready = set(fds)
        self.blocked = set()
        self.turn = set()
        self.buffers = {fd: b"" for fd in fds}
        self.calls = []

    def now_ms(self):
        return 853_097 + self.elapsed

    def write(self, fd, data):
        assert not self.calls, "late write after publishing"
        assert self.elapsed < self.budget, "write at or past deadline"
        assert fd in self.ready, "duplicate output or retry without readiness"
        if not self.turn:
            self.turn = self.ready.copy()
        assert fd in self.turn, "a runnable peer missed its turn"
        self.turn.remove(fd)
        suffix = self.frame[len(self.buffers[fd]):]
        assert data == suffix and suffix, "repeated, lost or reordered bytes"

        plan = self.plans.get(fd)
        step = plan.popleft() if plan else len(suffix)
        if isinstance(step, tuple):
            step, cost = step
            self.elapsed += cost
        if step == "interrupt":
            raise InterruptedError
        if step == "gone":
            self.ready.remove(fd)
            raise OSError(5, "pane closed")
        if step == "block":
            self.ready.remove(fd)
            self.blocked.add(fd)
            raise BlockingIOError
        count = min(step, len(suffix))
        self.buffers[fd] += bytes(data[:count])
        if count == len(suffix):
            self.ready.remove(fd)
        return count

    def wait_writable(self, fds, timeout_ms):
        assert not self.calls, "late wait"
        assert not self.ready, "waiting while another terminal can write"
        assert self.blocked and set(fds) == self.blocked, "wait on all stalled writers"
        assert type(timeout_ms) is int and 0 < timeout_ms <= self.budget - self.elapsed, (
            "wait exceeded the shared budget"
        )
        end = self.elapsed + timeout_ms
        if not self.events or self.events[0][0] > end:
            self.elapsed = end
            return set()
        at, wake = self.events.popleft()
        self.elapsed = max(self.elapsed, at)
        if wake == "interrupt":
            raise InterruptedError
        assert wake <= self.blocked
        self.blocked -= wake
        self.ready.update(wake)
        return set(wake)

    def publish(self, name, value):
        assert self.elapsed >= self.budget or not (self.ready or self.blocked), (
            "published before broadcast finished"
        )
        self.calls.append((name, value))

    def hook(self):
        self.calls.append("theme-set")


def check(tmux, foot, expect, *, plans=None, events=(), budget=13, mode="dark",
          frame=None, prefixes=None, end=None):
    frame = frame or (DARK if mode == "dark" else LIGHT)
    original = tmux.copy(), foot.copy()
    assert set(tmux + foot) == set(expect)
    desk = Desk(frame, tmux + foot, budget, plans or {}, events)
    result = apply_theme(mode, frame, tmux, foot, desk, budget)
    assert (tmux, foot) == original, "caller's discovery lists changed"
    assert isinstance(result, dict) and result == expect, (result, expect)
    colors = "15;0" if mode == "dark" else "0;15"
    assert desk.calls == [("COLORFGBG", colors), "theme-set"], desk.calls
    for fd, status in expect.items():
        wanted = frame if status == "sent" else frame[:(prefixes or {}).get(fd, 0)]
        assert desk.buffers[fd] == wanted, (fd, status, desk.buffers[fd])
    if end is not None:
        assert desk.elapsed == end, (desk.elapsed, end)


def main():
    # Paused tmux, healthy peer, duplicated Foot output.
    check([7, 9], [5, 5], {7: "timeout", 9: "sent", 5: "sent"},
          plans={7: ["block"]}, end=13)
    check([], [], {}, mode="light", end=0)
    check([8, 8], [8, 42], {8: "timeout", 42: "timeout"}, budget=0)
    check([], [8, 8], {8: "gone"}, plans={8: ["gone"]}, mode="light")
    check([0], [0, 9], {0: "sent", 9: "sent"}, end=0)
    check([3], [6], {3: "sent", 6: "sent"}, mode="light",
          plans={3: [1, "interrupt", 2], 6: [2, 1, 3, 4]}, end=0)
    check([4, 2], [8], {4: "timeout", 2: "timeout", 8: "timeout"},
          plans={fd: ["block"] for fd in (4, 2, 8)}, budget=7, end=7)
    # Writing consumes time too. A completed final write still counts.
    check([9], [], {9: "timeout"}, plans={9: [(3, 6), ("block", 1)]},
          prefixes={9: 3}, events=[(11, {9})], budget=11, end=11)
    check([9], [], {9: "sent"}, plans={9: [(500, 3)]}, budget=3, end=3)
    check([9], [], {9: "sent"}, plans={9: [(500, 4)]}, budget=3, end=4)
    # Whichever terminal goes first uses the entire budget.
    check([2], [8], {2: "timeout", 8: "timeout"},
          plans={fd: [("interrupt", 3)] for fd in (2, 8)}, budget=3, end=3)
    check([1], [], {1: "timeout"}, plans={1: [("interrupt", 2)]}, budget=2)
    check([], [11], {11: "timeout"}, plans={11: [(5, 2)]}, budget=2,
          prefixes={11: 5})

    # The same descriptors change roles across calls and discovery orders.
    for i, (slow, lost, ok, stuck) in enumerate(permutations([3, 17, 81, 106])):
        order = [3, 17, 81, 106]
        frame = (LIGHT if i % 2 else DARK) + bytes(range(256)) * (i + 1)
        check(order[:2], order[2:] + [slow, ok],
              {slow: "sent", lost: "gone", ok: "sent", stuck: "timeout"},
              plans={slow: [i + 1, "block", "block", "interrupt", 4],
                     lost: [2, "block", "gone"], ok: [1, 2, 1],
                     stuck: [5, "block", "block"]},
              events=[(1, set()), (2, "interrupt"), (4, {lost, slow}),
                      (6, {stuck}), (9, {slow})],
              budget=10, end=10, mode="light" if i % 2 else "dark",
              frame=frame, prefixes={lost: 2, stuck: 5})

    # A second theme reuses a formerly paused descriptor with a fresh palette.
    check([7], [9, 7], {7: "sent", 9: "sent"}, mode="light",
          plans={7: ["block", 3], 9: ["block"]}, events=[(8, {7, 9})], end=8)
    print("Palette delivery, shared deadline and hook checks passed")


if __name__ == "__main__":
    main()
