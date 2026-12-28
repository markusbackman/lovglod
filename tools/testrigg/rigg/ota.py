"""Egen uppdateringsserver för OTA-testerna.

Lampan kan peka sin uppdateringskälla mot en egen manifest-URL
("https://…/firmware.json", se Updater::resolveSourceUrl). Här serverar datorn
riktiga, CI-signerade releaser från GitHub — samma filer som flottan får — med
binärens adress omskriven till datorn. Signaturen gäller binären, inte
adressen, så lampan godtar dem. Lokala byggen går inte: de är inte signerade
med CI-nyckeln.

Servern talar HTTPS med ett självsignerat certifikat. Lampan öppnar alltid
uppdateringskällan med TLS, även när adressen börjar på http:// (WiFiClientSecure
i alla versioner från 1.8.0), och kontrollerar inte certifikatet — det är
signaturen på binären som skyddar. Med ren HTTP svarar lampan "HTTP -1".

Versionen går däremot inte att skriva om: manifest_sig täcker version, sha256
och storlek, och lampan installerar bara en nyare version än den kör. Ett
version-argument till serve() ger alltså ett förfalskat manifest, som lampan
ska vägra.

Trasiga varianter för negativa tester:
    bad_sha    fel sha256 i manifestet (bryter manifest_sig)
    bad_sig    en bit fel i binärens signatur
    bad_bin    en bit fel i binären, manifestet orört
    truncate   anslutningen stängs halvvägs genom binären
    slow       binären droppar in, så att strömmen hinner brytas mitt i
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import socket
import ssl
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .config import REPO, RIGG

CACHE = RIGG / ".cache" / "releaser"


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))           # skickar ingenting
        return s.getsockname()[0]
    finally:
        s.close()


def cert() -> tuple[Path, Path]:
    """Ett självsignerat certifikat för servern, skapat en gång."""
    d = RIGG / ".cache"
    crt, key = d / "ota-cert.pem", d / "ota-key.pem"
    if not (crt.exists() and key.exists()):
        d.mkdir(parents=True, exist_ok=True)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt",
                        "ec_paramgen_curve:prime256v1", "-nodes", "-days", "3650",
                        "-subj", "/CN=lovglod-testrigg", "-keyout", str(key), "-out", str(crt)],
                       check=True, capture_output=True)
    return crt, key


def gh_repo() -> str:
    """Repot releaserna ligger i, ur OTA_DEFAULT_SOURCE i config.h. gh får det
    uttryckligen: riggen körs inte alltid i en git-utcheckning."""
    m = re.search(r'#define\s+OTA_DEFAULT_SOURCE\s+"([^"]+)"',
                  (REPO / "include" / "config.h").read_text(encoding="utf-8"))
    return m.group(1) if m else "markusbackman/lovglod"


def latest_prerelease() -> str:
    out = subprocess.run(["gh", "release", "list", "-R", gh_repo(), "--limit", "20", "--json",
                          "tagName,isPrerelease,isDraft"], capture_output=True, text=True, check=True)
    for r in json.loads(out.stdout):
        if r["isPrerelease"] and not r["isDraft"]:
            return r["tagName"]
    raise RuntimeError("ingen pre-release hittades")


def fetch(tag: str) -> Path:
    """Laddar ner firmware.bin + firmware.json för en release (en gång) och
    kontrollerar summan mot manifestet."""
    d = CACHE / tag
    if not (d / "firmware.json").exists():
        tmp = d.parent / (d.name + ".tmp")        # with_suffix gör v1.9.0 till v1.9.tmp
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        subprocess.run(["gh", "release", "download", tag, "-R", gh_repo(), "-p", "firmware.bin",
                        "-p", "firmware.json", "-D", str(tmp)], check=True)
        shutil.rmtree(d, ignore_errors=True)
        tmp.rename(d)
    man = json.loads((d / "firmware.json").read_text())
    sha = hashlib.sha256((d / "firmware.bin").read_bytes()).hexdigest()
    if sha != man["sha256"]:
        raise RuntimeError(f"{tag}: firmware.bin stämmer inte med manifestet")
    return d


def _version_key(v: str) -> tuple:
    """Semver-ordning som OtaPolicy::compareVersions, för att se om lampan
    kör något äldre än kandidaten."""
    core, _, pre = v.lstrip("v").split("+")[0].partition("-")
    nums = tuple(int(x) for x in core.split("."))
    if not pre:
        return nums, (1,)
    parts = []
    for p in pre.split("."):
        chunks = re.findall(r"\d+|\D+", p)
        parts.append((0, int(p), ()) if p.isdigit() else
                     (1, 0, tuple((0, int(c), "") if c.isdigit() else (1, 0, c) for c in chunks)))
    return nums, (0, tuple(parts))


def older(a: str, b: str) -> bool:
    return _version_key(a) < _version_key(b)


class OtaServer:
    def __init__(self, port: int) -> None:
        self.port = port
        self.host = lan_ip()
        self.release: Path | None = None
        self.mode = "ok"
        self.version_override: str | None = None
        self.requests: list[tuple[float, str]] = []
        self.bytes_sent = 0
        self.slow_bps = 40_000
        outer = self

        class Handler(BaseHTTPRequestHandler):
            # Utan det väntar varje halvfullt segment på lampans fördröjda
            # ACK, och nedladdningen kröp fram i 5–9 kB/s.
            disable_nagle_algorithm = True

            def log_message(self, *a):  # tyst
                pass

            def do_GET(self):  # noqa: N802
                outer.requests.append((time.time(), self.path))
                if outer.release is None:
                    self.send_error(404)
                    return
                if self.path.split("?")[0].endswith((".json",)):
                    body = json.dumps(outer.manifest()).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path.split("?")[0].endswith("firmware.bin"):
                    outer.serve_bin(self)
                else:
                    self.send_error(404)

        self.httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(*cert())
        self.httpd.socket = ctx.wrap_socket(self.httpd.socket, server_side=True)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def manifest_url(self) -> str:
        return f"https://{self.host}:{self.port}/firmware.json"

    def serve(self, release: Path, mode: str = "ok", version: str | None = None) -> None:
        self.release, self.mode, self.version_override = release, mode, version
        self.bytes_sent = 0

    def manifest(self) -> dict:
        m = json.loads((self.release / "firmware.json").read_text())
        m["url"] = f"https://{self.host}:{self.port}/firmware.bin"
        if self.version_override:
            m["version"] = self.version_override
        if self.mode == "bad_sha":
            m["sha256"] = "0" * 64
        elif self.mode == "bad_sig":
            sig = bytearray(base64.b64decode(m["sig"]))
            sig[len(sig) // 2] ^= 0x01
            m["sig"] = base64.b64encode(bytes(sig)).decode()
        return m

    def serve_bin(self, h: BaseHTTPRequestHandler) -> None:
        data = (self.release / "firmware.bin").read_bytes()
        h.send_response(200)
        h.send_header("Content-Type", "application/octet-stream")
        h.send_header("Content-Length", str(len(data)))
        h.end_headers()
        if self.mode == "bad_bin":
            buf = bytearray(data)
            buf[len(buf) // 2] ^= 0x01
            data = bytes(buf)
        limit = len(data) // 2 if self.mode == "truncate" else len(data)
        step = 4096 if self.mode == "slow" else 16384
        try:
            for i in range(0, limit, step):
                h.wfile.write(data[i:min(i + step, limit)])
                self.bytes_sent = min(i + step, limit)
                if self.mode == "slow":
                    time.sleep(step / self.slow_bps)
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
            return
        if self.mode == "truncate":
            h.close_connection = True
            try:
                h.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def stop_serving(self) -> None:
        self.release = None

    def progress(self) -> float:
        if not self.release:
            return 0.0
        return self.bytes_sent / max(1, (self.release / "firmware.bin").stat().st_size)

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
