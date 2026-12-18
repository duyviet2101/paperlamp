"""Download the Tectonic LaTeX engine that ships inside the packaged app (PDF export, see easyread/latex_export.py).

Usage: python scripts/fetch_tectonic.py <output dir>
Puts tectonic (tectonic.exe on Windows) into <output dir>. Downloads are pinned by SHA-256 and cached in build/cache.
"""
from __future__ import annotations

import hashlib
import io
import os
import platform
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

VERSION = "0.17.0"
BASE = f"https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40{VERSION}/"
ASSETS = {  # (platform, machine) -> (file name, sha256)
    ("darwin", "arm64"): (f"tectonic-{VERSION}-aarch64-apple-darwin.tar.gz",
                          "a3f1cac7c5678f01661a92212f58480ae3b0634115d880dbc59e2953ded45667"),
    ("darwin", "x86_64"): (f"tectonic-{VERSION}-x86_64-apple-darwin.tar.gz",
                           "7c90ef5b6ddb1eb1937e4337add5237b79338e4b9676459fa91187d24d6cdf80"),
    ("win32", "amd64"): (f"tectonic-{VERSION}-x86_64-pc-windows-msvc.zip",
                         "f61ce51f0b0ade1015b7de7ef368541c5424e9756ecbd0d7af97d6d48030845f"),
    ("linux", "x86_64"): (f"tectonic-{VERSION}-x86_64-unknown-linux-musl.tar.gz",
                          "8533d07f9ccbd7a65824b9e0459041bca34af1eb33daba48f59215593753a3b7"),
}
CACHE = Path(__file__).resolve().parents[1] / "build" / "cache"


def asset() -> tuple[str, str] | None:
    plat = "linux" if sys.platform.startswith("linux") else sys.platform
    return ASSETS.get((plat, platform.machine().lower()))


def fetch(out: Path) -> Path | None:
    found = asset()
    if not found:
        print(f"No Tectonic build for {sys.platform}/{platform.machine()}; PDF export will look for tectonic on PATH.")
        return None
    name, digest = found
    cached = CACHE / name
    data = cached.read_bytes() if cached.exists() else b""
    if hashlib.sha256(data).hexdigest() != digest:
        print(f"Downloading {name}")
        with urllib.request.urlopen(BASE + name, timeout=300) as r:  # noqa: S310 - fixed https URL
            data = r.read()
        got = hashlib.sha256(data).hexdigest()
        if got != digest:
            raise SystemExit(f"{name}: SHA-256 {got} does not match the pinned {digest}")
        CACHE.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(data)
    exe = "tectonic.exe" if name.endswith(".zip") else "tectonic"
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            payload = z.read(next(m for m in z.namelist() if m.rsplit("/", 1)[-1] == exe))
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
            member = next(m for m in t.getmembers() if m.isfile() and m.name.rsplit("/", 1)[-1] == exe)
            payload = t.extractfile(member).read()
    out.mkdir(parents=True, exist_ok=True)
    target = out / exe
    target.write_bytes(payload)
    if os.name != "nt":
        target.chmod(0o755)
    shutil.copyfile(Path(__file__).with_name("tectonic-LICENSE.txt"), out / "tectonic-LICENSE.txt")  # MIT: ship the notice
    print(f"Tectonic {VERSION}: {target}")
    return target


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    fetch(Path(sys.argv[1]))
