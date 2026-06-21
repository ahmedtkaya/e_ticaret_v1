"""Ozel hata siniflari + FastAPI exception handler'lari.

Hata mesajlarinda stack trace / ic bilgi sizdirilmaz (CLAUDE.md Bolum 7.3).
HTML istekleri kullaniciya nazik bir sayfa gorur; JSON istekleri JSON doner.
"""
from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    """Uygulama is mantigi hatasi (kullaniciya gosterilebilir TR mesaj)."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class NotFoundError(AppError):
    def __init__(self, message: str = "Kayit bulunamadi."):
        super().__init__(message, status.HTTP_404_NOT_FOUND)


class AuthError(AppError):
    def __init__(self, message: str = "Giris yapmaniz gerekiyor."):
        super().__init__(message, status.HTTP_401_UNAUTHORIZED)


class PermissionError_(AppError):
    def __init__(self, message: str = "Bu islem icin yetkiniz yok."):
        super().__init__(message, status.HTTP_403_FORBIDDEN)


def _wants_json(request: Request) -> bool:
    accept = request.headers.get("accept", "")
    return "application/json" in accept or request.url.path.startswith("/api")


def register_exception_handlers(app: FastAPI, templates) -> None:
    """main.py bunu cagirir; Jinja2Templates ornegini gecer."""

    def _render_error(request: Request, status_code: int, message: str):
        if _wants_json(request):
            return JSONResponse({"detail": message}, status_code=status_code)
        return templates.TemplateResponse(
            request,
            "shop/error.html",
            {"status_code": status_code, "message": message},
            status_code=status_code,
        )

    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        # Auth hatasinda HTML kullaniciyi girise yonlendir.
        if exc.status_code == status.HTTP_401_UNAUTHORIZED and not _wants_json(request):
            path = request.url.path
            is_admin_area = path == "/admin" or path.startswith("/admin/")
            login_url = "/admin_login" if is_admin_area else "/giris"
            return RedirectResponse(url=login_url, status_code=status.HTTP_303_SEE_OTHER)
        return _render_error(request, exc.status_code, exc.message)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        message = exc.detail if isinstance(exc.detail, str) else "Bir hata olustu."
        return _render_error(request, exc.status_code, message)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        return _render_error(
            request,
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Gonderilen bilgiler gecersiz. Lutfen kontrol edin.",
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):  # pragma: no cover
        # Ic bilgi sizdirma yok; detay loglara (stdout) gider, kullaniciya genel mesaj.
        return _render_error(
            request,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Beklenmeyen bir hata olustu. Lutfen daha sonra tekrar deneyin.",
        )
