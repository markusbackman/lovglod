# Portalens filer

Statussidans och setup-portalens statiska filer. `tools/web_assets.py` packar
dem med gzip vid varje `pio run` och lägger dem i firmwaren som
`gen/web_assets.h`; lampan skickar dem packade (`Content-Encoding: gzip`).

| Fil         | Serveras som          | Vad                                              |
|-------------|-----------------------|--------------------------------------------------|
| `style.css` | `/style.css?<version>`| stilmallen för alla sidor                        |
| `logo.svg`  | `/logo.svg`           | ordmärket för den mörkgröna listen högst upp     |
| `icon.svg`  | `/icon.svg`           | kvadratmärket, för `<link rel=icon>`             |

**Stilmallen** följer IF Björklövens formspråk (bjorkloven-design):
skogsgrönt som yta och handling, guld bara som accent, rött enbart för LIVE,
raka hörn överallt. Antonio och Barlow bäddas inte in — portalen har inget
internet och typsnitten väger mer än sidorna — så rubrikerna faller tillbaka
på systemets smala sans-serif. Versionen i adressen gör att en uppdaterad
lampa inte visar sidorna med förra versionens cachade stilmall.

**Logotypen** är LövGlöds egen: ordmärket (Löv i vitt, Glöd i guld,
guldstapel under) och kvadratmärket. Texten är konturer, så portalen behöver
inget typsnitt. IF Björklövens klubbmärke satt här förut. Det tillhör
klubben, och lampan bär det redan i plasten; portalen använder produktens
eget märke.

`tools/render/portal.mjs` läser filerna härifrån när den renderar
portalbilderna till sajten.
