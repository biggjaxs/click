"""A Mac running the big, slow brain asks the hub to wait longer; any other Mac keeps the usual time limits."""
import asyncio
from types import SimpleNamespace

import pytest

from app.orchestrator import Orchestrator


@pytest.mark.parametrize("caps,finishes", [({}, False), ({"patience": 8}, True)])
def test_waits_longer_for_the_big_brain(caps, finishes):
    async def slow():
        await asyncio.sleep(0.15)
        return "ok"

    me = SimpleNamespace(deps=SimpleNamespace(link=SimpleNamespace(capabilities=caps)))
    if finishes:
        assert asyncio.run(Orchestrator._wait_model(me, slow(), 0.05)) == "ok"
    else:
        with pytest.raises(asyncio.TimeoutError):
            asyncio.run(Orchestrator._wait_model(me, slow(), 0.05))
