"""What's on screen at a point (app, kind of thing, its name), for checking where Roxxe pointed."""
import sys

from AppKit import NSRunningApplication
from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementCopyElementAtPosition,
                                 AXUIElementCreateSystemWide, AXUIElementGetPid)


def attr(e, a):
    err, v = AXUIElementCopyAttributeValue(e, a, None)
    return v if err == 0 else None


def at(x: float, y: float) -> str:
    err, el = AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), float(x), float(y), None)
    if err != 0 or el is None:
        return "(nothing)"
    _, pid = AXUIElementGetPid(el, None)
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    name = attr(el, "AXTitle") or attr(el, "AXDescription") or attr(el, "AXValue") or ""
    parent = attr(el, "AXParent")
    pname = (attr(parent, "AXTitle") or attr(parent, "AXDescription") or "") if parent is not None else ""
    return f"{app.localizedName() if app else pid} | {attr(el, 'AXRole')} | {str(name)[:50]!r} | in {str(pname)[:40]!r}"


if __name__ == "__main__":
    print(at(float(sys.argv[1]), float(sys.argv[2])))
