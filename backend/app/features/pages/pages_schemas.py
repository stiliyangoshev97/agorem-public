"""Response schema for the public site config: the operator-managed site states."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SiteMessage(BaseModel):
    """A site-wide message (optional); shown verbatim to the client."""

    en: str | None = None


class SiteFlag(BaseModel):
    """An operator-managed site state: on/off plus its client-facing message."""

    active: bool = False
    message: SiteMessage = Field(default_factory=SiteMessage)


class SiteSocial(BaseModel):
    """Operator-managed footer social links; each an http(s) URL or null. An empty one is not rendered."""

    facebook: str | None = None
    x: str | None = None
    linkedin: str | None = None


class SiteConfigResponse(BaseModel):
    """What the shell needs at first paint. `is_operator` is derived from the optional session cookie, so
    the frontend can suppress the maintenance modal for the operator without a second round-trip."""

    is_operator: bool = False
    announcement: SiteFlag = Field(default_factory=SiteFlag)
    maintenance: SiteFlag = Field(default_factory=SiteFlag)
    social: SiteSocial = Field(default_factory=SiteSocial)
