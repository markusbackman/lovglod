"""rigg.toml och konstanter ur firmwarens include/config.h."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

RIGG = Path(__file__).resolve().parent.parent          # tools/testrigg
REPO = RIGG.parent.parent


@dataclass
class Config:
    port: str = "auto"
    ip: str = ""
    kamera: str = ""
    kamera_bredd: int = 1280
    kamera_hojd: int = 720
    kamera_insvangning: int = 8
    plugg_typ: str = "ingen"
    plugg_adress: str = ""
    plugg_entitet: str = ""
    ota_port: int = 8765
    ota_kandidat: str = ""
    ota_gammal: str = "v1.8.0"
    granser: dict = field(default_factory=dict)

    def grans(self, name: str, default):
        return type(default)(self.granser.get(name, default))


def load(path: Path | None = None) -> Config:
    path = path or RIGG / "rigg.toml"
    if not path.exists():
        path = RIGG / "rigg.example.toml"
    d = tomllib.loads(path.read_text(encoding="utf-8"))
    la, ka, pl, ota = (d.get(k, {}) for k in ("lampa", "kamera", "plugg", "ota"))
    return Config(
        port=la.get("port", "auto"),
        ip=la.get("ip", ""),
        kamera=str(ka.get("enhet", "")),
        kamera_bredd=ka.get("bredd", 1280),
        kamera_hojd=ka.get("hojd", 720),
        kamera_insvangning=ka.get("insvangning", 8),
        plugg_typ=pl.get("typ", "ingen"),
        plugg_adress=pl.get("adress", ""),
        plugg_entitet=pl.get("entitet", ""),
        ota_port=ota.get("port", 8765),
        ota_kandidat=ota.get("kandidat", ""),
        ota_gammal=ota.get("gammal", "v1.8.0"),
        granser=d.get("granser", {}),
    )


def firmware_define(name: str, default: int) -> int:
    """Ett #define ur include/config.h som heltal. Klarar '(5UL * 60 * 1000)'."""
    text = (REPO / "include" / "config.h").read_text(encoding="utf-8")
    m = re.search(rf"#define\s+{name}\s+\(?([\dUL\s*]+)\)?", text)
    if not m:
        return default
    v = 1
    for part in m.group(1).split("*"):
        part = part.strip().rstrip("UL")
        if part:
            v *= int(part)
    return v
