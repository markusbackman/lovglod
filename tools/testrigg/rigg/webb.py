"""Lampans webbserver: statussidan, inställningar, /push och /update.

Samma vägar finns i 1.8.0, så det här är vad testriggen använder mot en lampa
utan #-protokollet.
"""

from __future__ import annotations

import gzip
import json
import re
import time
from html.parser import HTMLParser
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
             timeout: float | None = None,
             headers: dict | None = None) -> tuple[int, str]:
        """headers: extra huvuden, t.ex. Origin eller Host som en annan
        webbplats skulle ha skickat."""
        hdrs = dict(headers or {})
        if ctype:
            hdrs["Content-Type"] = ctype
        for attempt in range(self.retries + 1):
            req = Request(self.base + path, data=body, headers=hdrs)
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

    def fetch(self, path: str, timeout: float | None = None) -> tuple[int, dict, bytes]:
        """GET med svarshuvudena och kroppen som den kom — gzip packas inte upp,
        så att testerna ser vad lampan faktiskt skickar."""
        req = Request(self.base + path)
        try:
            with _OPENER.open(req, timeout=timeout or self.timeout) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
        except HTTPError as e:
            return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read() if e.fp else b""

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


def unpack(headers: dict, body: bytes) -> bytes:
    """Kroppen som webbläsaren ser den: uppackad om den kom gzippad."""
    if headers.get("content-encoding", "").lower() == "gzip":
        return gzip.decompress(body)
    return body


class Page(HTMLParser):
    """Det en webbläsare hämtar och skickar från en sida: resurserna (stilmall,
    bilder, skript) och formulären med de värden de skulle skickas med."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.resources: list[str] = []
        self.inline_style = False
        self.forms: list[dict] = []          # {"action", "method", "fields": [(namn, värde)]}
        self._select: dict | None = None     # {"name", "chosen", "first"}
        self._option: dict | None = None
        self._textarea: str | None = None
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("href"):
            self.resources.append(a["href"])
        elif tag in ("img", "script") and a.get("src"):
            self.resources.append(a["src"])
        elif tag == "style":
            self.inline_style = True
        elif tag == "form":
            self.forms.append({"action": a.get("action", ""), "method": (a.get("method") or "get").upper(),
                               "fields": []})
        elif not self.forms:
            return
        elif tag == "input" and a.get("name"):
            kind = (a.get("type") or "text").lower()
            if kind in ("submit", "button", "reset", "image", "file"):
                return
            if kind in ("checkbox", "radio") and "checked" not in a:
                return
            self.forms[-1]["fields"].append((a["name"], a.get("value") or ("on" if kind == "checkbox" else "")))
        elif tag == "select" and a.get("name"):
            self._select = {"name": a["name"], "chosen": None, "first": None}
        elif tag == "option" and self._select is not None:
            self._end_option()               # ett nytt <option> stänger det förra
            self._option = {"value": a.get("value"), "text": "", "selected": "selected" in a}
        elif tag == "textarea" and a.get("name"):
            self._textarea = a["name"]
            self.forms[-1]["fields"].append((a["name"], ""))

    def handle_data(self, data):
        if self._option is not None:
            self._option["text"] += data
        if self._textarea is not None:
            n, v = self.forms[-1]["fields"][-1]
            self.forms[-1]["fields"][-1] = (n, v + data)

    def _end_option(self):
        o, self._option = self._option, None
        if o is None or self._select is None:
            return
        v = o["value"] if o["value"] is not None else o["text"].strip()
        if self._select["first"] is None:
            self._select["first"] = v
        if o["selected"]:
            self._select["chosen"] = v

    def handle_endtag(self, tag):
        if tag == "option":
            self._end_option()
        elif tag == "select" and self._select is not None:
            self._end_option()               # <option> utan </option>
            s, self._select = self._select, None
            v = s["chosen"] if s["chosen"] is not None else s["first"]
            if v is not None and self.forms:
                self.forms[-1]["fields"].append((s["name"], v))
        elif tag == "textarea":
            self._textarea = None

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def form(self, action: str) -> list[dict]:
        return [f for f in self.forms if f["action"] == action]
