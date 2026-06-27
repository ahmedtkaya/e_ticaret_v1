"""Istek baglamini hazirlayan middleware.

- Auth cookie'sinden current_user yuklenir -> request.state.current_user
- CSRF cookie yoksa uretilir -> request.state.csrf_token (+ Set-Cookie)
Bu degerler Jinja context processor'lari ile tum template'lere enjekte edilir
(app/core/templating.py).
"""
from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import settings
from app.core.csrf import generate_csrf_token, is_valid_signature
from app.core.security import decode_access_token


class ContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        # Statik dosyalar icin DB/yetki yuku gereksiz.
        if request.url.path.startswith("/static"):
            return await call_next(request)

        request.state.current_user = await self._load_user(request)

        # Magaza sayfalarinda header menusu + site logosu + footer sayfalari
        # (admin/api haric).
        request.state.header_menu = []
        request.state.site_logos = {"header": None, "footer": None}
        request.state.footer_pages = []
        request.state.footer_columns = []
        request.state.announcement = None
        request.state.search_button = {"bg_color": "#0f3d2e", "text_color": "#ffffff"}
        from app.controllers.setting_controller import FOOTER_COLOR_DEFAULTS
        request.state.footer_colors = dict(FOOTER_COLOR_DEFAULTS)
        path = request.url.path
        if not path.startswith(("/admin", "/api")):
            request.state.header_menu = await self._load_menu()
            request.state.site_logos = await self._load_site_logos()
            # footer_pages artik footer.html'de kullanilmiyor (legacy; Site Yonetimi >
            # Footer admin'den yonetilen footer_columns'a tasindi) - ileride kaldirilabilir.
            request.state.footer_pages = await self._load_footer_pages()
            request.state.footer_columns = await self._load_footer_menu()
            request.state.announcement = await self._load_announcement()
            request.state.search_button = await self._load_search_button()
            request.state.footer_colors = await self._load_footer_colors()

        # CSRF token: cookie varsa kullan, yoksa uret ve sonra cookie'ye yaz.
        cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME)
        set_csrf = False
        if not is_valid_signature(cookie_token):
            cookie_token = generate_csrf_token()
            set_csrf = True
        request.state.csrf_token = cookie_token

        response = await call_next(request)

        if set_csrf:
            response.set_cookie(
                settings.CSRF_COOKIE_NAME,
                cookie_token,
                httponly=False,  # JS'nin (fetch) okuyabilmesi icin
                secure=settings.cookie_secure,
                samesite="lax",
                max_age=60 * 60 * 24 * 7,
            )
        return response

    async def _load_user(self, request: Request):
        token = request.cookies.get(settings.AUTH_COOKIE_NAME)
        if not token:
            return None
        payload = decode_access_token(token)
        if not payload:
            return None
        user_id = payload.get("sub")
        if not user_id:
            return None

        # Kendi kisa-omurlu session'i; route'larin get_db'siyle cakismaz.
        from app.core.database import SessionLocal
        from app.models.user import User

        async with SessionLocal() as session:
            user = await session.get(User, int(user_id))
        if user is None or not user.is_active:
            return None
        return user

    async def _load_menu(self):
        # Header menusu artik admin tarafindan elle kurulur (Site Yonetimi > Header),
        # kategorilerden bagimsiz. Iş mantigi menu_controller'da (CLAUDE.md Bolum 3).
        from app.controllers import menu_controller
        from app.core.database import SessionLocal

        async with SessionLocal() as session:
            return await menu_controller.get_public_menu(session)

    async def _load_site_logos(self):
        from app.controllers import setting_controller
        from app.core.database import SessionLocal

        async with SessionLocal() as session:
            return await setting_controller.get_logos(session)

    async def _load_announcement(self):
        from app.controllers import setting_controller
        from app.core.database import SessionLocal

        async with SessionLocal() as session:
            return await setting_controller.get_announcement(session)

    async def _load_search_button(self):
        from app.controllers import setting_controller
        from app.core.database import SessionLocal

        async with SessionLocal() as session:
            return await setting_controller.get_search_button(session)

    async def _load_footer_colors(self):
        from app.controllers import setting_controller
        from app.core.database import SessionLocal

        async with SessionLocal() as session:
            return await setting_controller.get_footer_colors(session)

    async def _load_footer_pages(self):
        from app.controllers import page_controller
        from app.core.database import SessionLocal

        async with SessionLocal() as session:
            return await page_controller.footer_links(session)

    async def _load_footer_menu(self):
        # Footer sutunlari admin tarafindan elle kurulur (Site Yonetimi > Footer).
        # Is mantigi footer_menu_controller'da (CLAUDE.md Bolum 3).
        from app.controllers import footer_menu_controller
        from app.core.database import SessionLocal

        async with SessionLocal() as session:
            return await footer_menu_controller.get_public_footer(session)
