#!/usr/bin/env python3
"""Entry point for the Astral Age Sprint make.fun entry.

Copies the bundled keyframes sheet to MAKEFUN_OUTPUT_DIR/entry.png
(default /output) and prints that path.
"""

import os
import shutil
from pathlib import Path


def main() -> None:
    source = Path(__file__).resolve().parent / "keyframes.jpg"
    if not source.is_file():
        raise SystemExit(f"missing bundled keyframes sheet: {source}")
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output")
    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / "entry.png"
    shutil.copyfile(source, destination)
    print(destination)


if __name__ == "__main__":
    main()
