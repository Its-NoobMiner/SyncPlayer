import runpy
from pathlib import Path

import pytest


relocate = runpy.run_path(str(Path(__file__).parents[1] / "deploy/relocate-data.py"))["relocate"]


def test_relocate_keeps_existing_reader_and_is_repeatable(tmp_path):
    old = tmp_path / "legacy"
    new = tmp_path / "install" / "config"
    old.mkdir()
    (old / "config.json").write_text("existing")
    try:
        relocate(old, new)
    except OSError as error:
        if getattr(error, "winerror", None) == 1314:
            pytest.skip("Windows user cannot create a directory symlink")
        raise
    assert old.is_symlink()
    assert (old / "config.json").read_text() == (new / "config.json").read_text() == "existing"
    relocate(old, new)


def test_relocate_rolls_back_if_link_creation_fails(tmp_path, monkeypatch):
    old = tmp_path / "legacy"
    new = tmp_path / "install" / "config"
    old.mkdir()
    (old / "config.json").write_text("existing")

    def fail(*args, **kwargs):
        raise OSError("link failed")

    monkeypatch.setattr(Path, "symlink_to", fail)
    with pytest.raises(OSError, match="link failed"):
        relocate(old, new)
    assert not new.exists()
    assert (old / "config.json").read_text() == "existing"
