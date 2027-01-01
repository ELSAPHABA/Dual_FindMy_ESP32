import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from dual_findmy import export
from dual_findmy.cli import main


@pytest.fixture(autouse=True)
def synthetic(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        ec, "generate_private_key", lambda curve: ec.derive_private_key(1, curve)
    )


def test_T01_T02_preserve_and_redact(capsys):
    args = ["generate", "-v", "-p", "demo", "--export-private", "-y", "list"]
    assert main(args) == 0
    folder = Path("output/demo")
    key = folder / "device/demo_keyfile"
    assert (folder / "COMPLETE").exists()
    expected = ec.derive_private_key(1, ec.SECP224R1()).public_key().public_numbers()
    assert key.read_bytes() == b"\x01" + expected.x.to_bytes(28, "big")
    secret = json.loads((folder / "private/demo_devices.json").read_text())[0][
        "privateKey"
    ]
    before = [
        (p, p.read_bytes(), p.stat().st_mtime_ns)
        for p in folder.rglob("*")
        if p.is_file()
    ]
    assert main(args) == 4
    for p, data, modified in before:
        assert p.read_bytes() == data and p.stat().st_mtime_ns == modified
        if os.name == "nt":
            import win32security as sec

            sd = sec.GetNamedSecurityInfo(
                str(p),
                sec.SE_FILE_OBJECT,
                sec.OWNER_SECURITY_INFORMATION | sec.DACL_SECURITY_INFORMATION,
            )
            acl = sd.GetSecurityDescriptorDacl()
            assert acl.GetAceCount() == 1
            assert acl.GetAce(0)[2] == sd.GetSecurityDescriptorOwner()
        else:
            assert p.stat().st_mode & 0o777 == 0o600
    captured = capsys.readouterr()
    for value in [secret, export.b64(key.read_bytes()[1:]), "demo"]:
        assert value not in captured.out + captured.err


def test_T01_collision_and_interruption(monkeypatch):
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(main, [["generate", "-p", "same"]] * 2)) == [0, 4]
    assert not Path("output/same/private").exists()

    def fail(*args):
        raise OSError("secret")

    monkeypatch.setattr(export, "exclusive", fail)
    assert main(["generate", "-p", "another"]) == 4
    assert not Path("output/another/COMPLETE").exists()


def test_T01_escape():
    for arg in ["-p", "-y"]:
        for name in ["../escape", "/tmp/path", r"..\path", "NUL", "."]:
            assert main(["generate", arg, name]) == 3
    export.private_directory(Path("elsewhere"))
    try:
        Path("output").symlink_to("elsewhere", target_is_directory=True)
    except OSError as exc:
        if os.name != "nt" or exc.winerror != 1314:
            raise
        # A directory junction exercises the reparse-point guard without symlink privileges.
        subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", "output", "elsewhere"], check=True
        )
    assert main(["generate"]) == 4
    assert not list(Path("elsewhere").iterdir())


def test_T02_backend_error(monkeypatch, capsys):
    def fail(curve):
        raise RuntimeError("secret")

    monkeypatch.setattr(ec, "generate_private_key", fail)
    assert main(["generate", "-v"]) == 5
    assert "secret" not in str(capsys.readouterr())


def test_T01_legacy_wrapper_import_and_options(tmp_path, monkeypatch):
    import runpy
    import sys

    script = Path(__file__).parents[2] / "generate_keys.py"
    runpy.run_path(str(script))
    assert not list(tmp_path.iterdir())
    monkeypatch.setattr(
        sys, "argv", [str(script), "-p", "fixture", "-n", "2", "-tinfs", "i_agree"]
    )
    with pytest.raises(SystemExit) as exit_code:
        runpy.run_path(str(script), run_name="__main__")
    assert exit_code.value.code == 0
    assert Path("output/fixture/device/fixture_keyfile").stat().st_size == 57
