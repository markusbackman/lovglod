#!/usr/bin/env python3
"""Nattkörningen: samma tester mot flera versioner i rad, utan någon vid bänken.

    uv run python natt.py v1.8.0 v1.9.0-rc1 v1.9.0-rc2 v1.9.0-rc3 v1.9.0-rc4 v1.9.0-rc5
    uv run python natt.py v1.8.0 v1.9.0-rc5 -m "power or smoke" -- --cykler 5
    uv run python natt.py --prova v1.8.0 v1.9.0-rc5     # bara förberedelserna, inga byten

För varje version, i den ordning de står:

  1. Installerar den över OTA från datorn: de riktiga CI-signerade releaserna
     (gh), serverade av testriggens OTA-server, och knappen "Sök uppdatering
     nu". Med --usb skrivs firmware.bin i stället över USB med esptool
     (ingen BOOT-knapp behövs, NVS behålls) — för när lampan inte når datorn,
     som från ett IoT-nät. Lokala byggen anges som VERSION=sökväg/firmware.bin
     (bara med --usb). Kör lampan redan versionen hoppas installationen över.
  2. Väntar tills den nya versionen kvitterat sig som frisk (OTA_VALIDATE_AFTER_MS).
  3. Kör pytest. Varje körning sparas under resultat/<version>/ och läggs i
     historiken, som vanligt.

En version som inte går att installera eller vars tester faller stoppar inte
natten — nästa version körs ändå. Till sist jämför jamfor.py den sista
versionen med den förra, och resultat/jamforelse.html visar alla versionerna.

Lampans uppdateringskälla pekas mot datorn under natten och återställs till
standardkällan efteråt (--behall-kallan låter den peka kvar). Sammanfattningen
och varje versions pytest-utskrift hamnar i resultat/natt-<tid>/.

Äldre versioner än testrigg-bygget saknar #-protokollet. Där körs bara det som
klarar sig utan: uppstarten ur loggen, kallstarterna, webben och effekten.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rigg import config, ota  # noqa: E402
from rigg.config import REPO  # noqa: E402
from rigg.lampa import Lamp, LampError, find_port, is_net  # noqa: E402
from rigg.webb import Web  # noqa: E402

RIGG = Path(__file__).resolve().parent
RESULTS = RIGG / "resultat"
INSTALL_S = 300                     # knapp → omstart i den nya versionen
VALIDATE_S = 3 * 60 + 90            # OTA_VALIDATE_AFTER_MS + marginal
PYTEST_S = 3 * 3600                 # en version som hänger får inte ta hela natten
USB_BOOT_S = 120                    # esptool klar → uppstart i den nya versionen
# esptool från PlatformIO. Kortets auto-reset fungerar: ingen BOOT-knapp behövs.
ESPTOOL = [str(Path.home() / ".platformio/penv/bin/python"),
           str(Path.home() / ".platformio/packages/tool-esptoolpy/esptool.py")]
OTADATA = (0xE000, 0x2000)          # min_spiffs.csv
APP0 = 0x10000
DEAD_SOURCE = "http://127.0.0.1:9/firmware.json"   # ingen lyssnar: inga uppdateringar


def say(msg: str, log=None) -> None:
    line = f"{time.strftime('%H:%M:%S')}  {msg}"
    print(line, flush=True)
    if log:
        log.write(line + "\n")
        log.flush()


def default_source() -> str:
    m = re.search(r'#define\s+OTA_DEFAULT_SOURCE\s+"([^"]+)"',
                  (REPO / "include" / "config.h").read_text(encoding="utf-8"))
    return m.group(1) if m else "markusbackman/lovglod"


def lamp_info(lp: Lamp) -> dict:
    """Version och IP, oavsett om firmwaren har #-protokollet."""
    if lp.has_protocol():
        s = lp.status()
        st = lp.try_cmd("settings") or {}
        return {"fw": s["fw"], "ip": s["ip"], "protocol": True,
                "otaSource": st.get("otaSource"), "otaBeta": st.get("otaBeta")}
    i = lp.legacy_info()
    return {"fw": i["fw"], "ip": i["ip"], "protocol": False}


def open_lamp(port: str, log_path: Path) -> Lamp:
    lp = Lamp(port, log_path)
    time.sleep(0.5)
    return lp


