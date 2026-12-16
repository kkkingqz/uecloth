#!/usr/bin/env python3
"""Move generated UE data next to the checkout and preview selective cleanup."""
import argparse
import os
from pathlib import Path
import shutil
import stat
import subprocess
import time

PROJECT = Path(__file__).resolve().parents[1]
LOCAL = PROJECT.with_name(PROJECT.name + "-Local")
CACHE = ("Binaries", "Intermediate", "DerivedDataCache", "Plugins/TRPDrop/Binaries",
         "Plugins/TRPDrop/Intermediate", "Build/Linux/FileOpenOrder")
LAYOUT = {name: LOCAL / "Cache" / name for name in CACHE}
# ELF $ORIGIN paths to the UE plugins require the original depth on disk.
for binaries in ("Binaries", "Plugins/TRPDrop/Binaries"):
    LAYOUT[binaries] = LOCAL / binaries
LAYOUT.update({"Artifacts": LOCAL / "Artifacts", "Saved": LOCAL / "State/Saved"})
for env in (".venv-anny", ".venv-newton"):
    LAYOUT[env] = LOCAL / "Environments" / env
RAW_SERIES = {"GarmentIntegration", "FittedShirt", "SkinVolume", "Elbow",
              "GarmentArchitecture", "SkinMotion"}


def check_path(path):
    if path.resolve() != path:
        raise SystemExit(f"Unexpected symlink in {path}")


def linked(source, target):
    check_path(source.parent)
    check_path(target)
    if source.is_symlink() and source.readlink() == target and target.is_dir():
        return True
    if source.is_symlink() or (source.exists() and not source.is_dir()):
        raise SystemExit(f"Unexpected path: {source}")
    return False


def init():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=PROJECT).split(b"\0")
    pending = []
    for name, target in LAYOUT.items():
        source = PROJECT / name
        if any(f == os.fsencode(name) or f.startswith(os.fsencode(name + "/")) for f in tracked):
            raise SystemExit(f"Tracked files in {name}")
        if linked(source, target):
            continue
        if name.startswith(".venv-") and not source.exists() and not target.exists():
            # python -m venv requires an ordinary directory on first creation.
            continue
        if target.exists() and (source.exists() or not target.is_dir()):
            raise SystemExit(f"Storage conflict: {target}")
        pending.append((source, target))

    for source, target in pending:
        source.parent.mkdir(parents=True, exist_ok=True)
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        moved = source.exists()
        if moved:
            source.rename(target)
        else:
            target.mkdir(exist_ok=True)
        try:
            source.symlink_to(target, target_is_directory=True)
        except OSError:
            if moved and not os.path.lexists(source):
                target.rename(source)
            raise
        print(f"{source.relative_to(PROJECT)} -> {target}")


def active(name):
    target = LAYOUT[name]
    if not linked(PROJECT / name, target):
        raise SystemExit(f"Run init first: {name}")
    return target


def recordings(days):
    root = active("Artifacts")
    cutoff = time.time() - days * 86400
    protected = set()
    candidates = []
    for base, dirs, files in os.walk(root, followlinks=False, onerror=fail):
        folder = Path(base)
        parts = folder.relative_to(root).parts
        for name in dirs + files:
            path = folder / name
            if path.is_symlink():
                protected.add(path.resolve())
            elif parts and parts[0] in RAW_SERIES and name.endswith(".raw"):
                s = path.stat()
                if stat.S_ISREG(s.st_mode) and s.st_mtime < cutoff and s.st_size > 10 * 2**20:
                    candidates.append(path)
    return [p for p in candidates if p not in protected and protected.isdisjoint(p.parents)]


def fail(error):
    raise error


def size(path):
    if path.is_symlink() or not path.is_dir():
        return path.lstat().st_size
    return sum((Path(base) / name).lstat().st_size
               for base, _, files in os.walk(path, onerror=fail) for name in files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Move local directories and link their old paths")
    for name in ("clean", "recordings"):
        cmd = commands.add_parser(name, help="Preview UE caches" if name == "clean" else "Preview old raw traces")
        cmd.add_argument("--apply", action="store_true", help="Delete listed data")
        if name == "recordings":
            cmd.add_argument("--days", type=int, default=30, help="Minimum age in days (default 30)")
    args = parser.parse_args()
    if args.command == "init":
        init()
        return
    if args.command == "recordings":
        if args.days < 0:
            parser.error("--days must be non-negative")
        paths = recordings(args.days)
    else:
        paths = [child for name in CACHE for child in active(name).iterdir()]
    total = 0
    for path in sorted(paths):
        amount = size(path)
        total += amount
        print(f"{amount / 2**20:9.1f} MiB  {path.relative_to(LOCAL)}")
        if args.apply:
            if path.is_symlink() or not path.is_dir():
                path.unlink()
            else:
                shutil.rmtree(path)
    print("Deleted" if args.apply else "Preview", len(paths), f"items, {total / 2**30:.2f} GiB")


if __name__ == "__main__":
    main()
