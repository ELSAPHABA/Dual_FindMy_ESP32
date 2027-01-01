"""Compatibility entry point for the legacy generator arguments."""
if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent / "tools" / "src"))
    from dual_findmy.cli import main

    raise SystemExit(main(["generate", *sys.argv[1:]]))
