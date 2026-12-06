from dashlight.web.store import migrate_data_dir


def test_migrates_old_dir(tmp_path):
    old, new = tmp_path / "obd-diag", tmp_path / "dashlight"
    old.mkdir()
    (old / "history.db").write_text("x")
    assert migrate_data_dir(old, new) is True
    assert (new / "history.db").read_text() == "x" and not old.exists()


def test_never_overwrites_new_dir(tmp_path):
    old, new = tmp_path / "obd-diag", tmp_path / "dashlight"
    old.mkdir()
    new.mkdir()
    (new / "history.db").write_text("keep")
    assert migrate_data_dir(old, new) is False
    assert (new / "history.db").read_text() == "keep" and old.exists()


def test_nothing_to_migrate(tmp_path):
    assert migrate_data_dir(tmp_path / "obd-diag", tmp_path / "dashlight") is False
