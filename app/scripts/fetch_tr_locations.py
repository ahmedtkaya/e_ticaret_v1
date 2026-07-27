"""TurkiyeAPI'den il + ilce verisini cekip `app/data/tr_locations.json`e yazar.

    python -m app.scripts.fetch_tr_locations

Neden runtime'da degil de tek seferlik?
Checkout kritik yol; her sayfa acilisinda ucuncu parti API'ye baglanmak hem
gecikme ekler hem de API duserse siparis alinamamasina yol acar. Veri yilda
birkac kez degisir (ilce kurulmasi/isim degisikligi), bu yuzden repoya sabit
JSON olarak gomulur ve gerektiginde bu script yeniden calistirilir.

Kaynak: https://docs.turkiyeapi.dev/tr/v2/guide/
NOT: v2'de koordinat YALNIZCA il seviyesinde vardir (`coordinates`); ilce
kayitlarinda koordinat alani yoktur (`?fields=coordinates` -> INVALID_FIELDS).
Bu yuzden siparis konumu il merkezine sabitlenir.
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx

BASE_URL = "https://api.turkiyeapi.dev/v2"
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "tr_locations.json"
TIMEOUT = httpx.Timeout(30.0)


def fetch() -> dict:
    with httpx.Client(timeout=TIMEOUT, headers={"Accept": "application/json"}) as client:
        pr = client.get(f"{BASE_URL}/provinces", params={"limit": 100})
        pr.raise_for_status()
        provinces_raw = pr.json()["data"]

        dr = client.get(f"{BASE_URL}/districts", params={"limit": 1000})
        dr.raise_for_status()
        districts_payload = dr.json()
        districts_raw = districts_payload["data"]
        meta = districts_payload.get("meta", {})

    if meta.get("total") != len(districts_raw):
        raise SystemExit(
            f"Ilce sayisi eksik: {len(districts_raw)}/{meta.get('total')} — limit'i artir."
        )

    by_province: dict[int, list[str]] = {}
    for d in districts_raw:
        by_province.setdefault(d["provinceId"], []).append(d["name"])

    provinces = []
    for p in sorted(provinces_raw, key=lambda x: x["id"]):
        coords = p.get("coordinates") or {}
        lat, lng = coords.get("latitude"), coords.get("longitude")
        if lat is None or lng is None:
            raise SystemExit(f"{p['name']} icin koordinat yok — veri seti beklenenden farkli.")
        provinces.append(
            {
                "id": p["id"],
                "name": p["name"],
                "lat": round(float(lat), 6),
                "lng": round(float(lng), 6),
                # Turkce alfabetik siralama locale'e bagli; sunucuda tutarli
                # olmasi icin burada sabitlenir.
                "districts": sorted(by_province.get(p["id"], []), key=_tr_sort_key),
            }
        )

    if len(provinces) != 81:
        raise SystemExit(f"81 il bekleniyordu, {len(provinces)} geldi.")

    return {
        "source": "https://api.turkiyeapi.dev/v2",
        "datasetVersion": meta.get("datasetVersion"),
        "lastUpdated": meta.get("lastUpdated"),
        "provinces": provinces,
    }


_TR_ALPHABET = "aAbBcCçÇdDeEfFgGğĞhHıIiİjJkKlLmMnNoOöÖpPrRsSşŞtTuUüÜvVyYzZ"
_TR_ORDER = {ch: i for i, ch in enumerate(_TR_ALPHABET)}


def _tr_sort_key(value: str) -> list[int]:
    """Turkce alfabe sirasi (ç>c, ı<i, ö>o, ş>s, ü>u)."""
    return [_TR_ORDER.get(ch, 999) for ch in value]


def main() -> None:
    data = fetch()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    total_districts = sum(len(p["districts"]) for p in data["provinces"])
    size_kb = OUTPUT.stat().st_size / 1024
    print(
        f"{OUTPUT.relative_to(Path.cwd()) if OUTPUT.is_relative_to(Path.cwd()) else OUTPUT}: "
        f"{len(data['provinces'])} il, {total_districts} ilce, {size_kb:.0f} KB "
        f"(veri seti {data['datasetVersion']}, {data['lastUpdated']})"
    )


if __name__ == "__main__":
    main()
