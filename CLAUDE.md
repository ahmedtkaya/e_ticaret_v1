# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> Kod içindeki yorumlar bu dosyadaki **"Bölüm N"** başlıklarına atıf yapar. Yeni
> bir kural eklerken ilgili bölümü güncel tut; numaralandırmayı bozma.

## 1. Proje özeti

Storefront + admin panelli e-ticaret platformu. **FastAPI + SQLAlchemy 2.0 (async,
asyncpg) + Jinja2 SSR + Bootstrap**, ödeme için **iyzico CheckoutForm**. Veritabanı
**Supabase Postgres** (bağlantı dizesini kullanıcı `.env`'e girer). Tüm arayüz ve
domain dili **Türkçe** — route path'leri, kullanıcı mesajları, kod yorumları Türkçe;
buna uy.

## 2. Komutlar

Python **3.11** zorunlu (venv `.venv` içinde).

```bash
source .venv/bin/activate                      # her oturumda önce bunu çalıştır
pip install -r requirements.txt

# Çalıştırma (storefront /, admin /admin, API docs /api/docs sadece dev)
uvicorn app.main:app --reload

# Testler (in-memory SQLite, DB gerekmez)
pytest -q
pytest tests/test_payment.py -q                # tek dosya
pytest tests/test_discount.py::test_adi -q     # tek test

# Migration (DATABASE_URL'i 5432 / Session Pooler ile çalıştır — bkz. Bölüm 4)
alembic revision --autogenerate -m "aciklama"
alembic upgrade head

# İlk admin kullanıcı + (gerekirse) tabloları koddan oluştur
python -m app.scripts.create_admin
python -m app.scripts.init_db

# İl/ilçe veri setini tazele (TurkiyeAPI → app/data/tr_locations.json)
# Sadece veri değiştiğinde çalıştır; runtime'da API'ye gidilmez (bkz. Bölüm 8)
python -m app.scripts.fetch_tr_locations

# Fernet ENCRYPTION_KEY üret (.env için)
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Lint/format aracı yapılandırılmamış. Bu repo **git deposu değildir**.

## 3. Mimari — katmanlar ve istek akışı

Katı **MVC + ince router** ayrımı. İş mantığı **controller**'larda; router'lar yalnızca
HTTP↔controller köprüsüdür (form/Depends al, controller çağır, template/redirect dön).

```
HTTP → app/routes/{shop,admin}/*  (ince router, Depends, CSRF)
      → app/controllers/*          (TÜM iş mantığı, async, AsyncSession alır)
      → app/repositories/* + app/models/*  (sorgu / ORM)
      → app/schemas/*              (Pydantic v2 giriş/çıkış doğrulama)
      → app/views/* + templating   (Jinja2 SSR)
```

- **`app/main.py`** — `create_app()` factory: middleware sırası (slowapi →
  `ContextMiddleware`), static mount, exception handler'lar, router include.
- **`app/routes/__init__.py`** — tüm router'ları bağlar. Shop router'ları kök altında;
  admin router'larının **tamamı** `/admin` prefix'i + `Depends(require_admin)` ile
  router seviyesinde korunur (her endpoint'te tek tek değil).
- **`ContextMiddleware`** (`app/core/middleware.py`) — her istekte auth cookie'sinden
  `current_user`'ı, menü kategorilerini ve site logolarını `request.state`'e yükler,
  CSRF cookie'sini yoksa üretir. Bu state, `templating.py`'deki context_processor ile
  **tüm template'lere otomatik** enjekte edilir (`current_user`, `csrf_token`,
  `csrf_input()`, `menu_categories`, `site_logos`, `price` filtresi).
- **Dependency'ler** (`app/core/deps.py`) — `get_optional_user`/`get_current_user`
  middleware'in yüklediği `request.state.current_user`'ı **okur, ekstra DB sorgusu
  yapmaz**. Yetki kapıları: `require_admin`, `require_customer`.

### Yeni özellik eklerken kalıp
Route ekle → iş mantığını **controller**'a yaz (route'a değil) → mutasyon yapan
form POST endpoint'lerine `Depends(verify_csrf)` ekle → yeni model eklediysen
`app/models/__init__.py`'ye **import et** (Alembic autogenerate ve relationship
çözümü için şart) → migration üret.

## 4. Veritabanı (async SQLAlchemy + Supabase)

- Tek async engine + `SessionLocal` (`app/core/database.py`). Route'lar
  `Depends(get_db)` ile istek başına bir session alır; middleware kendi kısa ömürlü
  session'ını kullanır (route'unkiyle çakışmaz).
- **Supabase pooler tuzakları** (`build_connect_args`): Transaction Pooler (6543)
  kullanılıyorsa `DB_USE_PGBOUNCER=true` → asyncpg prepared statement cache'i
  kapatılır (yoksa "prepared statement already exists"). SSL için `DB_SSL_REQUIRE`/
  `DB_SSL_VERIFY` (`certifi` CA). **Migration'ları 5432 / Session Pooler ile çalıştır**,
  uygulama runtime'ı 6543 ile.
- **Base/mixin'ler** (`app/models/base.py`): tüm tablolarda `TimestampMixin`
  (`created_at`/`updated_at`). `JSONType` = Postgres'te JSONB, testte SQLite'ta JSON.
  Modeller **taşınabilir tiplerle** yazılır → testler Postgres'siz in-memory SQLite'ta
  koşar (`tests/conftest.py` `Base.metadata.create_all`). Yeni kolonda Postgres'e özel
  tip kullanırken bu kuralı bozma.
- Para alanları her yerde **`Numeric(12,2)` / `Decimal`** — float kullanma.

## 5. Ödeme — iyzico CheckoutForm (`payment_controller.py` + `integrations/iyzico.py`)

Akış: `build_draft` (sipariş taslağı, DB'ye **yazılmaz**) → `start_checkout`
(CF initialize + `Payment(initialized)` kaydı) → kullanıcı iyzico formunu doldurur
→ `handle_result` (token ile retrieve + finalize) → **sipariş burada oluşur**.

- **5.1 sipariş ne zaman oluşur** — **Ödeme onaylanmadan `orders` tablosuna kayıt
  yazılmaz.** Checkout'ta yalnızca `order_controller.build_draft` ile bir JSON
  snapshot (sipariş no, kalemler, adres, tutarlar, kupon) üretilir ve
  `payments.draft` içinde bekler; `payments.order_id` bu aşamada **NULL**'dur.
  iyzico `paymentStatus == "SUCCESS"` dönünce `finalize` →
  `order_controller.create_paid_order` siparişi doğrudan `paid` durumunda oluşturur;
  stok düşümü, kupon sayacı ve sepetin `converted` olması da o anda yapılır.
  Başarısız ödemede sipariş yoktur, yalnızca `Payment(failure)` kalır. Siparişe
  dönüşmemiş eski denemeler `payment_controller.purge_abandoned_drafts` ile
  temizlenir (`orders`'taki eski `pending` satırlar için `purge_stale_pending`
  geriye dönük olarak durur). Taslak kalemlerinin `ref` alanı iyzico
  `basketItem.id`'sidir; iade kırılımları (5.6) bu ref üzerinden eşlenir.
- **5.2 base_url** — `IYZICO_ENV`'e göre varsayılan; admin `iyzico_base_url` ayarı
  varsa onu ezer.
- **5.3 KRİTİK tutar kuralı** — `price == paidPrice == Σ basketItems.price`. Sepet/kupon
  indirimi kalem fiyatlarına oransal yansıtılır, yuvarlama farkı son kaleme yazılır
  (`_build_basket_items`). Bu eşitlik bozulursa iyzico isteği reddeder.
- **5.5 webhook** — yalnızca **X-IYZ-SIGNATURE-V3** kabul edilir (HMAC-SHA256, hex
  lowercase). V2/eski imza reddedilir.
- **5.6 iade** — kırılım bazında (`iyzico_payment_transaction_id`). Bu ID `order_items`'ta
  **zorunlu saklanır** (`finalize` içinde `itemTransactions`'tan map'lenir); iade ve
  stok geri yükleme buna bağlı.
- **İdempotency** — callback + webhook iki kez gelebilir; `finalize`/`handle_result`
  zaten `success` (veya `payment.order_id` dolu) ise mevcut siparişi döner, ikinci
  kez sipariş açmaz/stok düşmez. Yarış durumunda `orders.order_number` unique
  kısıtı son emniyettir (`IntegrityError` → var olan sipariş kullanılır).

## 6. İş kuralları ve konvansiyonlar

- **6.3 soft delete** — ürün/kategori gibi varlıklar `SoftDeleteMixin.is_active=False`
  ile pasifleştirilir, hard delete edilmez.
- **6.5 / Bölüm 13 indirim motoru** (`discount_controller.calculate`) — sepet
  tutarları için **tek doğruluk kaynağı**. Sıra: (1) ürün/kategori indirimi → kalem net
  fiyatı, (2) ara toplam, (3) sepet/kupon indirimi (eşik/tavan/kullanım limiti),
  (4) ödemede kalemlere yansıtma. Tüm para `Decimal`, sonuçlar `q()` ile 0.01'e
  quantize. `cart_items.unit_price` yalnızca ekleme anındaki snapshot'tır; **gösterilen
  tutar her zaman `calculate` ile canlı hesaplanır**, snapshot'tan değil.
- **Sepet** — misafir imzasız uuid session cookie ile, üye `user_id` ile takip edilir;
  girişte `merge_guest_into_user` ile birleşir. Kupon kodu ayrı cookie'de, sepet/
  checkout'ta canlı doğrulanır.
- **6.6 ürün SEO** — `products` tablosundaki `seo_title`, `seo_description`,
  `seo_keywords`, `canonical_url`, `structured_data` alanları admin > ürün
  formundaki "SEO Ayarları" kartından girilir; **hepsi opsiyoneldir**. Boş
  bırakılanlarda mağaza `Product.meta_title` / `meta_description` ile ürün
  adı/açıklamasından türetilen varsayılanı kullanır, canonical ise ürünün kendi
  adresidir. `structured_data` (JSON-LD) şema katmanında geçerli JSON olarak
  doğrulanır ve `jsonld` Jinja filtresiyle `<`/`>`/`&` kaçışlanarak `<script
  type="application/ld+json">` içine gömülür — ham `| safe` ile basma.

## 7. Güvenlik

- **7.1 key vault** — iyzico `api_key`/`secret_key` **koda/.env'e yazılmaz**; admin >
  Ayarlar'dan girilir, **Fernet** (`app/core/crypto.py`, master key `.env` `ENCRYPTION_KEY`)
  ile şifrelenip `settings` tablosunda saklanır. Değerler asla loglanmaz/frontend'e
  gönderilmez; UI'da `crypto.mask` ile maskelenir.
- **7.2 auth** — parolalar doğrudan **`bcrypt`** ile (passlib değil). JWT
  **HttpOnly cookie**'de (`access_token`). Yetki: `require_admin` / `require_customer`.
- **7.3 hata yönetimi** — `AppError` ve alt sınıfları (`NotFoundError`, `AuthError`,
  `PermissionError_`) kullanıcıya gösterilebilir TR mesaj taşır; handler'lar HTML
  isteğe nazik `shop/error.html`, JSON isteğe JSON döner. **Stack trace/iç bilgi
  sızdırılmaz.** 401 + HTML → otomatik `/giris` veya `/admin_login` redirect.
- **CSRF** — double-submit: cookie token (JS okuyabilsin diye `httponly=False`) +
  form'daki `csrf_token`. Mutasyon yapan tüm POST'lara `Depends(verify_csrf)` ekle;
  template'lerde `{{ csrf_input() }}`.
- **Rate limiting** — slowapi (`app/core/rate_limit.py`).

## 8. Konum verisi — il/ilçe ve koordinat

- **8.1 veri seti** — `app/data/tr_locations.json` (81 il, 973 ilçe, ~24 KB).
  Kaynak [TurkiyeAPI v2](https://docs.turkiyeapi.dev/tr/v2/guide/); `python -m
  app.scripts.fetch_tr_locations` ile **tek seferlik** çekilir ve repoya gömülür.
  Checkout kritik yol olduğu için **runtime'da üçüncü parti API'ye bağlanılmaz**.
- **8.2 koordinat kapsamı** — TurkiyeAPI v2'de koordinat **yalnızca il
  seviyesinde** vardır; ilçe kayıtlarında koordinat alanı yoktur
  (`?fields=coordinates` → `INVALID_FIELDS`). Bu yüzden bir siparişin harita
  konumu seçilen **ilin merkez koordinatıdır**, ilçenin değil.
- **8.3 checkout** — il/ilçe serbest metin değil **dropdown**'dur (`checkout.html`,
  veri sayfaya gömülür → ilçe seçimi için ek istek yok). Dropdown istemci
  tarafındadır, POST forge edilebilir: `CheckoutInfo` çifti **sunucuda**
  `geo.resolve_location` ile doğrular, kanonik yazıma çevirir ve **koordinatı
  formdan almaz**, doğrulanmış ilden yazar.
- **8.4 iki ayrı adres sözlüğü** — `as_iyzico_address()` yalnızca iyzico'nun
  beklediği alanları döner (Bölüm 5, istek katıdır; ilçe adres metnine eklenir).
  `as_stored_address()` DB'ye yazılır ve ek olarak `district` + `latitude`/
  `longitude` taşır. **Bu ikisini birleştirme.**
- **8.5 geriye dönük uyumluluk** — dropdown'dan önce oluşmuş siparişlerde
  koordinat yoktur; admin haritası önce saklanan koordinatı kullanır, yoksa
  `geo.resolve_city` ile serbest metin il adından çözer (Türkçe'ye özel
  normalizasyon + "Afyon"/"URFA"/"İçel" gibi takma adlar).
