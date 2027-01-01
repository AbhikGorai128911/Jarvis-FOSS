"""Tests for Jarvis-FOSS.

The test process always uses a temporary HOME / XDG_CONFIG_HOME so no test
can read or write the real user configuration.
"""

from __future__ import annotations

import asyncio
import atexit
import os
import shutil
import tempfile
import unittest

_TEST_HOME = tempfile.mkdtemp(prefix="jarvis-foss-tests-")
os.environ["HOME"] = _TEST_HOME
os.environ["XDG_CONFIG_HOME"] = os.path.join(_TEST_HOME, ".config")
atexit.register(shutil.rmtree, _TEST_HOME, ignore_errors=True)


def _non_debug_asyncio_runner(self) -> None:
    """Give IsolatedAsyncioTestCase a fast, non-debug event loop.

    Python's IsolatedAsyncioTestCase uses ``asyncio.Runner(debug=True)`` by
    default.  Debug mode records stack traces for every timer wake-up, which
    makes Textual's headless pilot CPU-idle checks unnecessarily slow.
    """
    assert self._asyncioRunner is None, "asyncio runner is already initialized"
    self._asyncioRunner = asyncio.Runner(
        debug=False, loop_factory=self.loop_factory
    )


unittest.IsolatedAsyncioTestCase._setupAsyncioRunner = (
    _non_debug_asyncio_runner
)
