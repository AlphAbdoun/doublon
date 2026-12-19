from __future__ import annotations

import csv
import io
from pathlib import Path

from doublon import actions
from doublon.actions import free_destination, human_size, move_to_folder, move_to_trash, write_report
from doublon.cli import main
from doublon.grouping import Group
from doublon.photo import Photo

from conftest import scene


def test_free_destination_never_overwrites(tmp_path):
    target = tmp_path / "a.jpg"
    assert free_destination(target) == target
    target.write_bytes(b"1")
    (tmp_path / "a (2).jpg").write_bytes(b"2")
    assert free_destination(target).name == "a (3).jpg"


def test_move_keeps_layout_under_root(tmp_path):
    root = tmp_path / "Photos"
    (root / "2024").mkdir(parents=True)
    src = root / "2024" / "img.jpg"
    src.write_bytes(b"data")
    target = tmp_path / "Doublons"
    result = move_to_folder([src], target, roots=[root])
    assert result.errors == []
    assert (target / "Photos" / "2024" / "img.jpg").read_bytes() == b"data"
    assert not src.exists()


def test_move_refuses_files_already_in_target(tmp_path):
    target = tmp_path / "Doublons"
    target.mkdir()
    inside = target / "x.jpg"
    inside.write_bytes(b"x")
    result = move_to_folder([inside], target)
    assert result.moved == [] and len(result.errors) == 1
    assert inside.exists()


def test_trash_reports_failures(tmp_path, monkeypatch):
    calls: list[str] = []

    def fake(path: str) -> None:
        if path.endswith("bad.jpg"):
            raise OSError("locked")
        calls.append(path)

    monkeypatch.setattr(actions, "send2trash", fake)
    result = move_to_trash([tmp_path / "ok.jpg", tmp_path / "bad.jpg"])
    assert [p.name for p, _ in result.moved] == ["ok.jpg"]
    assert [p.name for p, _ in result.errors] == ["bad.jpg"]


def test_report_marks_keeper():
    keep = Photo(Path("k.jpg"), 10, 0, 4, 3, "a", 0, 0)
    extra = Photo(Path("e.jpg"), 5, 0, 2, 1, "b", 0, 0)
    out = io.StringIO()
    write_report([Group("similar", [keep, extra])], out)
    rows = list(csv.reader(io.StringIO(out.getvalue())))
    assert rows[1][:3] == ["1", "similar", "keep"] and rows[2][2] == "extra"


def test_human_size():
    assert human_size(512) == "512 o"
    assert human_size(1536) == "1,5 Ko"
    assert human_size(5 * 1024**3) == "5,0 Go"


def test_cli_writes_csv(tmp_path, make_photo, capsys):
    make_photo("a/one.jpg", scene(3))
    make_photo("b/one.jpg", scene(3))
    out = tmp_path / "report.csv"
    assert main([str(tmp_path / "a"), str(tmp_path / "b"), "--csv", str(out), "--no-cache"]) == 0
    rows = list(csv.reader(out.open()))
    assert len(rows) == 3
    assert "1 groups" in capsys.readouterr().err


def test_cli_rejects_missing_folder(tmp_path):
    assert main([str(tmp_path / "nope")]) == 2
