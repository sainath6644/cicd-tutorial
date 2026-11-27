#!/usr/bin/env python3
"""Find duplicate files in a folder and optionally delete them.

Files are compared by content (SHA-256), not by name. Files are first
grouped by size so only same-sized files are hashed.

By default the script runs in dry-run mode and only reports duplicates.
Pass --delete to actually remove them. In each group of identical files,
one file is kept (the oldest by modification time, then by path) and the
rest are deleted.

Usage:
    python find_duplicates.py /path/to/folder              # report only
    python find_duplicates.py /path/to/folder --delete     # delete duplicates
    python find_duplicates.py /path/to/folder -r --delete  # include subfolders
"""

import argparse
import hashlib
import os
import sys
from collections import defaultdict

CHUNK_SIZE = 1024 * 1024  # 1 MiB


def iter_files(folder, recursive):
    """Yield paths of regular files (symlinks skipped) in folder."""
    if recursive:
        for root, _dirs, names in os.walk(folder):
            for name in names:
                path = os.path.join(root, name)
                if os.path.isfile(path) and not os.path.islink(path):
                    yield path
    else:
        for entry in os.scandir(folder):
            if entry.is_file(follow_symlinks=False):
                yield entry.path


def file_hash(path):
    """Return the SHA-256 hex digest of a file's contents."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_duplicates(folder, recursive=False):
    """Return a list of groups; each group is a list of identical file paths."""
    by_size = defaultdict(list)
    for path in iter_files(folder, recursive):
        try:
            by_size[os.path.getsize(path)].append(path)
        except OSError as e:
            print(f"Skipping {path}: {e}", file=sys.stderr)

    by_hash = defaultdict(list)
    for paths in by_size.values():
        if len(paths) < 2:
            continue  # a unique size can't have a duplicate
        for path in paths:
            try:
                by_hash[file_hash(path)].append(path)
            except OSError as e:
                print(f"Skipping {path}: {e}", file=sys.stderr)

    groups = []
    for paths in by_hash.values():
        if len(paths) > 1:
            # Keep the oldest file first; tie-break on path for stable output.
            paths.sort(key=lambda p: (os.path.getmtime(p), p))
            groups.append(paths)
    return groups


def main():
    parser = argparse.ArgumentParser(
        description="Find duplicate files by content and optionally delete them."
    )
    parser.add_argument("folder", help="Folder to scan")
    parser.add_argument(
        "-r", "--recursive", action="store_true", help="Also scan subfolders"
    )
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Delete duplicates (default is a dry run that only reports them)",
    )
    parser.add_argument(
        "-y", "--yes", action="store_true", help="Don't ask for confirmation"
    )
    args = parser.parse_args()

    if not os.path.isdir(args.folder):
        parser.error(f"not a directory: {args.folder}")

    groups = find_duplicates(args.folder, args.recursive)
    if not groups:
        print("No duplicate files found.")
        return 0

    to_delete = []
    for paths in groups:
        keep, *dups = paths
        print(f"\nKeep:      {keep}")
        for dup in dups:
            print(f"Duplicate: {dup}")
        to_delete.extend(dups)

    freed = sum(os.path.getsize(p) for p in to_delete)
    print(
        f"\n{len(groups)} group(s), {len(to_delete)} duplicate file(s), "
        f"{freed:,} bytes reclaimable."
    )

    if not args.delete:
        print("Dry run: nothing deleted. Re-run with --delete to remove duplicates.")
        return 0

    if not args.yes:
        answer = input(f"Delete {len(to_delete)} file(s)? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("Aborted.")
            return 1

    deleted = 0
    for path in to_delete:
        try:
            os.remove(path)
            deleted += 1
            print(f"Deleted {path}")
        except OSError as e:
            print(f"Could not delete {path}: {e}", file=sys.stderr)

    print(f"Deleted {deleted} of {len(to_delete)} duplicate file(s).")
    return 0 if deleted == len(to_delete) else 1


if __name__ == "__main__":
    sys.exit(main())
