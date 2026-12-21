"""Receiver tests use the isolated dependencies declared in receiver.py."""
from importlib.util import find_spec
from pathlib import Path
import sys
import unittest

if any(find_spec(name) is None for name in ("aiohttp", "av", "PIL", "pylibairplay")):
    raise unittest.SkipTest("Windows receiver dependencies are not installed")

# The receiver runs as a script and imports its sibling modules by name.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "integrations" / "wireless-iphone"))
