"""Turkiye il/ilce verisi + serbest metin il adi cozumleme.

Veri kaynagi `app/data/tr_locations.json`; TurkiyeAPI v2'den tek seferlik
cekilir (`python -m app.scripts.fetch_tr_locations`). Runtime'da dis servise
baglanilmaz — checkout kritik yoldur.

KOORDINAT KAPSAMI: TurkiyeAPI v2'de koordinat yalnizca IL seviyesindedir;
ilce kayitlarinda koordinat alani yoktur. Bu yuzden bir siparisin konumu
secilen ilin merkez koordinatidir, ilcenin degil.

Iki farkli kullanim var:
  * `resolve_location(il, ilce)` — checkout'ta dropdown'dan gelen degeri
    dogrular ve kanonik ad + koordinat dondurur (sunucu tarafi dogrulama;
    POST forge edilebilir).
  * `resolve_city(serbest_metin)` — dropdown'dan ONCE olusturulmus eski
    siparislerin serbest metin `city` alanini haritada gosterebilmek icin.
"""
from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "tr_locations.json"


@dataclass(frozen=True)
class Province:
    id: int
    name: str
    lat: float
    lng: float
    districts: tuple[str, ...]


def _load() -> tuple[Province, ...]:
    raw = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
    return tuple(
        Province(
            id=p["id"],
            name=p["name"],
            lat=float(p["lat"]),
            lng=float(p["lng"]),
            districts=tuple(p["districts"]),
        )
        for p in raw["provinces"]
    )


PROVINCES: tuple[Province, ...] = _load()

# Turkce harfleri ASCII karsiligina indirger. lower()'dan ONCE uygulanir:
# Python'da "İ".lower() birlesik nokta ureten "i̇" verir, "I".lower() ise
# Turkce'de yanlis olan "i" verir.
_TR_TRANS = str.maketrans(
    {
        "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "I": "i", "İ": "i",
        "ö": "o", "Ö": "o", "ş": "s", "Ş": "s", "ü": "u", "Ü": "u",
        "â": "a", "Â": "a", "î": "i", "Î": "i", "û": "u", "Û": "u",
    }
)


def normalize(raw: str | None) -> str:
    """Serbest metni karsilastirilabilir anahtara cevirir ("K. Maraş" -> "kmaras")."""
    s = (raw or "").translate(_TR_TRANS).lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return "".join(ch for ch in s if ch.isalnum())


_BY_KEY: dict[str, Province] = {normalize(p.name): p for p in PROVINCES}

# Dropdown ONCESI siparislerde kullanicilarin elle yazdigi kisaltma/eski adlar.
_ALIASES: dict[str, str] = {
    "afyon": "Afyonkarahisar",
    "maras": "Kahramanmaraş",
    "kmaras": "Kahramanmaraş",
    "urfa": "Şanlıurfa",
    "antep": "Gaziantep",
    "gantep": "Gaziantep",
    "icel": "Mersin",
    "izmit": "Kocaeli",
    "adapazari": "Sakarya",
    "istanbulanadolu": "İstanbul",
    "istanbulavrupa": "İstanbul",
}
for _alias, _target in _ALIASES.items():
    _BY_KEY.setdefault(_alias, _BY_KEY[normalize(_target)])


def find_province(name: str | None) -> Province | None:
    """Il adini kanonik Province kaydina cevirir (yazim varyantlarina toleransli)."""
    return _BY_KEY.get(normalize(name))


@lru_cache(maxsize=128)
def _district_index(province_id: int) -> dict[str, str]:
    province = next(p for p in PROVINCES if p.id == province_id)
    return {normalize(d): d for d in province.districts}


def find_district(province: Province, name: str | None) -> str | None:
    """Ilce adini ilgili ilin kanonik ilce adina cevirir; ile ait degilse None."""
    return _district_index(province.id).get(normalize(name))


def resolve_location(city: str | None, district: str | None) -> dict | None:
    """Checkout dogrulamasi: (il, ilce) ciftini kanonik ad + koordinata cevirir.

    Ilce ilgili ile ait degilse None doner — dropdown istemci tarafinda, POST
    forge edilebilir.
    """
    province = find_province(city)
    if province is None:
        return None
    district_name = find_district(province, district)
    if district_name is None:
        return None
    return {
        "city": province.name,
        "district": district_name,
        "latitude": province.lat,
        "longitude": province.lng,
    }


def resolve_city(raw: str | None) -> tuple[str, float, float] | None:
    """Serbest metin il adini (kanonik ad, enlem, boylam) olarak cozer.

    Yalnizca il/ilce dropdown'i eklenmeden ONCE olusmus, koordinati saklanmayan
    siparisler icin. Once tum metin birlestirilip aranir ("Kahraman Maraş"),
    bulunamazsa kelimeler tek tek denenir ("İzmir / Karşıyaka" -> İzmir).
    Kelime aramasi bilerek TAM eslesmedir; prefix eslesmesi "Karşıyaka"yi
    "Kars" sanardi.
    """
    if not raw:
        return None
    province = _BY_KEY.get(normalize(raw))
    if province is None:
        for token in raw.replace("/", " ").replace("-", " ").split():
            province = _BY_KEY.get(normalize(token))
            if province is not None:
                break
    if province is None:
        return None
    return province.name, province.lat, province.lng


def districts_by_province() -> dict[str, list[str]]:
    """Checkout dropdown'lari icin {il adi: [ilce, ...]}.

    Ekleme sirasi il plaka kodu sirasidir; sablon hem il <option>'larini bu
    dict'in anahtarlarindan uretir hem de ayni veriyi JS'e gomer.
    """
    return {p.name: list(p.districts) for p in PROVINCES}
