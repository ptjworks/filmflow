"""Previews before paid video: animatics and storyboard boards from keyframes."""
from __future__ import annotations

from . import animatic, boards


def register(cmds) -> None:
    """Add the ``animatic`` and ``boards`` commands to the top-level parser."""
    animatic.register(cmds)
    boards.register(cmds)
