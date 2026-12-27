"""The single source of truth for the Invoices to Spreadsheet product's slug.

The product is "Invoices to Spreadsheet"; its slug (and thus its public URL, API path, and ledger label)
is `invoices-to-spreadsheet`. Every backend reference reads this constant, so a future rename is a one-line
change and the slug is never spelled by hand in two places. The source package keeps the
`invoices_to_spreadsheet` codename and the graph dir is `invoice_extract`; no client or operator sees them.
"""
from __future__ import annotations

INVOICES_TO_SPREADSHEET_SLUG = "invoices-to-spreadsheet"

# The four cell types a column may carry. Drives the XLSX cell typing (text keeps invoice numbers and
# leading zeros intact; number/currency become real numbers; date becomes a real date).
COLUMN_TYPES = ("text", "number", "date", "currency")
