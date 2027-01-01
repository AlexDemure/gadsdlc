"""Find an exact history prefix in trusted project checkouts."""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path


def checkouts(path):
    if not path.is_dir():
        raise ValueError(f"Нет каталога {path}")
    for base, directories, files in os.walk(path, onerror=raise_error):
        if ".git" in directories or ".git" in files:
            directories.clear()
            yield Path(base)
        else:
            directories[:] = sorted(
                d for d in directories if d not in {"node_modules", ".venv"}
            )


def raise_error(error):
    raise error


def branches(repo, history, remote):
    prefix = history + "-"
    if remote:
        command = ["ls-remote", "--heads", "origin", "refs/heads/" + prefix + "*"]
    else:
        command = [
            "for-each-ref",
            "--format=%(objectname) %(refname)",
            "refs/heads/" + prefix + "*",
            "refs/remotes/origin/" + prefix + "*",
        ]
    output = subprocess.run(
        ["git", *command],
        cwd=repo,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        text=True,
        capture_output=True,
        check=True,
        timeout=40,
    ).stdout
    for line in output.splitlines():
        sha, ref = line.split()
        name = ref.removeprefix("refs/heads/").removeprefix("refs/remotes/origin/")
        if re.fullmatch(re.escape(prefix) + r"[1-9][0-9]*", name):
            source = (
                "origin"
                if remote
                else ("кеш origin" if ref.startswith("refs/remotes/") else "локально")
            )
            yield name, sha, source


def main():
    cli = argparse.ArgumentParser(description="Список веток задач по ключу истории")
    cli.add_argument("history", help="Ключ истории, например ABC-80")
    cli.add_argument(
        "roots",
        nargs="*",
        type=Path,
        help="Доверенные рабочие копии или их общий каталог",
    )
    cli.add_argument(
        "--remote", action="store_true", help="Запросить текущие ветки origin без fetch"
    )
    args = cli.parse_args()
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*-[1-9][0-9]*", args.history):
        cli.error("Нужен ключ истории, например ABC-80")
    paths = args.roots or [Path("/workspace/worktrees/repos")]
    try:
        repos = sorted({repo.resolve() for path in paths for repo in checkouts(path)})
    except (OSError, ValueError) as error:
        cli.error(str(error))
    if not repos:
        cli.error("Не найдены рабочие копии Git")
    result = []
    errors = 0
    for repo in repos:
        try:
            for name, sha, source in branches(repo, args.history, args.remote):
                result.append((name, repo, sha, source))
        except (OSError, subprocess.SubprocessError):
            print(f"Не удалось прочитать ветки в {repo}", file=sys.stderr)
            errors += 1
    for name, repo, sha, source in sorted(
        result, key=lambda x: int(x[0].split("-")[-1])
    ):
        print(f"{name}\t{sha}\t{repo}\t{source}")
    print(
        f"Проверено репозиториев {len(repos) - errors} из {len(repos)}. Совпадений {len(result)}.",
        file=sys.stderr,
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
