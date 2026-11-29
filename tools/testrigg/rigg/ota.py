"""Egen uppdateringsserver för OTA-testerna.

Lampan kan peka sin uppdateringskälla mot en egen manifest-URL
("http://…/firmware.json", se Updater::resolveSourceUrl). Här serverar datorn
riktiga, CI-signerade releaser från GitHub — samma filer som flottan får — med
binärens adress omskriven till datorn. Signaturen gäller binären, inte
adressen, så lampan godtar dem. Lokala byggen går inte: de är inte signerade
med CI-nyckeln.

Trasiga varianter för negativa tester:
    bad_sha    fel sha256 i manifestet
    bad_sig    en bit fel i signaturen
    truncate   anslutningen stängs halvvägs genom binären
    slow       binären droppar in, så att strömmen hinner brytas mitt i
"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .config import RIGG

CACHE = RIGG / ".cache" / "releaser"


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))           # skickar ingenting
        return s.getsockname()[0]
    finally:
        s.close()


def latest_prerelease() -> str:
    out = subprocess.run(["gh", "release", "list", "--limit", "20", "--json",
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
        tmp = d.with_suffix(".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        subprocess.run(["gh", "release", "download", tag, "-p", "firmware.bin",
                        "-p", "firmware.json", "-D", str(tmp)], check=True)
        shutil.rmtree(d, ignore_errors=True)
        tmp.rename(d)
    man = json.loads((d / "firmware.json").read_text())
    sha = hashlib.sha256((d / "firmware.bin").read_bytes()).hexdigest()
    if sha != man["sha256"]:
        raise RuntimeError(f"{tag}: firmware.bin stämmer inte med manifestet")
    return d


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
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def manifest_url(self) -> str:
        return f"http://{self.host}:{self.port}/firmware.json"

    def serve(self, release: Path, mode: str = "ok", version: str | None = None) -> None:
        self.release, self.mode, self.version_override = release, mode, version
        self.bytes_sent = 0

    def manifest(self) -> dict:
        m = json.loads((self.release / "firmware.json").read_text())
        m["url"] = f"http://{self.host}:{self.port}/firmware.bin"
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
        limit = len(data) // 2 if self.mode == "truncate" else len(data)
        step = 4096
        try:
            for i in range(0, limit, step):
                h.wfile.write(data[i:min(i + step, limit)])
                self.bytes_sent = min(i + step, limit)
                if self.mode == "slow":
                    time.sleep(step / self.slow_bps)
        except (BrokenPipeError, ConnectionResetError):
            return
        if self.mode == "truncate":
            h.close_connection = True
            try:
                h.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def progress(self) -> float:
        if not self.release:
            return 0.0
        return self.bytes_sent / max(1, (self.release / "firmware.bin").stat().st_size)

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
