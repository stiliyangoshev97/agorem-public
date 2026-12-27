"""Disposable / throwaway email-domain denylist.

The diagnostic is identity-first: a real email gates the AI spend. Throwaway inboxes (10minutemail and
the like) would cheaply defeat that gate, so we refuse them at the sign-in step. A small static set kept
in code (no network lookup); it is deliberately conservative (only well-known disposable providers) to
avoid false positives on real small-business mailboxes.
"""

from __future__ import annotations

# Well-known disposable / temporary email domains. Lowercase, bare domain.
_DISPOSABLE_DOMAINS: frozenset[str] = frozenset(
    {
        "10minutemail.com", "10minutemail.net", "20minutemail.com",
        "guerrillamail.com", "guerrillamail.net", "guerrillamail.org", "guerrillamail.biz", "sharklasers.com",
        "mailinator.com", "mailinator.net", "mailinator.org",
        "temp-mail.org", "tempmail.com", "tempmail.net", "tempmailo.com", "temp-mail.io",
        "throwawaymail.com", "throwawaymailbox.com", "getnada.com", "nada.email",
        "yopmail.com", "yopmail.net", "yopmail.fr", "trashmail.com", "trashmail.net", "trashmail.de",
        "dispostable.com", "fakeinbox.com", "fakemailgenerator.com", "maildrop.cc", "mailnesia.com",
        "spambox.us", "spam4.me", "mintemail.com", "mohmal.com", "emailondeck.com", "burnermail.io",
        "mytemp.email", "tempemail.co", "tempr.email", "discard.email", "tmail.ws", "moakt.com",
        "tutanota.io", "minuteinbox.com", "inboxkitten.com", "luxusmail.org", "vomoto.com",
    }
)


def is_disposable_email(email: str) -> bool:
    """True if the email's domain is a known disposable provider. Tolerant of casing and surrounding space."""
    if not email or "@" not in email:
        return False
    domain = email.rsplit("@", 1)[1].strip().lower().rstrip(".")
    return domain in _DISPOSABLE_DOMAINS
