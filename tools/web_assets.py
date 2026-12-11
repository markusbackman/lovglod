# PlatformIO-skript (extra_scripts = pre:tools/web_assets.py).
#
# Packar portalens filer i web/ med gzip och skriver dem som byte-arrayer
# till <byggkatalog>/gen/web_assets.h, som portal.cpp inkluderar. Webbläsaren
# packar upp dem själv (Content-Encoding: gzip), så firmwaren bär bara den
# packade formen: ~12 KB blir ~4 KB.
#
# mtime=0 gör gzip-strömmen likadan vid varje bygge, och headern skrivs bara
# om när innehållet ändrats, så portal.cpp byggs inte om i onödan.

import gzip
import os

Import("env")  # noqa: F821 — tillhandahålls av PlatformIO

ASSETS = [
    # (fil i web/, namn i C)
    ("style.css", "STYLE_CSS"),
    ("logo.svg", "LOGO_SVG"),
    ("icon.svg", "ICON_SVG"),
]

project = env.subst("$PROJECT_DIR")  # noqa: F821
gen_dir = os.path.join(env.subst("$BUILD_DIR"), "gen")  # noqa: F821
out = os.path.join(gen_dir, "web_assets.h")

lines = [
    "// Genererad av tools/web_assets.py ur web/ — ändra inte här.",
    "#pragma once",
    "#include <Arduino.h>",
    "",
]
for name, sym in ASSETS:
    with open(os.path.join(project, "web", name), "rb") as f:
        raw = f.read()
    gz = gzip.compress(raw, compresslevel=9, mtime=0)
    lines.append(f"// web/{name}: {len(raw)} byte, {len(gz)} packat")
    lines.append(f"const uint8_t {sym}_GZ[] PROGMEM = {{")
    for i in range(0, len(gz), 20):
        lines.append("    " + ",".join(f"0x{b:02x}" for b in gz[i : i + 20]) + ",")
    lines.append("};")
    lines.append(f"const size_t {sym}_GZ_LEN = sizeof({sym}_GZ);")
    lines.append("")
text = "\n".join(lines)

os.makedirs(gen_dir, exist_ok=True)
old = open(out).read() if os.path.exists(out) else None
if old != text:
    with open(out, "w") as f:
        f.write(text)

env.Append(CPPPATH=[gen_dir])  # noqa: F821
