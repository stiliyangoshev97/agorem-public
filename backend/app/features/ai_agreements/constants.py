"""The single source of truth for the Understand and Sign product's slug.

The product is "Understand and Sign"; its slug (and thus its public URL, API path, and ledger label) is
`understand-and-sign`. Every backend reference reads this constant, so a future rename is a one-line change
and the slug is never spelled by hand in two places. The source package keeps the `ai_agreements` codename
(operator-approved scope), which no client or operator ever sees.
"""
from __future__ import annotations

UNDERSTAND_AND_SIGN_SLUG = "understand-and-sign"
