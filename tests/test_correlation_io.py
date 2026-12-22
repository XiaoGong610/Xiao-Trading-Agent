"""correlation.py must never block: bounded stdin read and a hard deadline on the price download. No network."""
import io
import time

import pandas as pd
import pytest


def test_download_returns_data(corr):
    fake = pd.DataFrame({"x": [1, 2]})
    out = corr.download_with_deadline(["AAA"], "6mo", deadline_s=5, downloader=lambda *a, **k: fake)
    assert out is fake


def test_download_hang_raises_timeout(corr):
    def hang(*a, **k):
        time.sleep(30)
    t0 = time.time()
    with pytest.raises(TimeoutError):
        corr.download_with_deadline(["AAA"], "6mo", deadline_s=0.3, downloader=hang)
    assert time.time() - t0 < 5


def test_download_error_propagates(corr):
    def boom(*a, **k):
        raise ValueError("bad ticker")
    with pytest.raises(ValueError):
        corr.download_with_deadline(["AAA"], "6mo", deadline_s=5, downloader=boom)


def test_stdin_tty_returns_empty(corr, monkeypatch):
    class Tty(io.StringIO):
        def isatty(self):
            return True
    monkeypatch.setattr(corr.sys, "stdin", Tty("ignored"))
    assert corr.read_piped_stdin(wait_s=0.1) == ""


def test_stdin_silent_pipe_times_out(corr, monkeypatch):
    import os
    r, w = os.pipe()                      # write end stays open and silent, like a stuck agent shell
    monkeypatch.setattr(corr.sys, "stdin", os.fdopen(r))
    t0 = time.time()
    assert corr.read_piped_stdin(wait_s=0.3) == ""
    assert time.time() - t0 < 3
    os.close(w)


def test_stdin_pipe_with_data(corr, monkeypatch):
    import os
    r, w = os.pipe()
    os.write(w, b'[{"ticker": "AAA"}]\n')
    os.close(w)
    monkeypatch.setattr(corr.sys, "stdin", os.fdopen(r))
    assert corr.read_piped_stdin(wait_s=1) == '[{"ticker": "AAA"}]'
