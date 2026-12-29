"""Last stage of a desktop theme switch."""

from palette import deliver


def apply_theme(mode, frame, tmux, foot, io, budget_ms):
    outcomes = {}
    for pane in tmux:
        outcomes[pane] = deliver(io, pane, frame)
    io.publish("COLORFGBG", "15;0" if mode == "dark" else "0;15")
    for terminal in foot:
        outcomes[terminal] = deliver(io, terminal, frame)
    io.hook()
    return outcomes
