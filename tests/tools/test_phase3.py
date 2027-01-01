import json
from contextlib import nullcontext
from pathlib import Path

import pytest

import flash_keys as flash
import issue_keys as keys
from tools.src.dual_findmy.formats import convert


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def test_apple_and_invalid_slot(capsys):
    with pytest.raises(ValueError):
        keys.issue("demo", "apple")
    keys.issue("demo", "apple", True)
    folder = Path("output/demo")
    secret = json.loads((folder / "private/demo_devices.json").read_bytes())[0][
        "privateKey"
    ]
    assert secret not in capsys.readouterr().out
    assert set(json.loads((folder / "device.json").read_bytes())) == {
        "name",
        "apple_id",
    }
    assert len(flash.load(folder, "apple")["apple"]) == 4096
    with pytest.raises(FileExistsError):
        keys.issue("demo", "apple", True)
    (folder / "device/google.dfmk").write_bytes(
        (folder / "device/apple.dfmk").read_bytes()
    )
    with pytest.raises(ValueError):
        flash.load(folder, "google")


def test_lost_reply(monkeypatch):
    calls = []
    answers = iter(["new", "CREATE"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))

    def fake(action, **args):
        calls.append(action)
        if action == "list":
            return {"items": [["registered", "board"]] if "create" in calls else []}
        if action == "create":
            raise TimeoutError
        assert args == {"id": "registered"}
        return {"google_id": "registered", "eid": "ae" * 20}

    monkeypatch.setattr(keys, "google", fake)
    with pytest.raises(TimeoutError):
        keys.issue("board", "both", True)
    root = Path("output/board")
    first = (root / "device/apple.dfmk").read_bytes()
    with pytest.raises(ValueError):
        flash.load(root, "both")
    keys.issue("board", "both", retry=True)
    assert calls == ["list", "create", "list", "existing"]
    assert first == (root / "device/apple.dfmk").read_bytes()
    assert set(flash.load(root, "both")) == {"apple", "google"}
    assert json.loads((root / "device.json").read_bytes())["google_id"] == "registered"


def test_google_only(monkeypatch):
    replies = iter(["existing", "1"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    responses = iter(
        [{"items": [["example", "name"]]}, {"google_id": "example", "eid": "01" * 20}]
    )
    monkeypatch.setattr(keys, "google", lambda *a, **kw: next(responses))
    keys.issue("single", "google")
    folder = Path("output/single")
    assert not (folder / "private").exists()
    assert flash.load(folder, "google")["google"][:20] == bytes([1]) * 20


class Board:
    identity = "board"

    def __init__(self):
        self.data = {"apple": flash.EMPTY, "google": flash.EMPTY}
        self.calls = []
        self.started = True
        self.corrupt = False
        self.writes = []

    def loader(self):
        return nullcontext()

    def command(self, cmd):
        self.calls.append(cmd)
        if cmd in ("stop", "resume"):
            self.started = cmd == "resume"
        return dict(
            state="ACTIVE" if self.started else "IDLE",
            version="test",
            active=str(int(self.started)),
            stopped=str(int(not self.started)),
            **{k: flash.slot(k, v) for k, v in self.data.items()},
        )

    def read(self):
        return self.data.copy()

    def write(self, changes):
        assert not self.started
        assert list(Path("output").glob("backup-*/READY"))
        self.writes.append(set(changes))
        self.data.update(changes)
        if self.corrupt:
            self.data["google"] = flash.EMPTY


def record(name, n):
    return convert(name + "-raw", bytes([n]) * flash.SIZES[name], None).ljust(
        4096, b"\xff"
    )


def test_flash_and_restore():
    board = Board()
    initial = flash.inspect(board)
    both = {"apple": record("apple", 1), "google": record("google", 2)}
    flash.program(board, initial, both, False)
    assert not board.started
    flash.program(board, flash.inspect(board), {"google": record("google", 3)}, True)
    assert board.started and board.data["apple"] == both["apple"]
    assert board.writes == [{"apple", "google"}, {"google"}]
    saved = [flash.load(p, "both", True) for p in Path("output").glob("backup-*")]
    assert initial in saved and both in saved
    flash.program(board, flash.inspect(board), both, False)
    assert board.data == both and not board.started


def test_readback_failure():
    board = Board()
    board.corrupt = True
    with pytest.raises(flash.BoardError, match="Readback"):
        flash.program(
            board, flash.inspect(board), {"google": record("google", 3)}, True
        )
    assert not board.started and "resume" not in board.calls


def test_stop_not_persisted(monkeypatch):
    board = Board()
    initial = flash.inspect(board)
    monkeypatch.setattr(board, "command", lambda _: {"active": "0", "stopped": "0"})
    with pytest.raises(flash.BoardError, match="persisted"):
        flash.program(board, initial, {"apple": record("apple", 2)}, True)
    assert not board.writes


def test_esptool_selected_address(monkeypatch):
    import sys
    from unittest.mock import Mock

    tool = Mock()
    monkeypatch.setitem(sys.modules, "esptool", tool)
    target = flash.Board("mock")
    target.esp = object()
    payload = record("google", 3)
    target.write({"google": payload})
    tool.write_flash.assert_called_once_with(target.esp, [(0x221000, payload)])


def test_same_slot_skips_writing():
    board = Board()
    board.data["google"] = record("google", 2)
    flash.program(board, flash.inspect(board), {"google": board.data["google"]}, True)
    assert not board.writes
    assert board.started
