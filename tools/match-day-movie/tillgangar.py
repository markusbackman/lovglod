"""
Hämtar möbler, växter och ytor från Poly Haven (CC0, polyhaven.com) till
tillgangar/, som inte checkas in. Kvällsfilmen (kvall.py) bygger den
fotorealistiska lägenheten med dem; resten — lampan, fansakerna, tv:n,
huset — är fortfarande byggt i kod.

    python3 tools/match-day-movie/tillgangar.py

Modellerna hämtas som glTF i 2k, ytorna som bilder i 2k. Det som redan
finns hämtas inte igen.
"""

import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HAR = Path(__file__).resolve().parent
UT = HAR / "tillgangar"
API = "https://api.polyhaven.com/files/"
UA = {"User-Agent": "lovglod-film-bygge"}

MODELLER = [
    "sofa_02", "sofa_03", "Sofa_01", "throw_pillows_01", "ArmChair_01", "mid_century_lounge_chair",
    "Ottoman_01", "modern_coffee_table_01", "coffee_table_round_01", "side_table_01",
    "modern_wooden_cabinet", "wooden_display_shelves_01", "steel_frame_shelves_03",
    "potted_plant_01", "potted_plant_02", "potted_plant_04", "pachira_aquatica_01",
    "calathea_orbifolia_01", "anthurium_botany_01",
    "book_encyclopedia_set_01", "decorative_book_set_01",
    "hanging_picture_frame_01", "hanging_picture_frame_02", "hanging_picture_frame_03",
    "standing_picture_frame_01", "standing_picture_frame_02",
    "gamepad", "gaming_console", "desk_lamp_arm_01", "modern_ceiling_lamp_01",
    "ceramic_vase_01", "ceramic_vase_03", "wicker_basket_02", "wine_bottles_01", "tea_set_01",
    "wooden_candlestick", "brass_candleholders", "wooden_bowl_01", "postcard_set_01",
    "fir_sapling_medium", "Lantern_01",
]
YTOR = [
    "laminate_floor_02", "wood_floor", "herringbone_parquet", "plastered_wall", "white_plaster_02",
    "wool_boucle", "rough_linen", "knitted_fleece", "curly_teddy_natural", "dirty_carpet",
    "poly_wool_herringbone", "oak_veneer_01", "fine_grained_wood",
]
KARTOR = ("Diffuse", "nor_gl", "Rough", "arm", "Displacement")


def hamta(url, fil):
    fil = Path(fil)
    if fil.exists() and fil.stat().st_size > 0:
        return
    fil.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    tmp = fil.with_suffix(fil.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.rename(fil)


def info(namn):
    req = urllib.request.Request(API + namn, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def jobb_modell(namn):
    i = info(namn)
    if "gltf" not in i:
        print("[tillgangar] ingen gltf:", namn)
        return []
    d = i["gltf"]["2k"]["gltf"]
    mapp = UT / "modeller" / namn
    ut = [(d["url"], mapp / Path(d["url"]).name)]
    for rel, f in d.get("include", {}).items():
        ut.append((f["url"], mapp / rel))
    return ut


def jobb_yta(namn):
    d = info(namn)
    ut = []
    for k in KARTOR:
        if k in d and "2k" in d[k]:
            f = d[k]["2k"].get("jpg") or d[k]["2k"].get("png")
            ut.append((f["url"], UT / "ytor" / namn / Path(f["url"]).name))
    return ut


def main():
    namn = sys.argv[1:]
    with ThreadPoolExecutor(8) as ex:
        listor = list(ex.map(jobb_modell, [n for n in MODELLER if not namn or n in namn]))
        listor += list(ex.map(jobb_yta, [n for n in YTOR if not namn or n in namn]))
        alla = [j for lst in listor for j in lst]
        list(ex.map(lambda j: hamta(*j), alla))
    print(f"{len(alla)} filer i {UT}")


if __name__ == "__main__":
    main()
