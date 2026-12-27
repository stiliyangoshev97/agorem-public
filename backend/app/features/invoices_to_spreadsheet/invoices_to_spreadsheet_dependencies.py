"""DI chain for Invoices to Spreadsheet: session -> repositories -> service(+CreditsService) -> controller.

CreditsService is injected for the per-document charge/settle path; all repositories share the one request
session (the execute/settle background work opens its own fresh sessions).
"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from app.features.invoices_to_spreadsheet.invoices_to_spreadsheet_controller import (
    InvoicesToSpreadsheetController,
)
from app.features.invoices_to_spreadsheet.invoices_to_spreadsheet_repository import (
    InvoicesToSpreadsheetRepository,
)
from app.features.invoices_to_spreadsheet.invoices_to_spreadsheet_service import (
    InvoicesToSpreadsheetService,
)


def get_invoices_to_spreadsheet_controller(
    session: AsyncSession = Depends(get_async_session),
) -> InvoicesToSpreadsheetController:
    service = InvoicesToSpreadsheetService(
        InvoicesToSpreadsheetRepository(session),
        credits=CreditsService(CreditsRepository(session)),
    )
    return InvoicesToSpreadsheetController(service)