def wait_alive_any(lp: Lamp, timeout: float) -> dict:
    """Väntar tills lampan svarar, med eller utan protokoll, har fått en IP och
    webbservern är uppe. Att öppna serieporten startar om lampan på macOS trots
    låg DTR/RTS, så direkt efter open_lamp är den mitt i uppstarten."""
    end = time.time() + timeout
    last: Exception | str | None = None
    while time.time() < end:
        try:
            info = lamp_info(lp)
            if info["ip"] in ("", "0.0.0.0"):
                last = f"ingen IP än (läge: ansluter)"
            elif not Web(info["ip"], timeout=3, retries=1).alive():
                last = f"webbservern på {info['ip']} svarar inte än"
            else:
                return info
        except LampError as e:
            last = e
        time.sleep(2)
    raise LampError(f"lampan svarade inte inom {timeout:.0f} s ({last})")


def github_manifest(tag: str) -> str:
    """Releasens firmware.json på GitHub. Lampan hämtar den och firmwaren själv,
    så riggen behöver inte kunna nås från lampan (IoT-nätet släpper inte det)."""
    repo = default_source()
    return f"https://github.com/{repo}/releases/download/{tag}/firmware.json"


def install(lp: Lamp, web: Web, server: ota.OtaServer | None, release: Path, tag: str, log) -> None:
    """Pekar lampan på releasen och trycker på knappen: riggens egen OTA-server,
    eller utan server releasen på GitHub. Kastar om versionen inte kommer upp
    eller inte kvitteras."""
    want = tag.lstrip("v")
    if server:
        server.serve(release)
        source = server.manifest_url
    else:
        source = github_manifest(tag)
    web.settings(otasrc=source, otabeta="0")
    time.sleep(1)
    t0 = time.time()
    web.update_now()
    say(f"  installerar {tag} …", log)
    boot = lp.wait_boot(INSTALL_S, since=t0)
    if boot.version != want:
        # Startade i fel version: rollback, eller en omstart innan installationen.
        raise LampError(f"startade i {boot.version}, väntade {want}")
    say(f"  startade i {boot.version} efter {boot.t - t0:.0f} s, väntar på kvittensen", log)
    ok = lp.wait_line_at(r"\[ota\] kvitterad som frisk", VALIDATE_S, since=lp.index_at(boot.t))
    say(f"  kvitterad efter {ok.t - boot.t:.0f} s", log)


