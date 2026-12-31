"""Terminal input helper shared by specialist agents.

Specialists call ask_user() instead of input() so the front-end (the Rich
CLI) can suspend any live display while the user types.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext

InputGuard = Callable[[], AbstractContextManager[object]]

_input_guard: InputGuard = nullcontext


def set_input_guard(guard: InputGuard) -> None:
    """Register a context-manager factory entered around every prompt."""
    global _input_guard
    _input_guard = guard


def input_guard() -> AbstractContextManager[object]:
    """Return a fresh guard for code that prompts without ask_user()."""
    return _input_guard()


def ask_user(prompt: str, details: str | None = None) -> str:
    """Prompt the user on stdin, pausing any registered live display.

    Args:
        prompt: Single-line prompt passed to input(). Keep it short and
            newline-free so readline/libedit can redraw it correctly.
        details: Optional multi-line context printed before the prompt.

    Returns:
        The user's raw response.
    """
    with _input_guard():
        if details:
            print(details)
        return input(prompt)
