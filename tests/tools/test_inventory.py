from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

import flash_keys as flash
import issue_keys
import manage_devices as manage
from tools import inventory as inv
from tools.src.dual_findmy.formats import convert


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def slots(a=1, g=2):
    def sector(kind, byte):
        if byte is None:
            return flash.EMPTY
        data = bytes([byte]) * inv.SIZES[kind]
        return convert(kind + "-raw", data, None).ljust(4096, b"\xff")

    return {"apple": sector("apple", a), "google": sector("google", g)}


def adopt(db, data, chip="chip", name="device"):
    inv.finish(db, inv.begin(db, chip, name, data, "ADOPT"))


def test_scan_filters_and_matches_across_ports(monkeypatch, capsys):
    ports = [
        SimpleNamespace(device="COM1", vid=None, pid=None),
        SimpleNamespace(device="COM7", vid=0x1A86, pid=0x7523),
    ]

    def probe(board):
        assert board.port != "COM1"
        board.identity = "chip"
        return None, slots()

    monkeypatch.setattr(flash, "probe", probe)
    assert len(flash.scan(ports)) == 1
    assert "UNREGISTERED" in capsys.readouterr().out
    with inv.inventory() as db:
        adopt(db, slots())
    ports[1].device = "COM99"
    flash.scan(ports)
    assert "device REGISTERED" in capsys.readouterr().out


def test_states_and_per_slot_conflicts():
    with inv.inventory() as db:
        assert inv.classify(db, "other", slots(None, None)) == "UNCONFIGURED"
        assert inv.classify(db, "other", slots() | {"apple": b"bad"}) == "CORRUPTED"
        adopt(db, slots())
        for pair in (slots(1, 3), slots(4, 2)):
            assert inv.classify(db, "other", pair) == "DUPLICATE"
            with pytest.raises(inv.Conflict):
                adopt(db, pair, "other", "second")
        assert inv.classify(db, "chip", slots(1, 3)) == "MISMATCH"
        inv.observe(db, "chip", "MISMATCH")
        assert inv.classify(db, "chip", slots()) == "RECHECK"
        adopt(db, slots(4, 5))
        adopt(db, slots(), "other", "second")


def test_pending_operation_survives_restart():
    with inv.inventory() as db:
        inv.begin(db, "chip", "device", slots(), "FLASH_both")
    with inv.inventory() as db:
        with pytest.raises(inv.Conflict):
            adopt(db, slots(), "different", "different")
        adopt(db, slots(None, None))
        adopt(db, slots(), "different", "different")
        assert (
            db.execute("SELECT result FROM history WHERE id=1").fetchone()[0]
            == "INTERRUPTED"
        )


def test_legacy_import_and_privacy(capsys):
    folder = Path("legacy")
    (folder / "device").mkdir(parents=True)
    (folder / "COMPLETE").touch()
    (folder / "device/legacy_keyfile").write_bytes(b"\x01" + bytes([1]) * 28)
    key = Path("google.txt")
    key.write_text("| " + "02" * 20 + " |\n")
    identifier = str(uuid4())
    manage.legacy("demo", folder, key, identifier)
    data = flash.load(Path("output/demo"), "both")
    assert data == slots()
    with inv.inventory() as db:
        inv.index_bundle(db, Path("output/demo"))
        adopt(db, data)
        assert inv.payload(db, inv.get_board(db, "chip"))["google_id"] == identifier
        manage.show(db, "keys")
        with pytest.raises(inv.Conflict):
            inv.remember(db, "google", data["google"], "demo", lookup=str(uuid4()))
    assert identifier not in capsys.readouterr().out
    raw = Path("output/.inventory/devices.sqlite3").read_bytes()
    assert bytes([1]) * 28 not in raw and bytes([2]) * 20 not in raw
    key.write_text("01" * 20 + "\n" + "02" * 20)
    with pytest.raises(inv.Conflict):
        manage.legacy("bad", None, key, identifier)


