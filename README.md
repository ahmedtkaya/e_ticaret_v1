# E-Ticaret Platformu

Modern bir e-ticaret platformu (storefront) + yonetim paneli (admin). FastAPI +
PostgreSQL (Supabase) + SQLAlchemy 2.0 async + Jinja2/Bootstrap, iyzico CheckoutForm
odeme entegrasyonu. Mimari ve kurallar icin **CLAUDE.md** esastir.

## Teknoloji
- FastAPI + Uvicorn, SQLAlchemy 2.0 (async, asyncpg), Alembic
- Pydantic v2, Jinja2 (SSR), Bootstrap 5.3
- JWT (HttpOnly cookie) + bcrypt, Fernet ile iyzico key vault
- iyzico `iyzipay` SDK (CheckoutForm)

## Kurulum

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# ENCRYPTION_KEY uret:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

`.env` icinde `DATABASE_URL`'i Supabase baglanti diziniz ile doldurun
(driver `postgresql+asyncpg`). Detaylar `.env.example` icinde.

## Veritabani (Alembic)

```bash
# Ilk migration'i uret (Supabase Session Pooler / Direct = port 5432 ile):
alembic revision --autogenerate -m "init"
alembic upgrade head
```

> Supabase Transaction Pooler (6543) ile calistirirken `.env`'de
> `DB_USE_PGBOUNCER=true` ve `DB_SSL_REQUIRE=true` yapin. Migration'i 5432 ile calistirin.

## Ilk admin

```bash
python -m app.scripts.create_admin
```

## Calistirma

```bash
uvicorn app.main:app --reload
# Storefront:  http://127.0.0.1:8000/
# Admin panel: http://127.0.0.1:8000/admin
# API docs:    http://127.0.0.1:8000/api/docs (yalnizca dev)
```

## Test

```bash
pytest -q
```

## Klasor yapisi
MVC: Model = `app/models` + `app/schemas`, View = `app/views` + `app/static`,
Controller = `app/controllers` + `app/routes`. Ayrintili agac CLAUDE.md Bolum 3.

## iyzico
API/secret anahtarlari **koda/.env'e yazilmaz**; admin > Ayarlar ekranindan girilir,
Fernet ile sifrelenip `settings` tablosunda saklanir (CLAUDE.md Bolum 7.1). Test icin
`IYZICO_ENV=sandbox` ve resmi iyzico test kartlari kullanilir.
# e_ticaret_v1
# e_ticaret_v1
# e_ticaret_v1
