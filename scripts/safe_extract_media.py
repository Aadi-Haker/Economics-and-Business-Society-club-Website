#!/usr/bin/env python3
import argparse
import tarfile
from pathlib import Path, PurePosixPath


def read_safe_members(archive_path: Path) -> list[tarfile.TarInfo]:
    with tarfile.open(archive_path, mode="r:gz") as archive:
        members = archive.getmembers()
    seen_paths: set[str] = set()
    for member in members:
        name = member.name
        path = PurePosixPath(name)
        if "\x00" in name or "\\" in name or path.is_absolute() or ".." in path.parts:
            raise ValueError("Media archive contains an unsafe path")
        normalized_path = path.as_posix().rstrip("/")
        if normalized_path in seen_paths:
            raise ValueError("Media archive contains a duplicate path")
        seen_paths.add(normalized_path)
        if not (member.isfile() or member.isdir()):
            raise ValueError("Media archive may contain only regular files and directories")
    return members


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify or safely restore a media tar archive")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--extract-to", type=Path)
    args = parser.parse_args()
    members = read_safe_members(args.archive)
    if args.extract_to is None:
        print(f"Verified media archive entries: {len(members)}")
        return

    target = args.extract_to
    target.mkdir(parents=True, exist_ok=True)
    if any(target.iterdir()):
        raise ValueError("Media restore target must be empty")
    with tarfile.open(args.archive, mode="r:gz") as archive:
        archive.extractall(path=target, members=members, filter="data")
    print(f"Safely restored media entries: {len(members)}")


if __name__ == "__main__":
    main()