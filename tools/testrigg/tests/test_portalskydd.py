"""Portalskyddet: en främmande webbsida i ägarens webbläsare ska inte kunna
styra lampan — varken med ett dolt formulär (CSRF) eller genom att peka om sin
egen domän till lampans IP (DNS-rebinding).

Prövar request_guard.cpp i lovglod-core, logiken portalen kör före varje rutt,
kompilerad för datorn. Koden tas från senaste bygget (.pio/libdeps) eller från
utcheckningen i LOVGLOD_CORE. Behöver ingen lampa och körs därför också med --sim. Att lampan
faktiskt svarar 403 prövar test_portal.py mot en riktig lampa.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.smoke, pytest.mark.portal]

REPO = Path(__file__).resolve().parents[3]
SRC = Path(os.environ.get("LOVGLOD_CORE") or REPO / ".pio/libdeps/esp32dev/lovglod-core") / "src"
IP, NAME = "192.168.1.37", "lovglod"

DRIVER = r"""
#include <iostream>
#include <string>
#include "request_guard.h"

int main() {
    std::string kind, a, b, c;
    while (std::getline(std::cin, kind, '\t') && std::getline(std::cin, a, '\t') &&
           std::getline(std::cin, b, '\t') && std::getline(std::cin, c)) {
        const bool ok = kind == "host" ? RequestGuard::hostAllowed(a, b, c)
                                       : RequestGuard::sameOrigin(a, b, c);
        std::cout << (ok ? 1 : 0) << '\n';
    }
}
"""


@pytest.fixture(scope="module")
def guard(tmp_path_factory):
    cxx = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        pytest.skip("ingen C++-kompilator")
    if not (SRC / "request_guard.cpp").exists():
        pytest.skip("lovglod-core saknas: kör pio run först, eller sätt LOVGLOD_CORE")
    d = tmp_path_factory.mktemp("portalskydd")
    (d / "driver.cpp").write_text(DRIVER)
    exe = d / "guard"
    r = subprocess.run([cxx, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I", str(SRC),
                        str(d / "driver.cpp"), str(SRC / "request_guard.cpp"), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr

    def ask(kind: str, a: str, b: str, c: str) -> bool:
        out = subprocess.run([str(exe)], input=f"{kind}\t{a}\t{b}\t{c}\n",
                             capture_output=True, text=True, check=True)
        return out.stdout.strip() == "1"
    return ask


@pytest.mark.parametrize("host", [
    IP, f"{IP}:80", "lovglod.local", "LovGlod.Local.", "lovglod",
    "lovglod.lan", "lovglod.fritz.box", "lovglod.home.arpa",
])
def test_lampans_egna_namn_slapps_in(guard, host):
    assert guard("host", host, IP, NAME)


@pytest.mark.parametrize("host", [
    "", "mallory.example", "lovglod.mallory.example", "lovglod.local.mallory.example",
    f"{IP}.nip.io", "192.168.1.38", f"{IP}:8080", "xlovglod.local",
    # Publika toppdomäner som liknar routrarnas: vem som helst kan köpa namnet.
    "lovglod.box", "lovglod.router", "lovglod.home.example",
])
def test_dns_rebinding_avvisas(guard, host):
    assert not guard("host", host, IP, NAME)


@pytest.mark.parametrize("host,origin,referer", [
    ("lovglod.local", "http://lovglod.local", ""),
    (IP, f"http://{IP}:80", ""),
    ("192.168.4.1", "", "http://192.168.4.1/?avancerat=1"),
    # Setup-sidan under telefonens kontroll-URL i captive-fönstret.
    ("captive.apple.com", "http://captive.apple.com", ""),
    # Testriggen, mockservern och curl skickar varken Origin eller Referer.
    (IP, "", ""),
])
def test_lampans_egna_formular_slapps_in(guard, host, origin, referer):
    assert guard("origin", host, origin, referer)


@pytest.mark.parametrize("host,origin,referer", [
    # Mallorys dolda formulär mot /settings och /update.
    ("lovglod.local", "https://mallory.example", ""),
    ("lovglod.local", "http://mallory.example", ""),
    (IP, "https://mallory.example", ""),
    # Sandlådad iframe eller data:-sida.
    ("lovglod.local", "null", ""),
    ("lovglod.local", "https://lovglod.local", ""),
    ("lovglod.local", "http://lovglod.local:8080", ""),
    ("lovglod.local", "http://lovglod.local.mallory.example", ""),
    ("lovglod.local", "", "https://mallory.example/m.html"),
    ("lovglod.local", "", "http://lovglod.local@mallory.example/"),
    # Origin gäller före en Referer som ser rätt ut.
    ("lovglod.local", "http://mallory.example", "http://lovglod.local/"),
    ("", "http://lovglod.local", ""),
])
def test_annan_webbplats_avvisas(guard, host, origin, referer):
    assert not guard("origin", host, origin, referer)
