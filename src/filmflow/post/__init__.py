"""Post-production commands.

These commands work on media files directly: they read the inputs you name and
write a new output file plus a JSON report next to it. They never change an
input, never contact a paid provider, and do not need a filmflow project unless
a command says so.

Each group registers its own top-level commands. A command sets
``handler=<function(args) -> int>`` with ``set_defaults``; ``filmflow.cli``
calls that handler before any project is loaded.
"""
from __future__ import annotations

from . import audio, preview, stills, video

GROUPS = (audio, video, stills, preview)


def register(cmds) -> None:
    for group in GROUPS:
        group.register(cmds)
