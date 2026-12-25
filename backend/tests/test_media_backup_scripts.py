import io
import subprocess
import sys
import tarfile
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
EXTRACTOR = REPOSITORY_ROOT / "scripts" / "safe_extract_media.py"


def test_nginx_image_uses_the_root_relative_static_site_build():
    dockerfile = (REPOSITORY_ROOT / "frontend" / "Dockerfile").read_text(encoding="utf-8")

    assert "COPY scripts/build-static-site.mjs ./scripts/build-static-site.mjs" in dockerfile
    assert "RUN node scripts/build-static-site.mjs" in dockerfile
    assert "COPY --from=admin-assets /app/frontend/dist/site/ /usr/share/nginx/html/" in dockerfile


def _write_archive(path: Path, entries: list[tuple[str, bytes, str]]) -> None:
    with tarfile.open(path, mode="w:gz") as archive:
        for name, contents, kind in entries:
            info = tarfile.TarInfo(name)
            if kind == "directory":
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
            elif kind == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = contents.decode()
                archive.addfile(info)
            else:
                info.size = len(contents)
                archive.addfile(info, io.BytesIO(contents))


def test_safe_media_archive_can_be_verified_and_extracted(tmp_path):
    archive_path = tmp_path / "media.tar.gz"
    target = tmp_path / "restored"
    _write_archive(
        archive_path,
        [(".", b"", "directory"), ("uploads/photo.jpg", b"image bytes", "file")],
    )

    result = subprocess.run(
        [sys.executable, str(EXTRACTOR), str(archive_path), "--extract-to", str(target)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert (target / "uploads" / "photo.jpg").read_bytes() == b"image bytes"


def test_media_restore_rejects_path_traversal(tmp_path):
    archive_path = tmp_path / "unsafe.tar.gz"
    target = tmp_path / "restored"
    _write_archive(archive_path, [("../outside.txt", b"not allowed", "file")])

    result = subprocess.run(
        [sys.executable, str(EXTRACTOR), str(archive_path), "--extract-to", str(target)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert not (tmp_path / "outside.txt").exists()
    assert not target.exists()


def test_media_restore_rejects_symlinks_and_nonempty_target(tmp_path):
    symlink_archive = tmp_path / "symlink.tar.gz"
    _write_archive(symlink_archive, [("outside", b"../outside", "symlink")])
    symlink_result = subprocess.run(
        [sys.executable, str(EXTRACTOR), str(symlink_archive)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert symlink_result.returncode != 0

    archive_path = tmp_path / "safe.tar.gz"
    target = tmp_path / "not-empty"
    target.mkdir()
    (target / "keep.txt").write_text("preserve", encoding="utf-8")
    _write_archive(archive_path, [("file.txt", b"new", "file")])
    result = subprocess.run(
        [sys.executable, str(EXTRACTOR), str(archive_path), "--extract-to", str(target)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert (target / "keep.txt").read_text(encoding="utf-8") == "preserve"
    assert not (target / "file.txt").exists()