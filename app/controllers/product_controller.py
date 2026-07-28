"""Urun is mantigi: CRUD, gorsel yonetimi, soft/hard delete, listeleme.

Magaza listeleme/arama icin product_repository kullanilir. Indirim bilgisi
discount_controller.attach_discount_info ile iliştirilir (CLAUDE.md Bolum 6.5).
"""
from __future__ import annotations

import random
from decimal import Decimal

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.controllers import badge_controller, discount_controller
from app.core.exceptions import AppError, NotFoundError
from app.core.utils import save_image, slugify
from app.models.category import Category
from app.models.order import OrderItem
from app.models.product import Product
from app.models.product_image import ProductImage
from app.repositories import product_repository
from app.schemas.product import ProductCreate, ProductUpdate


# --- Magaza tarafi (okuma) ----------------------------------------------
async def get_detail(db: AsyncSession, slug: str) -> Product:
    product = await product_repository.get_active_by_slug(db, slug)
    if not product:
        raise NotFoundError("Urun bulunamadi.")
    await discount_controller.attach_discount_info(db, [product])
    return product


def build_variant_view(product: Product) -> dict:
    """Urun detay sayfasi icin varyant secici verisi.

    Doner: {"attributes": [...], "variants": [...]} -- attributes seciciler icin,
    variants JS'in secimi ID'ye eslemesi icin (fiyat = temel indirimli fiyat + fark).
    """
    active = product.active_variants
    if not active:
        return {"attributes": [], "variants": []}

    info = getattr(product, "discount_info", None)
    final_base = info.final_price if info else Decimal(product.price)
    has_discount = bool(info and info.has_discount)

    attr_map: dict[int, dict] = {}
    variants: list[dict] = []
    for v in active:
        value_ids: list[int] = []
        for val in v.values:
            value_ids.append(val.id)
            attr = val.attribute
            if not attr:
                continue
            entry = attr_map.setdefault(
                attr.id,
                {"id": attr.id, "name": attr.name, "sort_order": attr.sort_order, "values": {}},
            )
            entry["values"][val.id] = {"id": val.id, "value": val.value, "sort_order": val.sort_order}
        unit = max(final_base + v.price_diff, Decimal("0"))
        original = max(Decimal(product.price) + v.price_diff, Decimal("0"))
        variants.append(
            {
                "id": v.id,
                "value_ids": sorted(value_ids),
                "price": float(unit),
                "original_price": float(original),
                "has_discount": has_discount,
                "stock": v.stock,
            }
        )

    attributes = []
    for a in sorted(attr_map.values(), key=lambda x: (x["sort_order"], x["name"])):
        vals = sorted(a["values"].values(), key=lambda x: (x["sort_order"], x["value"]))
        attributes.append({"id": a["id"], "name": a["name"], "values": vals})
    return {"attributes": attributes, "variants": variants}


async def suggest(db: AsyncSession, q: str, limit: int = 8) -> list[dict]:
    """Search bar icin hafif JSON onerileri (isim, slug, fiyat, gorsel)."""
    products = await product_repository.suggest(db, q, limit=limit)
    items: list[dict] = []
    for p in products:
        image = p.primary_image
        items.append(
            {
                "name": p.name,
                "slug": p.slug,
                "url": f"/urun/{p.slug}",
                "price": float(p.price),
                "image": image.url if image else None,
            }
        )
    return items


async def home_sections(db: AsyncSession) -> dict:
    featured = await product_repository.featured(db, limit=8)
    latest = await product_repository.latest(db, limit=12)
    await discount_controller.attach_discount_info(db, featured + latest)
    return {"featured": featured, "latest": latest}


async def _descendant_category_ids(db: AsyncSession, category: Category) -> list[int]:
    ids = [category.id]
    result = await db.execute(
        select(Category.id).where(Category.parent_id == category.id, Category.is_active.is_(True))
    )
    ids.extend(result.scalars().all())
    return ids


