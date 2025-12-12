from __future__ import annotations

import json
import os
import select
import sys
from pathlib import Path


def _read_params() -> dict:
    # Cavendish sends params as a single JSON line over stdin when parameters are provided.
    # If no params are provided, don't block waiting for stdin.
    r, _, _ = select.select([sys.stdin], [], [], 0.1)
    if not r:
        return {}
    line = sys.stdin.readline()
    if not line.strip():
        return {}
    return json.loads(line)


def main() -> None:
    params = _read_params()
    out_dir = Path(os.environ.get("CAV_OUT_DIR", "/output"))
    out_dir.mkdir(parents=True, exist_ok=True)

    message = params.get("message", "hello from cavendish")
    repeat = int(params.get("repeat", 1))

    artifact = {
        "message": message,
        "repeat": repeat,
        "lines": [message for _ in range(repeat)],
    }
    (out_dir / "result.json").write_text(json.dumps(artifact, indent=2) + "\n")


if __name__ == "__main__":
    main()


