import json
from pathlib import Path

import pytest
from dual_findmy.cli import main
from dual_findmy.formats import convert
from dual_findmy.validation import validate

APPLE, GOOGLE = map(
    bytes.fromhex,
    (Path(__file__).parents[1] / "fixtures/vectors.hex").read_text().split(),
)


def test_T03_explicit():
    single = APPLE[:28]
    multi = b"\x02" + single + single[::-1]
    assert convert("apple-counted", b"\x01" + single, None) == APPLE
    assert convert("apple-counted", multi, 1)[:28] == single[::-1]
    assert convert("apple-raw", b"\x01" + single[1:], None)[0] == 1
    for data, i in [
        (multi, None),
        (multi, 2),
        (multi, -1),
        (multi[:-1], 1),
        (b"\x00", 0),
        (bytes([51]) + single * 51, 0),
    ]:
        with pytest.raises(ValueError):
            convert("apple-counted", data, i)


@pytest.mark.parametrize(("kind", "record"), [("apple", APPLE), ("google", GOOGLE)])
def test_T04_vectors(kind, record):
    assert convert(kind + "-raw", record[:-12], None) == record
    assert validate(kind, record) == ("VALID", 1)
    for data in [record[:-1], record + b"x", bytes(len(record))]:
        assert validate(kind, data)[0] == "INVALID"
    for pos, expected in [
        (-7, "INVALID"),
        (-1, "CORRUPTED"),
        (-8, "UNSUPPORTED_VERSION"),
    ]:
        data = bytearray(record)
        data[pos] ^= 1
        assert validate(kind, bytes(data))[0] == expected


def test_T02_T03_cli(tmp_path, capsys):
    src = tmp_path / "secret"
    out = tmp_path / "example.dfmk"
    src.write_bytes(b"\x02" + APPLE[:28] * 2)
    args = ["--format", "apple-counted", "--input", str(src)]
    assert main(["inspect", *args]) == 0
    conv = ["convert", *args, "--output", str(out)]
    assert main(conv) == 3
    assert main(conv + ["--index", "0"]) == 0
    assert main(conv + ["--index", "1"]) == 4
    assert out.read_bytes() == APPLE
    assert "secret" not in str(capsys.readouterr())
    for kind, code in [("google", 3), ("apple", 0)]:
        assert main(["validate", "--input", str(out), "--kind", kind, "--json"]) == code
        result = json.loads(capsys.readouterr().out)
        assert (
            set(result) == {"kind", "status", "version", "error"}
            and result["error"] == code
        )


def test_T03_installed_cli(tmp_path):
    import subprocess

    example = Path(__file__).parents[1] / "fixtures/two.counted"
    out = tmp_path / "example.dfmk"
    args = ["--format", "apple-counted", "--input", str(example)]
    for command in [
        ["inspect", *args],
        ["convert", *args, "--index", "0", "--output", str(out)],
        ["validate", "--kind", "apple", "--input", str(out), "--json"],
    ]:
        proc = subprocess.run(
            ["dual-findmy", *command], check=True, capture_output=True
        )
        assert not proc.stderr
    assert json.loads(proc.stdout)["status"] == "VALID"
    assert out.read_bytes()[:28] == example.read_bytes()[1:29]