def install_usb(lp: Lamp, port: str, release: Path, tag: str, serial_log: Path, log) -> Lamp:
    """Skriver releasens firmware.bin till app0 över USB och tömmer otadata, så
    att bootloadern startar app0. NVS (WiFi, inställningar) lämnas orörd. Det är
    samma signerade app som OTA hade installerat, men OTA-vägen (hämtning,
    signaturkontroll, kvittens, rollback) provas inte. Ger en ny Lamp."""
    want = tag.lstrip("v")
    lp.close()
    blank = release / "otadata-tom.bin"
    if not blank.exists():
        blank.write_bytes(b"\xff" * OTADATA[1])
    say(f"  flashar {tag} över USB …", log)
    r = subprocess.run(ESPTOOL + ["--chip", "esp32", "--port", port, "--baud", "460800",
                                  "--before", "default_reset", "--after", "hard_reset",
                                  "write_flash", hex(OTADATA[0]), str(blank),
                                  hex(APP0), str(release / "firmware.bin")],
                       capture_output=True, text=True, timeout=300)
    with open(serial_log.parent / f"esptool-{tag}.log", "w", encoding="utf-8") as fh:
        fh.write(r.stdout + r.stderr)
    t0 = time.time()
    lp = open_lamp(port, serial_log)
    if r.returncode != 0:
        tail = (r.stdout + r.stderr).strip().splitlines()[-1:]
        raise LampError(f"esptool avslutades med {r.returncode}: {tail[0] if tail else ''}")
    # Att öppna porten startar om lampan en gång till; ta den sista uppstarten.
    boot = lp.wait_boot(USB_BOOT_S, since=t0 - 5)
    deadline = time.time() + 10
    while time.time() < deadline:
        later = lp.boots_since(boot.t + 0.5)
        if later:
            boot = later[-1]
        time.sleep(1)
    if boot.version != want:
        raise LampError(f"startade i {boot.version}, väntade {want}")
    say(f"  startade i {boot.version} efter {boot.t - t0:.0f} s", log)
    return lp


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("versioner", nargs="+", help="releasetaggar i körordning, t.ex. v1.8.0 v1.9.0-rc1")
    ap.add_argument("-m", dest="markers", default="not ota",
                    help='pytest -m (standard "not ota": allt som lampan klarar, OTA-testerna '
                         'krockar med nattens egen OTA-server; med --usb eller --github går '
                         'hela sviten med -m "")')
    ap.add_argument("--port", default=None)
    ap.add_argument("--rigg", default=None)
    ap.add_argument("--behall-kallan", action="store_true",
                    help="låt lampan peka på datorn efteråt i stället för standardkällan")
    ap.add_argument("--usb", action="store_true",
                    help="installera med esptool över USB i stället för OTA: behåller NVS, "
                         "men provar inte OTA-vägen. Ingen OTA-server, inget nätverk till datorn.")
    ap.add_argument("--github", action="store_true",
                    help="installera med OTA från releasen på GitHub i stället för riggens egen "
                         "server. Standard när porten är tcp://, där riggen inte kan nås från lampan.")
    ap.add_argument("--prova", action="store_true",
                    help="hämta releaserna, hitta lampan och visa planen — byt inget")
    ap.add_argument("--tester", type=Path, default=None,
                    help="testriggsmapp att köra pytest från (standard: den här). Vakten pekar "
                         "på en utcheckning av rc-taggen, så att testerna matchar firmwaren.")
    ap.add_argument("pytest_args", nargs=argparse.REMAINDER,
                    help="efter --: skickas vidare till pytest, t.ex. -- --cykler 5")
    args = ap.parse_args()
    extra = [a for a in args.pytest_args if a != "--"]
    if not shutil.which("gh"):
        print("gh saknas. brew install gh && gh auth login")
        return 2

    cfg = config.load(Path(args.rigg) if args.rigg else None)
    port = args.port or find_port(cfg.port)
    if is_net(port):
        # Över nätet finns ingen kabel för esptool, och lampan når inte riggen:
        # releasen hämtas från GitHub. Samma signerade fil som --usb skriver.
        if args.usb:
            print("Porten är tcp:// — installerar från GitHub i stället för över USB.")
        args.usb, args.github = False, True
    # Bara nattens egen OTA-server krockar med OTA-testernas: installeras
    # releasen över USB eller från GitHub går hela sviten, OTA-testerna med.
    if not (args.usb or args.github):
        if "ota" in re.findall(r"\b\w+\b", args.markers.replace("not ota", "")):
            print("OTA-testerna startar en egen server på samma port — välj bort dem med -m,\n"
                  "eller installera med --usb eller --github.")
            return 2
        if "not ota" not in args.markers:
            args.markers = f"({args.markers}) and not ota" if args.markers.strip() else "not ota"
    out = RESULTS / f"natt-{time.strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True)
    log = open(out / "natt.log", "a", encoding="utf-8")

    # Datorn får inte somna mitt i natten.
    if shutil.which("caffeinate"):
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])

    say(f"Natten: {' → '.join(args.versioner)}, pytest -m \"{args.markers}\" {' '.join(extra)}", log)
    releases: dict[str, Path] = {}
    for arg in list(args.versioner):
        if "=" in arg:
            # Ett lokalt bygge: VERSION=sökväg/firmware.bin, byggt med
            # -DFW_VERSION='"VERSION"' så att lampan säger samma sak. Bara --usb.
            ver, path = arg.split("=", 1)
            if not args.usb:
                say(f"{arg}: lokala byggen går bara med --usb, inte över nätet", log)
                return 2
            d = RIGG / ".cache" / "lokal" / ver
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(path).expanduser(), d / "firmware.bin")
            args.versioner[args.versioner.index(arg)] = ver
            releases[ver] = d
            say(f"  {ver}: lokalt bygge från {path}", log)
            continue
        releases[arg] = ota.fetch(arg)
        say(f"  {arg}: hämtad", log)

    lp = open_lamp(port, out / "natt-serie.log")
    try:
        info = wait_alive_any(lp, 90)
    except LampError as e:
        say(f"Hittar ingen lampa på {port}: {e}", log)
        return 2
    web = Web(cfg.ip or info["ip"], retries=4)
    if not web.alive():
        say(f"Lampans webbserver svarar inte på {web.base}", log)
        return 2
    orig_source = info.get("otaSource") or default_source()
    orig_beta = info.get("otaBeta")
    say(f"Lampan kör {info['fw']} på {port}, IP {info['ip']}"
        f"{'' if info['protocol'] else ' (utan #-protokoll)'}", log)
    if args.prova:
        lp.close()
        say("--prova: allt hittat, inget bytt.", log)
        return 0

    server = None
    if args.usb:
        say("Installerar över USB (esptool), inte OTA", log)
        # Ingen egen uppdatering mitt i ett test: en -dev eller en rc på
        # betakanalen hämtar annars en release från GitHub. Återställs efteråt.
        try:
            Web(cfg.ip or info["ip"], retries=4).settings(otasrc=DEAD_SOURCE)
            say(f"  uppdateringskällan pekar på {DEAD_SOURCE} under natten", log)
        except Exception as e:  # noqa: BLE001
            say(f"  kunde inte stänga av uppdateringarna: {e}", log)
    elif args.github:
        say("Installerar med OTA från GitHub-releaserna", log)
    else:
        server = ota.OtaServer(cfg.ota_port)
        say(f"OTA-servern på {server.manifest_url}", log)
    results = []
    try:
        for tag in args.versioner:
            t_start = time.time()
            row = {"tag": tag, "install": "", "pytest": "", "minuter": 0, "rapport": ""}
            results.append(row)
            say(f"── {tag}", log)
            try:
                info = wait_alive_any(lp, 120)
                web = Web(cfg.ip or info["ip"], retries=4)
                if info["fw"] == tag.lstrip("v"):
                    row["install"] = "kördes redan"
                    say("  kör redan den versionen", log)
                elif args.usb:
                    lp = install_usb(lp, port, releases[tag], tag, out / "natt-serie.log", log)
                    info = wait_alive_any(lp, 120)
                    row["install"] = "ok (USB)"
                else:
                    install(lp, web, server, releases[tag], tag, log)
                    row["install"] = "ok (GitHub)" if args.github else "ok"
            except Exception as e:  # noqa: BLE001
                row["install"] = f"MISSLYCKADES: {e}"
                say(f"  installationen misslyckades: {e} — nästa version", log)
                continue

            # pytest öppnar porten själv; två läsare på samma port delar bytena
            # (och lampans TCP-kanal tar bara en klient).
            lp.close()
            before = {p for p in (RESULTS / tag.lstrip("v")).glob("*")} \
                if (RESULTS / tag.lstrip("v")).exists() else set()
            # --port=… i ett stycke: som två argument läser pytest porten som en
            # testsökväg innan conftest laddats, och rootdir blir /dev.
            tests_dir = (args.tester or RIGG).resolve()
            cmd = [sys.executable, "-m", "pytest", "--rootdir", str(tests_dir), "-m", args.markers,
                   "-p", "no:cacheprovider", f"--port={port}"] \
                + ([f"--rigg={args.rigg}"] if args.rigg else []) + extra
            say(f"  pytest -m \"{args.markers}\" …", log)
            with open(out / f"{tag}.log", "w", encoding="utf-8") as fh:
                try:
                    rc = subprocess.run(cmd, cwd=tests_dir, stdout=fh, stderr=subprocess.STDOUT,
                                        timeout=PYTEST_S).returncode
                    row["pytest"] = {0: "godkänd", 1: "tester föll", 5: "inga tester kördes"}.get(
                        rc, f"avslutades med {rc}")
                except subprocess.TimeoutExpired:
                    row["pytest"] = f"AVBRUTEN efter {PYTEST_S // 3600} h"
            tail = (out / f"{tag}.log").read_text(encoding="utf-8").strip().splitlines()[-1:]
            say(f"  {row['pytest']}: {tail[0] if tail else ''}", log)
            new = sorted({p for p in (RESULTS / tag.lstrip("v")).glob("*")} - before) \
                if (RESULTS / tag.lstrip("v")).exists() else []
            if new:
                row["rapport"] = str(new[-1].relative_to(RESULTS) / "rapport.html")
            row["minuter"] = round((time.time() - t_start) / 60)
            lp = open_lamp(port, out / "natt-serie.log")
    finally:
        try:
            info = wait_alive_any(lp, 120)
            web = Web(cfg.ip or info["ip"], retries=4)
            if not args.behall_kallan:
                fields = {"otasrc": orig_source}
                if orig_beta is not None:
                    fields["otabeta"] = "1" if orig_beta else "0"
                web.settings(**fields)
                say(f"Uppdateringskällan tillbaka till {orig_source}"
                    + ("" if orig_beta is not None else " (betakanalen orörd: okänd före natten)"), log)
        except Exception as e:  # noqa: BLE001
            say(f"Kunde inte återställa uppdateringskällan: {e} — gör det på lampans sida", log)
        if server:
            server.close()
        lp.close()

    say("── Sammanfattning", log)
    for r in results:
        say(f"  {r['tag']:<14} installation: {r['install']:<14} tester: {r['pytest'] or '—':<20} "
            f"{r['minuter']:>3} min  {r['rapport']}", log)
    # Samma sak maskinläsbart, för vakt.py som rapporterar vidare.
    (out / "sammanfattning.json").write_text(json.dumps(results, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    rc = subprocess.run([sys.executable, str(RIGG / "jamfor.py")], cwd=RIGG).returncode
    say(f"Jämförelsen: {RESULTS / 'jamforelse.html'}", log)
    log.close()
    return 0 if all(r["install"] in ("ok", "ok (USB)", "ok (GitHub)", "kördes redan") for r in results) and rc in (0, 1) else 1


if __name__ == "__main__":
    sys.exit(main())
