# A paused pane freezes the rest of a theme switch

I hit Ctrl+S in a tmux pane, then changed from light to dark. The theme name changed, but a second pane and a Foot window kept the light palette. My theme hook only ran when I returned to the first pane and pressed Ctrl+Q.

Run `python /app/demo.py` to see this with private pseudo-terminals. This is a small offline model of the two terminal helpers. Fix `/app/switch.py` and, if needed, `/app/palette.py`. Only those two files carry over. Keep the existing entry point.

```python
apply_theme(mode, frame, tmux, foot, io, budget_ms)
```

The two lists contain open nonblocking writer descriptors. A terminal can appear more than once, even across the lists. Send the same nonempty byte string `frame` once to each distinct descriptor. It can contain several control sequences. Keep all progress local to this call. The caller owns the lists and descriptors.

Use the supplied synchronous interface for all I/O and timing. There is no need for background work.

* `io.now_ms()` reads a monotonic clock in integer milliseconds. The whole broadcast has one budget measured from entry. Never start a write at or after the deadline. Zero budget means no writes. A write started in time can finish past the deadline. Keep its result.
* `io.write(fd, data)` sends bytes and returns the number accepted, from one to the length offered. Offer the entire unsent suffix. Keep the offset across short writes and interruptions. An `InterruptedError` consumes no bytes. A `BlockingIOError` means the descriptor must wait for readiness. Any other `OSError` retires just that terminal.
* Give each runnable terminal one attempt per round before retrying a partial or interrupted write. Start with all terminals runnable. As long as any can still make progress, keep working on them. When all unfinished terminals are blocked, call `io.wait_writable(fds, timeout_ms)` on all of them together. Pass a positive integer no larger than the remaining budget. Retry only descriptors it reports ready. The returned set can be empty, a wakeup can be spurious, and a wait can raise `InterruptedError`. Recheck the clock after waiting. Do not poll a blocked terminal by writing to it.

Return a dictionary keyed by each distinct descriptor. Use `"sent"` for a complete frame, `"gone"` for a permanent write error and `"timeout"` for anything still unfinished when time runs out. Finish early when all terminals are done. Finish before returning, without deferred writes.

After the broadcast, call `io.publish("COLORFGBG", value)` exactly once, then `io.hook()` exactly once. Use `"15;0"` for dark mode and `"0;15"` for light mode. This final step is outside the budget and still runs if every terminal failed, the budget was zero or both lists were empty.
