"""DI chain for Products: session -> repositories -> services -> controller.

CreditsService is constructed on the SAME AsyncSession as ProductsRepository, so the spend debit and the
product-run insert live in one request session and the charge commits atomically with the run.
"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from app.features.products.products_controller import ProductsController
from app.features.products.products_repository import ProductsRepository
from app.features.products.products_service import ProductsService


def get_products_controller(session: AsyncSession = Depends(get_async_session)) -> ProductsController:
    credits = CreditsService(CreditsRepository(session))  # SAME session as the products repo
    service = ProductsService(ProductsRepository(session), credits=credits)
    return ProductsController(service)
