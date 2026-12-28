"""Portalen: lampans webbsidor som en webbläsare ser dem.

test_smoke.py kollar bara att / och /debug svarar 200. Här hämtas varje sida
hel, allt den länkar till (stilmall, logga, ikon) och inställningsformulären
skickas tillbaka oförändrade — det en användare gör när hen trycker Spara.

Setup-portalen (AP-läget) täcks inte: den kräver att riggen kopplar upp sig
mot lampans eget nät, och då tappar den kontakten med lampan i övrigt.
"""

from __future__ import annotations

import time
from urllib.parse import urlencode

import pytest

from rigg.webb import Page, unpack

pytestmark = [pytest.mark.smoke, pytest.mark.portal]

# Sidorna i stationsläget. /setup hör bara hemma i AP-läget.
PAGES = ["/", "/ljus", "/strip", "/debug"]

TYPES = {".css": "text/css", ".svg": "image/svg+xml", ".js": "javascript"}


def _version(v: str) -> str:
    return v.strip().lstrip("v")


@pytest.fixture(scope="module")
def pages(web) -> dict[str, tuple[dict, str, int]]:
    """Sidan → (svarshuvuden, html, byte över nätet)."""
    out = {}
    for path in PAGES:
        code, headers, body = web.fetch(path)
        assert code == 200, f"{path} svarade {code}"
        out[path] = (headers, unpack(headers, body).decode("utf-8", "replace"), len(body))
    return out


@pytest.mark.parametrize("path", PAGES)
def test_sidan_ar_hel(pages, path):
    """Hela sidan kom fram: en sida som byggs i en String och tar slut på
    minne, eller ett svar som kapas, slutar mitt i."""
    headers, html, _ = pages[path]
    assert headers.get("content-type", "").startswith("text/html"), headers.get("content-type")
    assert html.rstrip().endswith("</html>"), f"{path} tar slut mitt i: …{html[-80:]!r}"
    assert "LövGlöd" in html, f"{path} saknar sidhuvudet"
    p = Page(html)
    assert p.inline_style or any(r.split("?")[0].endswith(".css") for r in p.resources), \
        f"{path} har ingen stilmall"


def test_allt_sidorna_lankar_till_laddas(web, pages, note, metric):
    """Varje stilmall, bild och skript som sidorna pekar på svarar, med rätt
    typ och ett innehåll som går att packa upp."""
    wanted = sorted({r for _, html, _ in pages.values() for r in Page(html).resources
                     if r.startswith("/")})
    assert wanted, "sidorna länkar inte till något alls"
    sent = 0
    for url in wanted:
        code, headers, body = web.fetch(url)
        assert code == 200, f"{url} svarade {code}"
        ext = "." + url.split("?")[0].rsplit(".", 1)[-1]
        want = TYPES.get(ext)
        if want:
            assert want in headers.get("content-type", ""), f"{url}: {headers.get('content-type')}"
        try:
            data = unpack(headers, body)
        except (OSError, EOFError) as e:
            pytest.fail(f"{url} säger gzip men går inte att packa upp: {e}")
        assert data.strip(), f"{url} är tomt"
        if ext == ".svg":
            assert b"<svg" in data[:400] and data.rstrip().endswith(b"</svg>"), f"{url} är ingen hel SVG"
        if ext == ".css":
            assert data.count(b"{") == data.count(b"}") > 0, f"{url} är ingen hel stilmall"
        sent += len(body)
    note(f"{len(wanted)} resurser, {sent} B över nätet: {', '.join(wanted)}")
    # Det en webbläsare hämtar första gången den öppnar statussidan.
    first = pages["/"][2] + sum(len(web.fetch(r)[2]) for r in Page(pages["/"][1]).resources
                                if r.startswith("/"))
    metric("nat.portal_byte", first)


def test_stilmallen_byts_med_firmwaren(web, lamp, pages):
    """Stilmallen cachas en vecka, så adressen måste bära versionen —
    annars ser en uppdaterad lampa ut som förra versionen."""
    css = [r for r in Page(pages["/"][1]).resources if r.split("?")[0].endswith(".css")]
    if not css:
        pytest.skip("stilmallen ligger i sidan (firmware före 1.9.1)")
    s = lamp.try_cmd("status") if lamp.has_protocol() else None
    fw = s["fw"] if s else web.page_info()["fw"]
    assert any("?" in r and _version(r.split("?", 1)[1]) == _version(fw) for r in css), \
        f"stilmallen {css} bär inte versionen {fw}"