async def list_for_shop(
    db: AsyncSession,
    *,
    category: Category | None = None,
    q: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    sort: str = "newest",
    page: int = 1,
    per_page: int = 12,
) -> dict:
    category_ids = await _descendant_category_ids(db, category) if category else None
    items, total = await product_repository.search(
        db,
        category_ids=category_ids,
        q=q,
        min_price=min_price,
        max_price=max_price,
        sort=sort,
        page=page,
        per_page=per_page,
    )
    await discount_controller.attach_discount_info(db, items)
    pages = max(1, (total + per_page - 1) // per_page)
    return {"items": items, "total": total, "page": page, "pages": pages, "per_page": per_page}


# --- Admin tarafi (yazma) -----------------------------------------------
async def list_for_admin(
    db: AsyncSession,
    page: int = 1,
    per_page: int = 20,
    *,
    q: str | None = None,
    category_id: int | None = None,
    status: str | None = None,
) -> dict:
    """Admin urun listesi + opsiyonel filtre (ad arama / kategori / durum).

    status: "aktif" -> sadece aktif, "pasif" -> sadece pasif, aksi -> hepsi.
    Ayni where kosullari hem count hem sayfa sorgusuna uygulanir.
    """
    conditions = []
    if q:
        conditions.append(Product.name.ilike(f"%{q.strip()}%"))
    if category_id:
        conditions.append(Product.category_id == category_id)
    if status == "aktif":
        conditions.append(Product.is_active.is_(True))
    elif status == "pasif":
        conditions.append(Product.is_active.is_(False))

    count_stmt = select(func.count()).select_from(Product)
    stmt = (
        select(Product)
        .options(selectinload(Product.images), selectinload(Product.category))
        .order_by(Product.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    for cond in conditions:
        count_stmt = count_stmt.where(cond)
        stmt = stmt.where(cond)

    total = (await db.execute(count_stmt)).scalar_one()
    items = list((await db.execute(stmt)).scalars().all())
    pages = max(1, (total + per_page - 1) // per_page)
    return {"items": items, "total": total, "page": page, "pages": pages}


async def toggle_active(db: AsyncSession, product_id: int) -> bool:
    """Urunun aktif/pasif durumunu cift yonlu degistirir; yeni durumu doner."""
    product = await get_for_admin(db, product_id)
    product.is_active = not product.is_active
    await db.commit()
    return product.is_active


async def get_for_admin(db: AsyncSession, product_id: int) -> Product:
    stmt = (
        select(Product)
        .where(Product.id == product_id)
        .options(
            selectinload(Product.images),
            selectinload(Product.category),
            # Form'da has_variants kontrolu icin (lazy-load/MissingGreenlet onler).
            selectinload(Product.variants),
        )
    )
    product = (await db.execute(stmt)).scalar_one_or_none()
    if not product:
        raise NotFoundError("Urun bulunamadi.")
    return product


async def _unique_slug(db: AsyncSession, name: str, exclude_id: int | None = None) -> str:
    base = slugify(name)
    slug = base
    i = 2
    while True:
        stmt = select(Product.id).where(Product.slug == slug)
        if exclude_id:
            stmt = stmt.where(Product.id != exclude_id)
        if not (await db.execute(stmt)).first():
            return slug
        slug = f"{base}-{i}"
        i += 1


async def _unique_product_code(db: AsyncSession) -> str:
    """Rasgele benzersiz urun kodu uretir: P-00000 formati (5 hane).

    sku alaninda DB seviyesinde unique kisit yok (taşınabilirlik icin, CLAUDE.md
    Bolum 4); slug ile ayni desende (bkz. _unique_slug) carpisma uygulama
    tarafinda kontrol edilir, carpisirsa yeni kod uretilir.
    """
    while True:
        code = f"P-{random.randint(0, 99999):05d}"
        if not (await db.execute(select(Product.id).where(Product.sku == code))).first():
            return code


async def create(
    db: AsyncSession,
    data: ProductCreate,
    images: list[UploadFile] | None = None,
    badge_ids: list[int] | None = None,
) -> Product:
    product = Product(
        name=data.name,
        slug=await _unique_slug(db, data.name),
        description=data.description,
        price=data.price,
        stock=data.stock,
        category_id=data.category_id or None,
        # Urun kodu her zaman otomatik atanir (form'daki sku alani goz ardi edilir).
        sku=await _unique_product_code(db),
        is_featured=data.is_featured,
        seo_title=data.seo_title,
        seo_description=data.seo_description,
        seo_keywords=data.seo_keywords,
        canonical_url=data.canonical_url,
        structured_data=data.structured_data,
    )
    product.badges = await badge_controller.resolve_for_assignment(db, badge_ids or [])
    db.add(product)
    await db.flush()  # id almak icin
    # Yeni urunde mevcut gorsel yok -> lazy erisim yapma (existing_count=0).
    await _save_images(db, product, images, existing_count=0, make_first_primary=True)
    await db.commit()
    await db.refresh(product)
    return product


async def update(
    db: AsyncSession,
    product_id: int,
    data: ProductUpdate,
    images: list[UploadFile] | None = None,
    badge_ids: list[int] | None = None,
) -> Product:
    product = await get_for_admin(db, product_id)
    if data.name != product.name:
        product.slug = await _unique_slug(db, data.name, exclude_id=product.id)
    product.name = data.name
    product.description = data.description
    product.price = data.price
    product.stock = data.stock
    product.category_id = data.category_id or None
    product.sku = data.sku
    product.is_featured = data.is_featured
    product.is_active = data.is_active
    # SEO alanlari (bos birakilanlar None'a doner -> magazada varsayilan kullanilir).
    product.seo_title = data.seo_title
    product.seo_description = data.seo_description
    product.seo_keywords = data.seo_keywords
    product.canonical_url = data.canonical_url
    product.structured_data = data.structured_data
    # Rozet atamasini tamamen forma gore yeniden kur (secilmeyenler kaldirilir).
    product.badges = await badge_controller.resolve_for_assignment(db, badge_ids or [])

    # update'te product get_for_admin ile selectinload edildi -> images yuklu.
    existing_count = len(product.images)
    make_primary = existing_count == 0
    await _save_images(
        db, product, images, existing_count=existing_count, make_first_primary=make_primary
    )
    await db.commit()
    await db.refresh(product)
    return product


async def _save_images(db, product, images, *, existing_count: int, make_first_primary: bool) -> None:
    if not images:
        return
    for idx, upload in enumerate(images):
        if not upload or not upload.filename:
            continue
        url = await save_image(upload, subdir="products")
        db.add(
            ProductImage(
                product_id=product.id,
                url=url,
                alt=product.name,
                is_primary=(make_first_primary and existing_count == 0 and idx == 0),
                sort_order=existing_count + idx,
            )
        )


async def set_primary_image(db: AsyncSession, product_id: int, image_id: int) -> None:
    product = await get_for_admin(db, product_id)
    found = False
    for img in product.images:
        img.is_primary = img.id == image_id
        found = found or img.id == image_id
    if not found:
        raise NotFoundError("Gorsel bulunamadi.")
    await db.commit()


async def delete_image(db: AsyncSession, product_id: int, image_id: int) -> None:
    image = await db.get(ProductImage, image_id)
    if not image or image.product_id != product_id:
        raise NotFoundError("Gorsel bulunamadi.")
    await db.delete(image)
    await db.commit()


async def soft_delete(db: AsyncSession, product_id: int) -> None:
    product = await get_for_admin(db, product_id)
    product.is_active = False
    await db.commit()


async def has_orders(db: AsyncSession, product_id: int) -> bool:
    stmt = select(func.count()).select_from(OrderItem).where(OrderItem.product_id == product_id)
    return (await db.execute(stmt)).scalar_one() > 0


async def hard_delete(db: AsyncSession, product_id: int) -> None:
    """Yalnizca hic siparise girmemis urunlerde izin verilir (CLAUDE.md 6.3)."""
    product = await get_for_admin(db, product_id)
    if await has_orders(db, product_id):
        raise AppError("Bu urun gecmis siparislerde yer aldigi icin kalici silinemez. Pasif yapin.")
    await db.delete(product)
    await db.commit()
