"""This computer's own ways of doing things: winsys on Windows, linsys on Linux. (Mac code doesn't come here.)"""
import sys

if sys.platform.startswith("linux"):
    from . import linsys as system
else:
    from . import winsys as system

__all__ = ["system"]
