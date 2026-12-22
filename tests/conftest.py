"""Shared helpers: load scripts with hyphenated names as modules."""
import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def load_script(filename, name=None):
    spec = importlib.util.spec_from_file_location(name or filename.replace("-", "_")[:-3], SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod      # dataclasses look their module up here
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def ccb():
    return load_script("cc-backtest.py")


@pytest.fixture(scope="session")
def ccc():
    return load_script("cc-check.py")


@pytest.fixture(scope="session")
def osc():
    return load_script("option-scores.py")


@pytest.fixture(scope="session")
def cyc():
    return load_script("crypto-cycle.py")


@pytest.fixture(scope="session")
def corr():
    return load_script("correlation.py")
