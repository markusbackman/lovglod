#!/usr/bin/env python3
"""Vakten: provar varje ny pre-release på riggen, utan att någon startar den.

Körs av launchd på riggdatorn var femtonde minut (se docs/TESTA.md,
"Riggdatorn"). Varje gång:

  1. Frågar GitHub efter pre-releaserna sedan den senaste stabila och tar
     den äldsta som inte är provad och har sin firmware.json (bygget klart).
     En per varv, så att missade rc:er tas igen. Finns ingen händer ingenting.
     En release som provats någon annanstans markeras "hoppad" i vakt.json.
  2. Hämtar den senaste testriggen (git pull på grenen i [vakt] gren).
  3. Sätter statusen "testrigg" på taggens commit till pending, och kör
     natt.py mot releasen.
  4. Sätter statusen till success eller failure, med en rad om vad som hände,
     och skickar en push-notis om [vakt] ntfy är ifyllt: antalen, vilka tester
     som föll och vad som är nytt eller fixat sedan förra provade releasen.
  5. Lägger körningen på GitHub-releasen: testrigg-<tagg>.html (rapporten),
     testrigg-<tagg>.zip (alla loggar och rapportmappar) och ett avsnitt
     "Testriggen" i release-texten med utfallet och de fallna testerna.

En körning som inte kom igång (ingen lampa, inget nät) räknas inte som provad:
nästa varv försöker igen, högst tre gånger per release.

    python vakt.py            # ett varv, som launchd kör det
    python vakt.py --prova    # visa vad som skulle hända, ändra inget
    python vakt.py --tagg v1.9.0-rc9   # prova just den, även om den är provad
    python vakt.py --bifoga v1.9.0-rc9 # lägg en tidigare körning på releasen

Inställningarna ligger i rigg.toml under [vakt]; se rigg.example.toml.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import re
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.request
from pathlib import Path

RIGG = Path(__file__).resolve().parent
REPO = RIGG.parent.parent
RESULTS = RIGG / "resultat"
STATE = RESULTS / "vakt.json"
LOG = RESULTS / "vakt.log"
HISTORY = RESULTS / "historik.jsonl"
CONTEXT = "testrigg"
MAX_ATTEMPTS = 3
NATT_S = 4 * 3600                   # natt.py har egna tidsgränser; det här är nödbromsen


def say(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def settings() -> dict:
    path = RIGG / "rigg.toml"
    d = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    v = d.get("vakt", {})
    return {
        "gren": v.get("gren", "main"),
        "usb": v.get("usb", True),
        # Tomt = hela sviten, långsamma tester och OTA med: varje rc ska
        # klara allt innan den blir stabil.
        "markorer": v.get("markorer", ""),
        "pytest": list(v.get("pytest", [])),
        "ntfy": v.get("ntfy", ""),
    }


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], cwd=REPO, capture_output=True, text=True,
                          check=True).stdout


def candidates() -> list[str]:
    """Pre-releaserna sedan den senaste stabila, äldst först."""
    rels = json.loads(gh("release", "list", "--limit", "40", "--json",
                         "tagName,isPrerelease,isDraft"))
    out = []
    for r in rels:                       # nyast först
        if r["isDraft"]:
            continue
        if not r["isPrerelease"]:
            break
        out.append(r["tagName"])
    return out[::-1]


def has_firmware(tag: str) -> bool:
    assets = json.loads(gh("release", "view", tag, "--json", "assets"))["assets"]
    names = {a["name"] for a in assets}
    return {"firmware.bin", "firmware.json"} <= names


def set_status(tag: str, state: str, text: str) -> None:
    try:
        sha = gh("api", f"repos/{{owner}}/{{repo}}/commits/{tag}", "--jq", ".sha").strip()
        gh("api", "-X", "POST", f"repos/{{owner}}/{{repo}}/statuses/{sha}",
           "-f", f"state={state}", "-f", f"context={CONTEXT}",
           "-f", f"description={text[:140]}")
    except subprocess.CalledProcessError as e:
        say(f"  kunde inte sätta statusen på {tag}: {e.stderr.strip()[:200]}")


def notify(topic: str, title: str, text: str, ok: bool) -> None:
    """Push-notis via ntfy.sh. JSON i stället för rubriker: då kommer å, ä och ö
    fram i rubriken."""
    if not topic:
        return
    body = json.dumps({"topic": topic, "title": title, "message": text,
                       "tags": ["white_check_mark" if ok else "x"],
                       "priority": 3 if ok else 4}).encode("utf-8")
    req = urllib.request.Request("https://ntfy.sh/", data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20).read()
    except Exception as e:  # noqa: BLE001
        say(f"  notisen gick inte fram: {e}")


def pytest_summary(natt_dir: Path | None, tag: str) -> tuple[dict, list[str]]:
    """Antalen (passed, failed …) och de fallna testerna ur pytest-utskriften."""
    log = natt_dir / f"{tag}.log" if natt_dir else None
    if not log or not log.exists():
        return {}, []
    text = log.read_text(encoding="utf-8", errors="replace")
    failed = [m.group(1) for m in re.finditer(r"^(?:FAILED|ERROR) tests/(\S+)", text, re.M)]
    counts = {}
    last = [ln for ln in text.splitlines() if re.match(r"^=+ .*\d+ (passed|failed|error)", ln)]
    if last:
        for n, what in re.findall(r"(\d+) (passed|failed|skipped|deselected|errors?)", last[-1]):
            counts[what] = int(n)
    return counts, failed


def push_text(tag: str, text: str, counts: dict, failed: list[str], prev: dict | None) -> str:
    """Notisens brödtext: antalen, vad som är nytt sedan förra releasen och
    vad som fortfarande faller."""
    lines = []
    if counts:
        lines.append(", ".join(f"{counts[k]} {k}" for k in
                               ("passed", "failed", "errors", "error", "skipped") if k in counts))
    else:
        lines.append(text)
    if prev is not None and prev.get("fallna") is not None:
        before = set(prev["fallna"])
        new, fixed = [f for f in failed if f not in before], [f for f in before if f not in failed]
        if new:
            lines.append(f"Nya fel sedan {prev['tagg']}:")
            lines += [f"• {f}" for f in new]
        if fixed:
            lines.append(f"Fixat sedan {prev['tagg']}: {len(fixed)}")
            lines += [f"✓ {f}" for f in fixed]
        old = [f for f in failed if f in before]
        if old:
            lines.append(f"Faller fortfarande: {len(old)}")
            lines += [f"• {f}" for f in old]
    elif failed:
        lines.append("Föll:")
        lines += [f"• {f}" for f in failed]
    return "\n".join(lines)[:3800]


MARK_START, MARK_END = "<!-- testrigg -->", "<!-- /testrigg -->"
PRIVATE_IP = re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")


def run_dirs(natt_dir: Path | None, since: str, tag: str) -> list[Path]:
    """Rapportmapparna (resultat/<fw>/<tid>/) som hör till en natt-körning: de
    som startade efter den och före nästa, under versionen som provades
    (en hand-körning däremellan kan ha provat en annan)."""
    start = natt_dir.name.removeprefix("natt-") if natt_dir else since
    later = sorted(p.name.removeprefix("natt-") for p in RESULTS.glob("natt-2*")
                   if p.name.removeprefix("natt-") > start)
    end = later[0] if later else "9"
    runs = sorted((p for p in RESULTS.glob("*/2*") if p.is_dir()
                   and start <= p.name < end and (p / "session.json").exists()),
                  key=lambda p: p.name)
    mine = [p for p in runs if p.parent.name == tag.removeprefix("v")]
    return mine or runs


def attach(tag: str, entry: dict, natt_dir: Path | None, runs: list[Path],
           prev: dict | None, secret: str = "") -> None:
    """Lägger körningen på GitHub-releasen: testrigg-<tag>.zip (natt-loggarna och
    varje rapportmapp), testrigg-<tag>.html (den sista rapporten, att öppna
    direkt) och ett avsnitt "Testriggen" sist i release-texten. Repot är
    publikt, så lokala IP-adresser och ntfy-ämnet skrivs över först."""
    import tempfile

    def scrub(src: Path, dst: Path) -> None:
        text = src.read_text(encoding="utf-8", errors="replace")
        text = PRIVATE_IP.sub("x.x.x.x", text)
        if secret:
            text = text.replace(secret, "…")
        dst.write_text(text, encoding="utf-8")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / f"testrigg-{tag}"
        root.mkdir()
        if natt_dir and natt_dir.is_dir():
            (root / "natt").mkdir()
            for f in natt_dir.iterdir():
                if f.is_file() and not f.name.startswith("."):
                    scrub(f, root / "natt" / f.name)
        for d in runs:
            (root / d.name).mkdir()
            for f in d.iterdir():
                if f.is_file():
                    scrub(f, root / d.name / f.name)
        files = [shutil.make_archive(str(root), "zip", tmp, root.name)]
        last = next((d for d in reversed(runs) if (d / "rapport.html").exists()), None)
        if last:
            html = Path(tmp) / f"testrigg-{tag}.html"
            scrub(last / "rapport.html", html)
            files.append(str(html))
        gh("release", "upload", tag, *files, "--clobber")

    repo = json.loads(gh("repo", "view", "--json", "nameWithOwner"))["nameWithOwner"]
    url = f"https://github.com/{repo}/releases/download/{tag}"
    verdict = {"success": "✅ godkänd", "failure": "❌ föll"}.get(entry.get("utfall"),
                                                               "⚠️ kom inte igång")
    lines = [MARK_START, "## Testriggen", "",
             f"**{verdict}** — {entry['text']} ({entry.get('tid', '')})"]
    counts, failed = entry.get("antal") or {}, entry.get("fallna") or []
    if counts:
        lines.append("")
        lines.append(", ".join(f"{counts[k]} {k}" for k in
                               ("passed", "failed", "errors", "error", "skipped", "deselected")
                               if k in counts))
    if prev is not None and prev.get("fallna") is not None:
        before = set(prev["fallna"])
        groups = [(f"Nya fel sedan {prev['tagg']}", [f for f in failed if f not in before]),
                  (f"Fixat sedan {prev['tagg']}", [f for f in before if f not in failed]),
                  ("Faller fortfarande", [f for f in failed if f in before])]
    else:
        groups = [("Föll", failed)]
    for head, items in groups:
        if items:
            lines += ["", f"{head}:"] + [f"- `{f}`" for f in items]
    lines += ["", f"Rapport: [testrigg-{tag}.html]({url}/testrigg-{tag}.html) · "
                  f"alla loggar: [testrigg-{tag}.zip]({url}/testrigg-{tag}.zip)", MARK_END]
    body = json.loads(gh("release", "view", tag, "--json", "body"))["body"] or ""
    body = re.sub(re.escape(MARK_START) + r".*?" + re.escape(MARK_END), "", body,
                  flags=re.S).rstrip()
    new = (body + "\n\n" if body else "") + "\n".join(lines) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8", delete=False) as fh:
        fh.write(new)
    try:
        gh("release", "edit", tag, "--notes-file", fh.name)
    finally:
        Path(fh.name).unlink(missing_ok=True)


def previous(state: dict, tag: str) -> dict | None:
    """Den provade releasen närmast före tag, att jämföra de fallna testerna med."""
    me = state.get(tag, {}).get("tid") or "9"
    best = max(((t, x) for t, x in state.items() if t != tag
                and x.get("fallna") is not None and x.get("tid", "") < me),
               key=lambda tx: tx[1]["tid"], default=None)
    return dict(best[1], tagg=best[0]) if best else None


def update_repo(branch: str) -> None:
    """git pull utan att tappa riggens egna rader i historik.jsonl, som är
    incheckad men skrivs av varje körning."""
    local = HISTORY.read_text(encoding="utf-8").splitlines() if HISTORY.exists() else []
    subprocess.run(["git", "checkout", "--", str(HISTORY)], cwd=REPO, check=False,
                   capture_output=True)
    subprocess.run(["git", "fetch", "--quiet", "origin", branch], cwd=REPO, check=True)
    subprocess.run(["git", "checkout", "--quiet", "-B", branch, f"origin/{branch}"],
                   cwd=REPO, check=True)
    upstream = HISTORY.read_text(encoding="utf-8").splitlines() if HISTORY.exists() else []
    seen = set(upstream)
    merged = upstream + [ln for ln in local if ln not in seen]
    if merged:
        HISTORY.write_text("\n".join(merged) + "\n", encoding="utf-8")


def prepare_tests(tag: str) -> Path | None:
    """Checka ut taggen i en egen worktree (.cache/prov), så att testerna,
    referensbilderna och config.h är de som hör till rc:n. Vakten och natt.py
    kommer fortfarande från grenen. rigg.toml och resultat/ pekas om till
    riggens egna, så att resultaten hamnar där de alltid gjort.
    Svarar testriggsmappen i utcheckningen, eller None om taggen saknar en."""
    wt = RIGG / ".cache" / "prov"
    t = wt / "tools" / "testrigg"
    links = (t / "resultat", t / "rigg.toml")
    for link in links:
        if link.is_symlink():
            link.unlink()
    git = lambda *a: subprocess.run(["git", *a], cwd=REPO, check=True,
                                    capture_output=True, text=True)
    git("fetch", "--quiet", "--force", "origin", f"refs/tags/{tag}:refs/tags/{tag}")
    if (wt / ".git").exists():
        subprocess.run(["git", "checkout", "--quiet", "--force", "--detach", tag],
                       cwd=wt, check=True, capture_output=True, text=True)
        subprocess.run(["git", "clean", "-fdq"], cwd=wt, check=True)
    else:
        git("worktree", "prune")
        git("worktree", "add", "--quiet", "--force", "--detach", str(wt), tag)
    if not (t / "conftest.py").exists():
        return None
    res = t / "resultat"
    if res.exists():
        shutil.rmtree(res)
    res.symlink_to(RESULTS, target_is_directory=True)
    (t / "rigg.toml").symlink_to(RIGG / "rigg.toml")
    return t


def run_natt(tag: str, cfg: dict, tests: Path | None = None) -> tuple[str, bool, str, Path | None]:
    """Kör natt.py mot taggen. Svarar (utfall, provad, rad, nattmappen):
    provad=False betyder att körningen aldrig kom igång och ska göras om."""
    before = set(RESULTS.glob("natt-*"))
    # Flaggorna före taggen: natt.py:s REMAINDER sväljer allt efter versionerna.
    cmd = [sys.executable, str(RIGG / "natt.py"), "-m", cfg["markorer"]]
    if cfg["usb"]:
        cmd.append("--usb")
    if tests:
        cmd += ["--tester", str(tests)]
    cmd.append(tag)
    if cfg["pytest"]:
        cmd += ["--", *cfg["pytest"]]
    say(f"  {' '.join(cmd[1:])}")
    try:
        rc = subprocess.run(cmd, cwd=RIGG, timeout=NATT_S).returncode
    except subprocess.TimeoutExpired:
        return "failure", True, f"natt.py hängde sig efter {NATT_S // 3600} h", None
    new = sorted(set(RESULTS.glob("natt-*")) - before)
    summary = new[-1] / "sammanfattning.json" if new else None
    if not summary or not summary.exists():
        tail = ""
        if new and (new[-1] / "natt.log").exists():
            lines = (new[-1] / "natt.log").read_text(encoding="utf-8").strip().splitlines()
            tail = lines[-1].split("  ", 1)[-1] if lines else ""
        return "error", False, f"kom inte igång (natt.py {rc}): {tail}"[:200], None
    row = next((r for r in json.loads(summary.read_text(encoding="utf-8"))
                if r["tag"] == tag), None)
    if not row:
        return "error", False, "natt.py körde inte versionen", new[-1]
    if not row["install"].startswith(("ok", "kördes redan")):
        return "failure", True, f"installationen: {row['install']}", new[-1]
    text = f"{row['pytest']} på {row['minuter']} min"
    ok = row["pytest"] in ("godkänd",)
    return ("success" if ok else "failure"), True, text, new[-1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--prova", action="store_true", help="visa vad som skulle hända")
    ap.add_argument("--tagg", default=None, help="prova just den här releasen")
    ap.add_argument("--notis", default=None, metavar="TAGG",
                    help="skicka om notisen för en redan provad release, kör inget")
    ap.add_argument("--bifoga", default=None, metavar="TAGG",
                    help="lägg en redan provad körning på GitHub-releasen, kör inget")
    args = ap.parse_args()

    RESULTS.mkdir(exist_ok=True)
    cfg = settings()
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}

    if args.bifoga:
        tag = args.bifoga
        e = state.get(tag)
        if not e or not e.get("utfall") or e["utfall"] == "hoppad":
            print(f"{tag}: ingen provad körning i {STATE.name}")
            return 1
        natt_dir = max((p for p in RESULTS.glob("natt-2*") if (p / f"{tag}.log").exists()),
                       key=lambda p: p.name, default=None)
        runs = run_dirs(natt_dir, "", tag) if natt_dir else []
        print(f"{tag}: {natt_dir.name if natt_dir else 'ingen natt-mapp'}, "
              f"rapporter: {' '.join(str(r.relative_to(RESULTS)) for r in runs) or 'inga'}")
        if args.prova:
            return 0
        attach(tag, e, natt_dir, runs, previous(state, tag), cfg["ntfy"])
        print(f"{tag}: bifogad")
        return 0

    if args.notis:
        e = state.get(args.notis)
        if not e or e.get("fallna") is None:
            print(f"{args.notis}: ingen provad körning med resultat i {STATE.name}")
            return 1
        prev = max(((t, x) for t, x in state.items() if t != args.notis
                    and x.get("fallna") is not None and x["tid"] < e["tid"]),
                   key=lambda tx: tx[1]["tid"], default=None)
        prev = dict(prev[1], tagg=prev[0]) if prev else None
        title = (f"LövGlöd {args.notis}: "
                 + {"success": "godkänd", "failure": "föll"}.get(e["utfall"], "kom inte igång")
                 + f" ({e['minuter']} min)")
        text = push_text(args.notis, e["text"], e["antal"], e["fallna"], prev)
        print(title + "\n" + text)
        notify(cfg["ntfy"], title, text, e["utfall"] == "success")
        return 0

    # Timern startar inget nytt varv medan ett pågår, men en manuell körning kan.
    lock = open(RESULTS / ".vakt.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("En vakt kör redan.")
        return 0

    def done(t: str) -> bool:
        e = state.get(t, {"forsok": 0})
        return e.get("utfall") in ("success", "failure", "hoppad") or e["forsok"] >= MAX_ATTEMPTS

    # En release per varv, äldst först: missade rc:er tas igen innan den nyaste.
    try:
        tags = [args.tagg] if args.tagg else [t for t in candidates() if not done(t)]
        tag = next((t for t in tags if has_firmware(t)), None)
    except subprocess.CalledProcessError as e:
        say(f"GitHub svarar inte: {e.stderr.strip()[:200]}")
        return 1
    if args.prova:
        print(f"Oprovade: {' '.join(tags) or 'inga'}")
    if not tag:
        if args.prova and tags:
            print("firmware.json saknas än för alla — bygget pågår")
        return 0
    entry = state.get(tag, {"forsok": 0})
    if args.prova:
        print(f"{tag}: skulle provas med testerna från {tag} (vakten från {cfg['gren']}) med -m \"{cfg['markorer']}\""
              f"{' över USB' if cfg['usb'] else ' över OTA'}")
        return 0

    say(f"── {tag} (försök {entry['forsok'] + 1})")
    try:
        update_repo(cfg["gren"])
    except subprocess.CalledProcessError as e:
        say(f"  git pull misslyckades: {e}")
        return 1
    # Testerna från rc-taggen, så att de matchar firmwaren som provas.
    try:
        tests = prepare_tests(tag)
    except subprocess.CalledProcessError as e:
        say(f"  kunde inte checka ut {tag}: {(e.stderr or '').strip()[:200]}")
        return 1
    say(f"  tester från {tag}" if tests else f"  {tag} saknar testriggen — tester från {cfg['gren']}")
    # Den hämtade natt.py kan vara nyare än den här vakten; den körs i en egen process.
    set_status(tag, "pending", "testriggen provar releasen")
    t0 = time.time()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    outcome, tested, text, natt_dir = run_natt(tag, cfg, tests)
    minutes = round((time.time() - t0) / 60)
    say(f"  {outcome}: {text}")
    counts, failed = pytest_summary(natt_dir, tag)

    # Förra provade releasen, att jämföra de fallna testerna med.
    prev = None
    for t, e in state.items():
        if t != tag and e.get("fallna") is not None and e.get("tid", "") < time.strftime("%Y-%m-%d %H:%M"):
            if prev is None or e["tid"] > prev["tid"]:
                prev = dict(e, tagg=t)

    entry["forsok"] += 1
    entry.update(utfall=outcome if tested else None, text=text,
                 tid=time.strftime("%Y-%m-%d %H:%M"), minuter=minutes)
    if counts:
        entry.update(antal=counts, fallna=failed)
    state[tag] = entry
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")

    gave_up = not tested and entry["forsok"] >= MAX_ATTEMPTS
    if tested:
        try:
            attach(tag, entry, natt_dir, run_dirs(natt_dir, stamp, tag), prev, cfg["ntfy"])
            say(f"  rapporten ligger på releasen {tag}")
        except (subprocess.CalledProcessError, OSError) as e:
            say(f"  kunde inte lägga rapporten på releasen: "
                f"{(getattr(e, 'stderr', '') or str(e)).strip()[:200]}")
    if tested or gave_up:
        set_status(tag, "success" if outcome == "success" else
                   "failure" if outcome == "failure" else "error", text)
        notify(cfg["ntfy"], f"LövGlöd {tag}: "
               + {"success": "godkänd", "failure": "föll"}.get(outcome, "kom inte igång")
               + f" ({minutes} min)", push_text(tag, text, counts, failed, prev),
               outcome == "success")
    else:
        set_status(tag, "pending", f"försök {entry['forsok']}: {text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
