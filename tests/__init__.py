"""Tests for Jarvis-FOSS.

The test process always uses a temporary HOME / XDG_CONFIG_HOME so no test
can read or write the real user configuration.
"""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile

_TEST_HOME = tempfile.mkdtemp(prefix="jarvis-foss-tests-")
os.environ["HOME"] = _TEST_HOME
os.environ["XDG_CONFIG_HOME"] = os.path.join(_TEST_HOME, ".config")
atexit.register(shutil.rmtree, _TEST_HOME, ignore_errors=True)
