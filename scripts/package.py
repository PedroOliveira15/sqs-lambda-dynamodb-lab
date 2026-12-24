"""Build an ordered, timestamp-stable Python 3.12 Lambda archive in Docker."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path("/asset")
with ZipFile("ingest.zip", "w") as archive:
    for source in sorted(root.rglob("*")):
        if not source.is_file():
            continue
        path = source.relative_to(root)
        if path.parts[0] == "bin" or source.suffix == ".pyc":
            continue
        if source.is_symlink() or source.suffix in {".so", ".pyd", ".dll"}:
            raise ValueError("This lab only supports pure Python dependencies")
        entry = ZipInfo(path.as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
        entry.external_attr = 0o100644 << 16
        archive.writestr(entry, source.read_bytes(), compress_type=ZIP_DEFLATED)
