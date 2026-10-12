"""The self-test that installers run must pass from source as well."""

import json
import os

from conftest import needs_ffmpeg
from viautu import engine, selftest


@needs_ffmpeg
def test_selftest_passes(tmp_path):
    report = tmp_path / "report.json"
    assert selftest.run(str(report)) == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["ok"] and all(c["ok"] for c in data["checks"].values())


def test_no_console_flags_only_on_windows():
    assert (engine.NO_WINDOW != {}) == (os.name == "nt")


def test_bundled_ffmpeg_lookup_is_harmless_from_source():
    path_before = os.environ.get("PATH")
    engine.use_bundled_ffmpeg()          # no packaging/ffmpeg folder next to the source: nothing changes
    assert os.environ.get("PATH") == path_before
