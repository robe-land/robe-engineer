from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}


def scoped_python_files(paths: list[str]) -> list[Path]:
    root = ROOT.resolve()
    files: set[Path] = set()
    for raw_path in paths:
        relative = Path(raw_path)
        if (
            not raw_path
            or "\\" in raw_path
            or relative.is_absolute()
            or str(relative) != raw_path
            or any(part in ("", ".", "..") for part in relative.parts)
        ):
            raise ValueError(f"Invalid repository-relative path: {raw_path}")

        selected = ROOT
        for part in relative.parts:
            selected /= part
            if selected.is_symlink():
                raise ValueError(
                    f"Cannot format a path through a symbolic link: {raw_path}"
                )
        selected = selected.resolve(strict=True)
        try:
            selected.relative_to(root)
        except ValueError as error:
            raise ValueError(f"Path is outside the repository: {raw_path}") from error

        if selected.is_file():
            if selected.suffix == ".py":
                files.add(selected)
            continue
        if not selected.is_dir():
            raise ValueError(f"Not a file or directory: {raw_path}")

        def raise_walk_error(error: OSError) -> None:
            raise error

        for current, directories, names in os.walk(
            selected, followlinks=False, onerror=raise_walk_error
        ):
            current_path = Path(current)
            directories[:] = sorted(
                name
                for name in directories
                if name not in EXCLUDED_DIRECTORIES
                and not (current_path / name).is_symlink()
            )
            for name in sorted(names):
                candidate = current_path / name
                if candidate.suffix == ".py":
                    if candidate.is_symlink():
                        raise ValueError(
                            f"Cannot format a symbolic link: {candidate.relative_to(root)}"
                        )
                    files.add(candidate)
    return sorted(files)


def main() -> int:
    try:
        files = scoped_python_files(sys.argv[1:])
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    if not files:
        print("No Python files in the selected paths.")
        return 0

    relative_files = [str(path.relative_to(ROOT)) for path in files]
    result = subprocess.run(
        [sys.executable, "-m", "ruff", "format", "--", *relative_files],
        cwd=ROOT,
        check=False,
        text=True,
    )
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
