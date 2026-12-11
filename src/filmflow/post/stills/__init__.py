"""Still-image fixes: patch an edited region back into an approved keyframe, fill small marks."""
from __future__ import annotations

import argparse
from functools import partial

from . import fill, patch


def register(cmds) -> None:
    """Add the ``still`` command group to the top-level parser."""
    still = cmds.add_parser("still", help="repair keyframes: patch an edit or fill small marks")
    actions = still.add_subparsers(
        dest="still_action",
        required=True,
        parser_class=partial(argparse.ArgumentParser, allow_abbrev=False),
    )
    patch.register(actions)
    fill.register(actions)
