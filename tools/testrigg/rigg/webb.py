"""Lampans webbserver: statussidan, inställningar, /push och /update.

Samma vägar finns i 1.8.0, så det här är vad testriggen använder mot en lampa
utan #-protokollet.
"""

from __future__ import annotations

import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):     # /settings svarar 303
        return None


_OPENER = build_opener(_NoRedirect)


class Web:
    def __init__(self, ip: str, timeout: float = 8, retries: int = 0) -> None:
        self.base = ("http://" + ip if "://" not in ip else ip).rstrip("/")
        self.timeout = timeout
        # Nya försök när anslutningen inte går fram. Testerna kör med 0, så att
        # en webbserver som tappar anrop syns; natt.py styr lampan med några.
        self.retries = retries

    def call(self, path: str, body: bytes | None = None, ctype: str = "",
             timeout: float | None = None) -> tuple[int, str]:
        for attempt in range(self.retries + 1):
            req = Request(self.base + path, data=body,
                          headers={"Content-Type": ctype} if ctype else {})
            try:
                with _OPENER.open(req, timeout=timeout or self.timeout) as r:
                    return r.status, r.read().decode("utf-8", "replace")
            except HTTPError as e:
                return e.code, e.read().decode("utf-8", "replace") if e.fp else ""
            except (URLError, OSError):
                if attempt == self.retries:
                    raise
                time.sleep(2)
        raise AssertionError("unreachable")

    def get(self, path: str = "/", timeout: float | None = None) -> tuple[int, str]:
        return self.call(path, timeout=timeout)

    def form(self, path: str, **fields) -> int:
        code, _ = self.call(path, urlencode(fields).encode(), "application/x-www-form-urlencoded")
        return code

    def settings(self, **fields) -> int:
        """POST /settings. Fälten heter som i formuläret: bright, otasrc,
        otabeta, dbgpush, lampmode, goaldly ..."""
        return self.form("/settings", **fields)

    def push(self, body: dict) -> tuple[int, str]:
        return self.call("/push", json.dumps(body, ensure_ascii=False).encode(), "application/json")

    def update_now(self) -> int:
        """Knappen "Sök uppdatering nu"."""
        return self.form("/update")

    def alive(self) -> bool:
        try:
            code, _ = self.get("/", timeout=3)
            return code == 200
        except (URLError, OSError):
            return False

    def page_info(self) -> dict:
        """Det statussidan säger, för versioner utan #status."""
        _, page = self.get("/")
        fw = re.search(r"Firmware</[^>]+>\s*<[^>]+>([^<]+)", page)
        mode = re.search(r"Läge: <b>([^<]*)</b>", page)
        return {"fw": fw.group(1).strip() if fw else "?",
                "state": mode.group(1) if mode else "?",
                "dbgpush": "<option value=1 selected>" in page}
