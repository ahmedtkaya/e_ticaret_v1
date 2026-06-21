"""Ilk admin kullaniciyi olusturur.

Kullanim:
    python -m app.scripts.create_admin
Ortam degiskeniyle de calisir:
    ADMIN_EMAIL=a@b.com ADMIN_PASSWORD=secret ADMIN_NAME="Admin" python -m app.scripts.create_admin
"""
from __future__ import annotations

import asyncio
import getpass
import os
import sys

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.user import User, UserRole


async def create_admin() -> None:
    email = os.getenv("ADMIN_EMAIL") or input("Admin e-posta: ").strip()
    name = os.getenv("ADMIN_NAME") or input("Admin ad soyad: ").strip() or "Yonetici"
    password = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Admin parola: ")

    if not email or not password:
        print("E-posta ve parola zorunlu.", file=sys.stderr)
        sys.exit(1)

    async with SessionLocal() as db:
        existing = await db.execute(select(User).where(User.email == email.lower()))
        user = existing.scalar_one_or_none()
        if user:
            # Mevcut kullaniciyi admin'e yukselt.
            user.role = UserRole.admin
            user.is_active = True
            await db.commit()
            print(f"Mevcut kullanici admin yapildi: {email}")
            return

        admin = User(
            email=email.lower(),
            password_hash=hash_password(password),
            full_name=name,
            role=UserRole.admin,
            is_active=True,
        )
        db.add(admin)
        await db.commit()
        print(f"Admin olusturuldu: {email}")


if __name__ == "__main__":
    asyncio.run(create_admin())
