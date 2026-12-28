#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""Build the e-ink badge EPUB (552x768, 1-bit). Needs qrencode and the Noto fonts."""

import argparse
import io
import re
import subprocess
import zipfile
from html import escape
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
W, H = 552, 768
SANS = "/usr/share/fonts/noto/NotoSans-Bold.ttf"
MONO = "/usr/share/fonts/noto/NotoSansMono-Bold.ttf"
UID = "urn:uuid:5f0c4b52-6b0e-4c55-9d3e-7c1f63690468"
SIGNAL = "https://signal.me/#eu/WqCPePbGG+Ye0ryfNO7MZGA/Mux0ntH7iYvPSploqttdwxMCQp9IeoQwFXIk2FQa"
REDACTED = "[[REDACTED]]"
FINGERPRINT = ["468F 9102 AB8B F8C9 59C2", "F9A4 F94E A74A 4EA9 EB52"]

XHTML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en" lang="en">
<head><title>{title}</title>{head}</head>
<body>{body}</body></html>"""
HEAD = (
    f'<meta name="viewport" content="width={W}, height={H}"/>'
    '<link rel="stylesheet" type="text/css" href="style.css"/>'
)
CSS = (
    "@page{margin:0}html,body,div{margin:0;padding:0;text-align:center;background:#fff}"
    "img{display:block;margin:0 auto;max-width:100%;max-height:100%}"
)
CONTAINER = (
    '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
    '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
    "</rootfiles></container>"
)


def phone(prefix):
    def parse(value):
        if value == REDACTED:
            return value
        number = re.sub(r"[\s()-]", "", value)
        if not re.fullmatch(re.escape(prefix) + r"\d{6,12}", number):
            raise argparse.ArgumentTypeError(f"expected a number starting with {prefix}")
        return number

    return parse


def qr(data):
    cmd = ["qrencode", "-l", "M", "-m", "0", "-s", "1", "-o", "-", data]
    png = subprocess.run(cmd, capture_output=True, check=True).stdout
    im = Image.open(io.BytesIO(png)).convert("RGBA").convert("L")
    scale = 464 // im.width
    return im.resize((im.width * scale, im.height * scale), Image.NEAREST)


def page(icon_name, data, *lines, font=SANS, size=44):
    im = Image.new("L", (W, H), 255)
    code = qr(data)
    im.paste(code, ((W - code.width) // 2, 44 + (464 - code.height) // 2))
    draw = ImageDraw.Draw(im)
    draw.fontmode = "1"
    face = ImageFont.truetype(font, size)
    while max(draw.textlength(t, font=face) for t in lines) > W - 48:
        size -= 1
        face = ImageFont.truetype(font, size)
    icon = Image.open(HERE / "icons" / f"{icon_name}.png").convert("L")
    step = round(size * 1.3)
    y = 532 + (H - 24 - 532 - icon.height - 12 - step * len(lines)) // 2
    im.paste(icon, ((W - icon.width) // 2, y))
    y += icon.height + 12
    for text in lines:
        draw.text((W / 2, y + step / 2), text, font=face, fill=0, anchor="mm")
        y += step
    return im


def badge(scale=1):
    src = Image.open(HERE.parent / "badge.png").convert("RGBA")
    flat = Image.alpha_composite(Image.new("RGBA", src.size, "white"), src).convert("L")
    if scale != 1:
        small = flat.resize((round(W * scale), round(H * scale)), Image.LANCZOS)
        flat = Image.new("L", (W, H), 255)
        flat.paste(small, ((W - small.width) // 2, (H - small.height) // 2))
    px = flat.load()
    im = flat.point(lambda v: 255 if v > 165 else 0)
    out = im.load()
    # The translucent strip becomes a dot stipple so it survives in 1-bit.
    left, right = (round(W / 2 + (x - W / 2) * scale) for x in (48, 517))
    top, bottom = (round(H / 2 + (y - H / 2) * scale) for y in (420, 488))
    for y in range(top, bottom, 4):
        for x in range(left, right, 4):
            if 110 < px[x, y] < 165:
                for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
                    if px[x + dx, y + dy] < 165:
                        out[x + dx, y + dy] = 255
    return im


def png(im):
    buf = io.BytesIO()
    im.convert("1", dither=Image.NONE).save(buf, "PNG", dpi=(238, 238))
    return buf.getvalue()


def pages(de, india):
    site = "captnemo.in"
    return [
        ("badge", "Badge", badge()),
        ("signal", "Signal", page("signal", SIGNAL, "Signal")),
        ("mastodon", "Mastodon", page("mastodon", "https://recurse.social/@nemo", "@nemo@recurse.social")),
        ("pgp", "PGP key", page("pgp", f"https://{site}/key.pub", *FINGERPRINT, font=MONO, size=34)),
        ("dect", "DECT", page("dect", "tel:63690", "DECT: 63690")),
        ("phone-de", "Phone (DE)", page("phone-de", f"tel:{de}", f"DE: {de}")),
        ("phone-in", "Phone (IN)", page("phone-in", f"tel:{india}", f"IN: {india}")),
        ("upi", "UPI", page("upi", "upi://pay?pa=nemo@upi&pn=Nemo&cu=INR", "UPI: nemo@upi")),
        ("web", "Web", page("web", f"https://{site}", site)),
        ("email", "Email", page("email", f"mailto:me@{site}", f"me@{site}")),
        ("blog", "Blog", page("blog", f"https://{site}/archive.html", f"{site}/archive.html")),
        ("contact", "Contact", page("contact", f"https://{site}/contact/", f"{site}/contact/")),
        ("eol", "endoflife.date", page("eol", "https://endoflife.date", "endoflife.date")),
        ("playdate", "Kurbelfahrplan", page("playdate", f"https://{site}/kurbelfahrplan/", f"{site}/kurbelfahrplan/")),
    ]


def write_epub(path, book):
    files = {"META-INF/container.xml": CONTAINER, "OEBPS/style.css": CSS}
    files["OEBPS/cover.png"] = png(badge().rotate(180))
    manifest = [
        '<item id="cover-img" href="cover.png" media-type="image/png" properties="cover-image"/>',
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="css" href="style.css" media-type="text/css"/>',
    ]
    spine, nav, ncx = [], [], []
    for i, (pid, title, im) in enumerate(book, 1):
        title = escape(title)
        body = f'<div><img src="{pid}.png" alt="{title}" width="{W}" height="{H}"/></div>'
        files[f"OEBPS/{pid}.png"] = png(im)
        files[f"OEBPS/{pid}.xhtml"] = XHTML.format(title=title, head=HEAD, body=body)
        manifest.append(f'<item id="{pid}-img" href="{pid}.png" media-type="image/png"/>')
        manifest.append(f'<item id="{pid}" href="{pid}.xhtml" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="{pid}"/>')
        nav.append(f'<li><a href="{pid}.xhtml">{title}</a></li>')
        ncx.append(
            f'<navPoint id="n{i}" playOrder="{i}"><navLabel><text>{title}</text></navLabel>'
            f'<content src="{pid}.xhtml"/></navPoint>'
        )
    toc = f'<nav epub:type="toc"><ol>{"".join(nav)}</ol></nav>'
    files["OEBPS/nav.xhtml"] = XHTML.format(title="Contents", head="", body=toc)
    files["OEBPS/toc.ncx"] = f"""<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
