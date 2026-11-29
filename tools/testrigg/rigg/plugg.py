"""Smarta pluggen som lampans nätdel sitter i.

Viktigt om USB: matas ESP32:an också från datorns USB-port slår ett avbrott i
pluggen bara av listen — kortet lever vidare på USB:ns 5 V och startar inte
om. För riktiga strömavbrott behövs en USB-adapter som bryter VBUS men släpper
igenom data ("USB power blocker"). Då försvinner också serieporten när
pluggen slår av, och lampa.py öppnar den igen när den kommer tillbaka.
"""

from __future__ import annotations

import json
import os
import time
from urllib.parse import quote
from urllib.request import Request, urlopen


class Plug:
    name = "ingen"
    measures = False          # kan läsa av effekten

    def on(self) -> None: ...
    def off(self) -> None: ...

    def power_w(self) -> float | None:
        return None

    def cycle(self, off_s: float) -> None:
        self.off()
        time.sleep(off_s)
        self.on()


def _get(url: str, timeout: float = 5, headers: dict | None = None,
         body: bytes | None = None) -> dict:
    req = Request(url, data=body, headers=headers or {})
    with urlopen(req, timeout=timeout) as r:
        text = r.read().decode()
    return json.loads(text) if text.strip().startswith(("{", "[")) else {}


class ShellyGen2(Plug):
    """Shelly Plus/Pro/Gen3 (RPC-API). Plus Plug S mäter effekten."""
    name, measures = "shelly2", True

    def __init__(self, host: str) -> None:
        self.base = f"http://{host}/rpc"

    def on(self) -> None:
        _get(f"{self.base}/Switch.Set?id=0&on=true")

    def off(self) -> None:
        _get(f"{self.base}/Switch.Set?id=0&on=false")

    def power_w(self) -> float | None:
        return _get(f"{self.base}/Switch.GetStatus?id=0").get("apower")


class ShellyGen1(Plug):
    name, measures = "shelly1", True

    def __init__(self, host: str) -> None:
        self.base = f"http://{host}"

    def on(self) -> None:
        _get(f"{self.base}/relay/0?turn=on")

    def off(self) -> None:
        _get(f"{self.base}/relay/0?turn=off")

    def power_w(self) -> float | None:
        meters = _get(f"{self.base}/status").get("meters") or [{}]
        return meters[0].get("power")


class Tasmota(Plug):
    name, measures = "tasmota", True

    def __init__(self, host: str) -> None:
        self.base = f"http://{host}/cm?cmnd="

    def on(self) -> None:
        _get(self.base + quote("Power On"))

    def off(self) -> None:
        _get(self.base + quote("Power Off"))

    def power_w(self) -> float | None:
        sns = _get(self.base + quote("Status 8")).get("StatusSNS", {})
        return sns.get("ENERGY", {}).get("Power")


class HomeAssistant(Plug):
    """Vilken switch-entitet som helst i Home Assistant. Effekten läses ur en
    sensor med samma namn och _power på slutet, om den finns."""
    name = "homeassistant"

    def __init__(self, host: str, entity: str) -> None:
        self.base = host if "://" in host else f"http://{host}:8123"
        self.entity = entity
        token = os.environ.get("HA_TOKEN", "")
        if not token:
            raise RuntimeError("HA_TOKEN saknas i miljön")
        self.headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        self.measures = True

    def _svc(self, svc: str) -> None:
        _get(f"{self.base}/api/services/switch/{svc}", headers=self.headers,
             body=json.dumps({"entity_id": self.entity}).encode())

    def on(self) -> None:
        self._svc("turn_on")

    def off(self) -> None:
        self._svc("turn_off")

    def power_w(self) -> float | None:
        sensor = "sensor." + self.entity.split(".", 1)[-1] + "_power"
        try:
            v = _get(f"{self.base}/api/states/{sensor}", headers=self.headers).get("state")
            return float(v)
        except Exception:  # noqa: BLE001
            return None


class Kasa(Plug):
    """TP-Link Kasa/Tapo via python-kasa (uv sync --extra kasa)."""
    name = "kasa"

    def __init__(self, host: str) -> None:
        import asyncio

        from kasa import Discover               # type: ignore[import-not-found]
        self._asyncio = asyncio
        self._dev = asyncio.run(Discover.discover_single(
            host, username=os.environ.get("KASA_USER"), password=os.environ.get("KASA_PASS")))
        self.measures = "Energy" in getattr(self._dev, "modules", {})

    def _run(self, coro):
        return self._asyncio.run(coro)

    def on(self) -> None:
        self._run(self._dev.turn_on())

    def off(self) -> None:
        self._run(self._dev.turn_off())

    def power_w(self) -> float | None:
        self._run(self._dev.update())
        energy = self._dev.modules.get("Energy")
        return getattr(energy, "current_consumption", None) if energy else None


class Manual(Plug):
    """Ingen plugg: testet ber en människa. Kör pytest med -s."""
    name = "manuell"

    def on(self) -> None:
        input("\n>>> Sätt i lampans nätdel och tryck Enter ")

    def off(self) -> None:
        input("\n>>> Dra ur lampans nätdel och tryck Enter ")


def make(kind: str, host: str = "", entity: str = "") -> Plug | None:
    kind = (kind or "ingen").lower()
    if kind == "ingen":
        return None
    if kind == "manuell":
        return Manual()
    if not host:
        raise RuntimeError(f"pluggen {kind} behöver en adress i rigg.toml")
    return {"shelly2": lambda: ShellyGen2(host), "shelly1": lambda: ShellyGen1(host),
            "tasmota": lambda: Tasmota(host), "kasa": lambda: Kasa(host),
            "homeassistant": lambda: HomeAssistant(host, entity)}[kind]()


class Logged:
    """En plugg vars av och på hamnar i rapportens tidslinje (events)."""

    def __init__(self, plug, events: list) -> None:
        self._p, self._ev = plug, events

    def __getattr__(self, name):
        return getattr(self._p, name)

    def on(self) -> None:
        self._p.on()
        self._ev.append({"t": time.time(), "kind": "power_on", "text": "ström på"})

    def off(self) -> None:
        self._ev.append({"t": time.time(), "kind": "power_off", "text": "ström av"})
        self._p.off()

    def cycle(self, off_s: float) -> None:
        self.off()
        time.sleep(off_s)
        self.on()
