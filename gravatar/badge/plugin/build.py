#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""Build the CrossPoint badge plugin from badge.epub, and optionally install it on a mounted SD card."""

import argparse
import importlib.util
import io
import json
import posixpath
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
DIST = HERE / "dist"
SDK = HERE / ".dessen"
SDK_URL = "https://github.com/Free-Ink/dessen.git"
SDK_COMMIT = "ab09b60"
W, H = 552, 768
SCALE = 0.93
OPF = "{http://www.idpf.org/2007/opf}"
XHTML = "{http://www.w3.org/1999/xhtml}"


def run(*cmd):
    subprocess.run([str(c) for c in cmd], check=True)


def epub_pages(path):
    with zipfile.ZipFile(path) as z:
        container = ET.fromstring(z.read("META-INF/container.xml"))
        opf_path = next(e.get("full-path") for e in container.iter() if e.tag.endswith("rootfile"))
        opf = ET.fromstring(z.read(opf_path))
        items = {i.get("id"): i.get("href") for i in opf.iter(f"{OPF}item")}
        for ref in opf.iter(f"{OPF}itemref"):
            doc = posixpath.join(posixpath.dirname(opf_path), items[ref.get("idref")])
            src = next(ET.fromstring(z.read(doc)).iter(f"{XHTML}img")).get("src")
            image = Image.open(io.BytesIO(z.read(posixpath.join(posixpath.dirname(doc), src)))).convert("L")
            if image.size != (W, H):
                raise SystemExit(f"{src}: expected {W}x{H}, got {image.size}")
            yield image


def small_badge():
    spec = importlib.util.spec_from_file_location("badge_epub", HERE.parent / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.badge(SCALE)


def pack(epub):
    pages = list(epub_pages(epub))
    pages[0] = small_badge()
    return len(pages), b"".join(ImageChops.invert(p).convert("1", dither=Image.NONE).tobytes() for p in pages)


def compile_app(out):
    if not SDK.exists():
        run("git", "init", "-q", SDK)
        run("git", "-C", SDK, "remote", "add", "origin", SDK_URL)
        run("git", "-C", SDK, "fetch", "-q", "origin")
        run("git", "-C", SDK, "checkout", "-q", SDK_COMMIT)
    sdk, elf = SDK / "sdk", out / "app.elf"
    run("clang", "--target=riscv32-unknown-elf", "-march=rv32im", "-mabi=ilp32", "-Os", "-ffreestanding", "-nostdlib",
        "-fno-builtin", "-mno-relax", "-Wall", "-Wextra", "-Werror", "-fuse-ld=lld", "-I", sdk, "-T", sdk / "app.ld",
        "-Wl,--defsym=APP_MEM=0x20000", sdk / "crt0.S", sdk / "rt.c", HERE / "app.c",
        "-o", elf)
    run("llvm-objcopy", "-O", "binary", elf, out / "app.bin")
    elf.unlink()


def install(card):
    if not (card / ".crosspoint").is_dir():
        raise SystemExit(f"{card} is not a CrossPoint SD card")
    target = card / ".crosspoint/plugins/badge"
    shutil.copytree(DIST, target, dirs_exist_ok=True, copy_function=shutil.copyfile)
    books = [b for b in card.rglob("badge.epub") if not b.relative_to(card).parts[0].startswith(".")]
    for book in books:
        marker = book.with_name(book.name + ".meta.json")
        meta = json.loads(marker.read_text()) if marker.exists() else {}
        marker.write_text(json.dumps(meta | {"badge_mode": "on"}) + "\n")
        print(marker)
    if not books:
        print("No badge.epub on the card: copy it there and run this again.")
    print(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("epub", type=Path)
    parser.add_argument("-o", "--card", type=Path, help="mounted SD card to install to")
    args = parser.parse_args()
    DIST.mkdir(exist_ok=True)
    count, data = pack(args.epub)
    (DIST / "pages.bin").write_bytes(data)
    compile_app(DIST)
    for name in ("manifest.json", "device.json", "README.md"):
        shutil.copyfile(HERE / name, DIST / name)
    print(f"{count} pages, {(DIST / 'app.bin').stat().st_size} byte app")
    if args.card:
        install(args.card)


if __name__ == "__main__":
    main()
