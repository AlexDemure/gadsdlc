"""Install an operator-reviewed, immutable package outside the Kestra inbox."""

import json
import os
import sys
import tempfile
from pathlib import Path

import observe as obs
import verification


def install(root, source, expected):
    config = json.loads((root / "grant.json").read_bytes())
    raw = (source / "permit.json").read_bytes()
    obs.require(obs.sha(raw) == expected)
    grant = json.loads(raw)
    files = verification.package(source, grant)
    verification.validate(config, grant)
    parent = root / "assignments"
    parent.mkdir(exist_ok=True, mode=0o700)
    dest = parent / expected
    obs.require(not dest.exists())
    with tempfile.TemporaryDirectory(dir=parent) as work:
        staged = Path(work) / "check"
        (staged / "bundle").mkdir(parents=True)
        for name, text in files.items():
            (staged / "bundle" / name).write_bytes(text.encode())
        (staged / "permit.json").write_bytes(raw)
        staged.rename(dest)
    return dest.name


if __name__ == "__main__":
    os.umask(0o077)
    print(install(Path.cwd(), Path(sys.argv[1]), sys.argv[2]))
