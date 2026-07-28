"""Jinja2Templates kurulumu + tum template'lere ortak baglam.

context_processor'lar her render'da request.state'ten current_user / csrf_token
okuyup template'e enjekte eder (ContextMiddleware tarafindan doldurulur).
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from starlette.requests import Request

from app.controllers.setting_controller import FOOTER_COLOR_DEFAULTS
from app.core.config import settings

VIEWS_DIR = Path(__file__).resolve().parent.parent / "views"


def _common_context(request: Request) -> dict:
    current_user = getattr(request.state, "current_user", None)
    csrf_token = getattr(request.state, "csrf_token", "")

    def csrf_input() -> Markup:
        return Markup(
            f'<input type="hidden" name="csrf_token" value="{csrf_token}">'
        )

    return {
        "current_user": current_user,
        "csrf_token": csrf_token,
        "csrf_input": csrf_input,
        "header_menu": getattr(request.state, "header_menu", []),
        "site_logos": getattr(request.state, "site_logos", {"header": None, "footer": None}),
        "footer_pages": getattr(request.state, "footer_pages", []),
        "footer_columns": getattr(request.state, "footer_columns", []),
        "announcement": getattr(request.state, "announcement", None),
        "search_button": getattr(
            request.state, "search_button", {"bg_color": "#0f3d2e", "text_color": "#ffffff"}
        ),
        "footer_colors": getattr(request.state, "footer_colors", FOOTER_COLOR_DEFAULTS),
        "settings": settings,
        "now": datetime.now,
    }


templates = Jinja2Templates(
    directory=str(VIEWS_DIR),
    context_processors=[_common_context],
)

# Para bicimleme filtresi: 1234.5 -> "1.234,50 TL" (TR)
def format_price(value) -> str:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return "-"
    s = f"{amount:,.2f}"  # 1,234.50
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")  # 1.234,50
    return f"{s} TL"


# Yalnizca urun detay sayfasi icin: "TL" yerine yesil renklenebilir "₺" simgesi.
# Simge bir span'e sarilir, rengi CSS'te .price-now baglamina gore verilir (Bolum 3).
def format_price_lira(value) -> Markup:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return Markup("-")
    s = f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")  # 1.234,50
    return Markup(f'{s} <span class="lira">₺</span>')


# Admin'den girilen JSON-LD'yi <script> icine guvenle gomer (Bolum 7.3):
# metin JSON olarak parse edilir, tekrar serilestirilirken '<', '>' ve '&'
# unicode kacisiyla yazilir -> icerige </script> gomulup XSS yapilamaz.
# Gecersiz JSON hicbir sey basmaz (form kaydinda da zaten reddedilir).
def jsonld(value) -> Markup:
    if not value:
        return Markup("")
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return Markup("")
    dumped = json.dumps(parsed, ensure_ascii=False)
    dumped = dumped.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return Markup(dumped)


templates.env.filters["price"] = format_price
templates.env.filters["price_lira"] = format_price_lira
templates.env.filters["jsonld"] = jsonld