def test_fel_adresser_svarar_404(web):
    for path in ("/finns-inte", "/setup", "/save"):
        code, _ = web.get(path)
        assert code == 404, f"{path} svarade {code} i stationsläget"


def test_installningarna_tur_och_retur(web, lamp, note):
    """Skicka inställningsformulären precis som sidan fyller i dem. Inget ska
    ändras: varje fält ska läsas tillbaka till det värde det visades med."""
    def snapshot():
        _, html = web.get("/")
        forms = Page(html).form("/settings")
        assert forms, "statussidan har inget inställningsformulär"
        return forms

    before = snapshot()
    nvs_before = lamp.try_cmd("settings") if lamp.has_protocol() else None
    for f in before:
        assert f["method"] == "POST"
        # Som webbläsaren skickar formuläret: med lampans egen Origin.
        code, _ = web.call("/settings", urlencode(f["fields"]).encode(),
                           "application/x-www-form-urlencoded",
                           headers={"Origin": web.base, "Referer": web.base + "/"})
        assert code == 303, f"/settings svarade {code}"
        time.sleep(0.5)
    after = snapshot()
    for b, a in zip(before, after):
        diff = sorted(set(b["fields"]) ^ set(a["fields"]))
        assert not diff, f"formuläret ändrade sig när det skickades oförändrat: {diff}"
    if nvs_before is not None:
        nvs_after = lamp.try_cmd("settings")
        changed = {k: (nvs_before[k], nvs_after.get(k)) for k in nvs_before
                   if nvs_after and nvs_before[k] != nvs_after.get(k)}
        assert not changed, f"inställningarna ändrades: {changed}"
    note(f"{len(before)} formulär, {sum(len(f['fields']) for f in before)} fält tillbaka oförändrade")


def test_annan_webbplats_kan_inte_styra_lampan(web, lamp, note):
    """CSRF och DNS-rebinding: ett dolt formulär på mallory.example postar ny
    uppdateringskälla. Lampan ska svara 403 och inget ska ändras.

    Bara /settings prövas, och formulären skickas tillbaka om lampan släppte
    igenom något, så att en lampa utan skyddet (äldre firmware) inte lämnas
    med Mallorys källa. /update, /testrigg och /forget går genom samma kontroll
    (test_portalskydd.py) men skulle starta en uppdatering, byta loggkanal
    eller tappa WiFi om de gick igenom."""
    _, html = web.get("/")
    forms = Page(html).form("/settings")
    assert forms, "statussidan har inget inställningsformulär"
    nvs_before = lamp.try_cmd("settings") if lamp.has_protocol() else None
    form = "application/x-www-form-urlencoded"
    evil = urlencode({"bright": "1", "otasrc": "https://mallory.example/m.json"}).encode()
    attempts = [
        {"Origin": "https://mallory.example"},
        {"Origin": "null"},
        {"Referer": "https://mallory.example/m.html"},
        {"Host": "mallory.example"},
    ]
    let_through = []
    try:
        for hdrs in attempts:
            code, _ = web.call("/settings", evil, form, headers=hdrs)
            if code != 403:
                let_through.append(f"/settings med {hdrs} svarade {code}")
    finally:
        if let_through:
            own = {"Origin": web.base, "Referer": web.base + "/"}
            for f in forms:
                web.call("/settings", urlencode(f["fields"]).encode(), form, headers=own)
    assert not let_through, "; ".join(let_through)

    # DNS-rebinding läser också: sidorna ska inte visas under en annan domän.
    for path in ("/", "/debug"):
        code, _ = web.call(path, headers={"Host": "mallory.example"})
        assert code == 403, f"GET {path} under mallory.example svarade {code}"
    # WiFi byts bara i setup-portalen. Utan ssid: en lampa utan skyddet svarar
    # 400 i stället för att byta nät.
    code, _ = web.call("/save", b"pass=x", form)
    assert code == 404, f"/save svarade {code} i stationsläget"
    if nvs_before is not None:
        nvs_after = lamp.try_cmd("settings")
        changed = {k: (nvs_before[k], nvs_after.get(k)) for k in nvs_before
                   if nvs_after and nvs_before[k] != nvs_after.get(k)}
        assert not changed, f"inställningarna ändrades: {changed}"
    note(f"{len(attempts)} POST från annan webbplats avvisade")