def test_issued_bundle_is_indexed_and_used_only_after_validation(monkeypatch):
    issue_keys.issue("bundle", "apple", True)
    folder = Path("output/bundle")
    data = flash.load(folder, "apple")
    board = SimpleNamespace(identity="chip")
    args = SimpleNamespace(
        bundle=folder, restore=None, name=None, mode="apple", resume=False
    )
    with inv.inventory() as db:
        assert db.execute("SELECT count(*) FROM keys").fetchone()[0] == 1
        assert not inv.get_board(db, "chip")
    mock = Mock(side_effect=flash.BoardError("readback"))
    monkeypatch.setattr(flash, "program", mock)
    with pytest.raises(flash.BoardError):
        flash.tracked(board, slots(None, None), data, args)
    with inv.inventory() as db:
        assert db.execute("SELECT result FROM history").fetchone()[0] == "FAILED"
        assert inv.get_board(db, "chip")["state"] == "RECHECK"
        assert inv.reserved(db, "different", inv.fingerprints(slots(None, None) | data))
        adopt(db, slots(None, None), name="bundle")
    monkeypatch.setattr(flash, "program", lambda *a: a[-1](Path("backup-test")))
    flash.tracked(board, slots(None, None), data, args)
    with inv.inventory() as db:
        assert inv.classify(db, "chip", slots(None, None) | data) == "REGISTERED"
        assert (
            db.execute("SELECT backup FROM history ORDER BY id DESC").fetchone()[0]
            == "backup-test"
        )


def test_sync_is_idempotent_and_rejects_remote_edits():
    endpoint = Mock(url="https://example.test")
    with inv.inventory() as db:
        adopt(db, slots(1, None))
        initial = inv.payload(db, inv.get_board(db, "chip"))
    row = dict(initial, id=str(uuid4()))
    endpoint.request.side_effect = [[], row, row, row | {"name": "edited"}]
    for _ in range(2):
        with inv.inventory() as db:
            manage.sync(db, endpoint, "operator", "device")
    with inv.inventory() as db, pytest.raises(inv.Conflict):
        manage.sync(db, endpoint, "operator", "device")
    assert [c.args[0] for c in endpoint.request.call_args_list] == [
        "GET",
        "POST",
        "GET",
        "GET",
    ]
    assert set(initial) == {"name", "apple_id", "google_id"}
    with pytest.raises(inv.Conflict):
        manage.Endpoint("http://example.test", None)


def test_auto_choice_refuses_ambiguous_ports(monkeypatch):
    import sys
    from types import ModuleType

    ports = ModuleType("serial.tools.list_ports")
    ports.comports = lambda: []
    monkeypatch.setitem(sys.modules, "serial.tools.list_ports", ports)
    monkeypatch.setattr(sys, "argv", ["flash_keys.py", "--inspect"])
    monkeypatch.setattr(flash, "scan", lambda *_: [object(), object()])
    with pytest.raises(SystemExit) as exc:
        flash.main()
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "model,capacity,header,status",
    [
        ("ESP32", "4MB", flash.EMPTY, "NEW"),
        ("ESP32", "4MB", bytes(4096), "UNKNOWN_FIRMWARE"),
        ("ESP32", "2MB", flash.EMPTY, "UNSUPPORTED"),
        ("ESP8266", "4MB", flash.EMPTY, "UNSUPPORTED"),
    ],
)
def test_probe_types(monkeypatch, model, capacity, header, status):
    import sys
    from contextlib import nullcontext

    rom = SimpleNamespace(
        CHIP_NAME=model, BOOTLOADER_FLASH_OFFSET=0x1000, read_mac=lambda: bytes(6)
    )
    tool = Mock()
    tool.detect_chip.return_value = nullcontext(rom)
    tool.run_stub.return_value = rom
    tool.detect_flash_size.return_value = capacity
    tool.read_flash.side_effect = lambda obj, addr, length, **kw: header[:length]
    monkeypatch.setitem(sys.modules, "esptool", tool)
    assert flash.probe(flash.Board("mock")) == (status, None)
    tool.write_flash.assert_not_called()


def test_local_change_updates_linked_row_only():
    endpoint = Mock(url="https://example.test")
    with inv.inventory() as db:
        adopt(db, slots(1, None))
        original = dict(inv.payload(db, inv.get_board(db, "chip")), id=str(uuid4()))
    endpoint.request.return_value = [original]
    with inv.inventory() as db:
        manage.sync(db, endpoint, "operator", "device")
    with inv.inventory() as db:
        adopt(db, slots(2, None))
        updated = inv.payload(db, inv.get_board(db, "chip"))
    endpoint.request.side_effect = [original, updated | {"id": original["id"]}]
    with inv.inventory() as db:
        manage.sync(db, endpoint, "operator", "device")
    endpoint.request.assert_called_with("PATCH", "devices/" + original["id"], updated)
