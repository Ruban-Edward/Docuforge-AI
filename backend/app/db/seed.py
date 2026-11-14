from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import ROLE_PERMISSIONS, RoleEnum
from app.core.security import get_password_hash
from app.db.default_template import DEFAULT_SECTIONS, DEFAULT_TEMPLATE
from app.models.role import Role
from app.models.template import DocumentTemplate, TemplateSection, TemplateVersion
from app.models.user import User


async def seed_system_roles(db: AsyncSession) -> None:
    for name, permissions in ROLE_PERMISSIONS.items():
        role = await db.scalar(select(Role).where(Role.name == name))
        if role is None:
            role = Role(
                name=name,
                display_name=name.replace("_", " ").title(),
                description=f"System role for {name}",
                permissions=list(permissions),
                is_system_role=True,
            )
            db.add(role)
    await db.commit()


async def seed_default_admin(db: AsyncSession) -> None:
    admin_user = await db.scalar(select(User).where(User.email == settings.INITIAL_ADMIN_EMAIL))
    if admin_user is not None:
        return
    super_admin_role = await db.scalar(select(Role).where(Role.name == RoleEnum.SUPER_ADMIN.value))
    if super_admin_role is None:
        await seed_system_roles(db)
        super_admin_role = await db.scalar(select(Role).where(Role.name == RoleEnum.SUPER_ADMIN.value))
    user = User(
        email=settings.INITIAL_ADMIN_EMAIL,
        username=settings.INITIAL_ADMIN_USERNAME,
        hashed_password=get_password_hash(settings.INITIAL_ADMIN_PASSWORD),
        full_name=settings.INITIAL_ADMIN_FULL_NAME,
        role_id=super_admin_role.id,
        is_active=True,
        is_verified=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await db.commit()


async def seed_default_template(db: AsyncSession) -> None:
    """Create the default developer task-document template (published v1.0) if absent."""
    existing = await db.scalar(select(DocumentTemplate).where(DocumentTemplate.code == DEFAULT_TEMPLATE["code"]))
    if existing is not None:
        return
    admin_user = await db.scalar(select(User).where(User.email == settings.INITIAL_ADMIN_EMAIL))
    if admin_user is None:
        return

    template = DocumentTemplate(
        code=DEFAULT_TEMPLATE["code"],
        name=DEFAULT_TEMPLATE["name"],
        category=DEFAULT_TEMPLATE["category"],
        description=DEFAULT_TEMPLATE["description"],
        is_active=True,
        created_by_id=admin_user.id,
    )
    version = TemplateVersion(
        template=template,
        version_number=DEFAULT_TEMPLATE["version_number"],
        status="published",
        is_published=True,
        published_at=datetime.now(timezone.utc),
        created_by_id=admin_user.id,
        notes="Default template seeded on first startup.",
    )
    version.sections = [
        TemplateSection(order_index=index, **section) for index, section in enumerate(DEFAULT_SECTIONS)
    ]
    db.add(template)
    await db.commit()
