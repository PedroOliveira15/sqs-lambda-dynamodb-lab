"""Execute tests against the unpacked Lambda artifact with no SDK on the host."""

import hashlib
import importlib.util
import sys
import unittest
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile

artifact = Path("/bundle/ingest.zip")
with TemporaryDirectory() as temporary:
    root = Path(temporary)
    with ZipFile(artifact) as archive:
        entries = archive.namelist()
        if not {"handler.py", "boto3/__init__.py", "botocore/__init__.py"} <= set(entries):
            raise ValueError("The Lambda handler or its SDK is missing")
        if len(entries) != len(set(entries)):
            raise ValueError("Duplicate archive entry")
        for name in entries:
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or name in {"test_handler.py", ".env"}:
                raise ValueError("Unexpected archive path")
        if archive.read("handler.py") != Path("/check/handler.py").read_bytes():
            raise ValueError("The packaged handler differs from its source")
        archive.extractall(root)

    sys.path.insert(0, str(root))
    # Load the test module separately. Only the unpacked archive supplies application code.
    spec = importlib.util.spec_from_file_location("test_handler", "/check/test_handler.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("handler", "boto3", "botocore"):
        if not Path(sys.modules[name].__file__).resolve().is_relative_to(root):
            raise RuntimeError("Unexpected dependency source")
    tests = unittest.defaultTestLoader.loadTestsFromModule(module)
    if tests.countTestCases() == 0:
        raise RuntimeError("No ingestion tests discovered")
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    if not result.wasSuccessful() or result.skipped:
        raise SystemExit(1)
    with artifact.open("rb") as handle:
        print("PASS | packaged handler and SDK | SHA-256", hashlib.file_digest(handle, "sha256").hexdigest())