<head><meta name="dtb:uid" content="{UID}"/></head><docTitle><text>Nemo</text></docTitle>
<navMap>{"".join(ncx)}</navMap></ncx>"""
    files["OEBPS/content.opf"] = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" prefix="rendition: http://www.idpf.org/vocab/rendition/#">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="uid">{UID}</dc:identifier><dc:title>Nemo</dc:title><dc:creator>Nemo</dc:creator><dc:language>en</dc:language>
<meta property="dcterms:modified">2026-12-27T00:00:00Z</meta>
<meta property="rendition:layout">pre-paginated</meta><meta property="rendition:spread">none</meta>
<meta name="cover" content="cover-img"/></metadata>
<manifest>{"".join(manifest)}</manifest><spine toc="ncx">{"".join(spine)}</spine></package>"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/epub+zip", zipfile.ZIP_STORED)
        for name, content in files.items():
            z.writestr(name, content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--de", required=True, type=phone("+49"), help="German number, +49...")
    parser.add_argument("--in", required=True, type=phone("+91"), dest="india", help="Indian number, +91...")
    parser.add_argument("-o", "--output", type=Path, default=HERE.parent / "badge.epub")
    args = parser.parse_args()
    write_epub(args.output, pages(args.de, args.india))
    print(args.output)


if __name__ == "__main__":
    main()
