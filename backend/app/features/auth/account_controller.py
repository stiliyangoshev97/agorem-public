"""HTTP mapping for the account endpoints: signed-in user summary."""

from __future__ import annotations

from app.db.models.user import User
from app.features.auth.account_service import AccountService
from app.features.auth.auth_schemas import (
    AccountProductsResponse,
    MeResponse,
    SubscriptionSummary,
    UsedProduct,
    UserResponse,
    WalletSummary,
)


class AccountController:
    def __init__(self, service: AccountService) -> None:
        self._service = service

    async def me(self, user: User) -> MeResponse:
        summary = await self._service.me(user)
        sub = summary.subscription
        return MeResponse(
            user=UserResponse.model_validate(summary.user),
            wallet=WalletSummary(
                credits_balance=summary.credits_balance,
                allowance_credits=summary.allowance_credits,
                allowance_period_end=summary.allowance_period_end,
                spendable_credits=summary.spendable_credits,
                subscription=SubscriptionSummary.model_validate(sub, from_attributes=True)
                if sub is not None else None,
            ),
            agreements_count=summary.agreements_count,
            profile_complete=summary.profile_complete,
        )

    async def update_profile(
        self,
        user: User,
        *,
        name: str | None = None,
        marketing_opt_in: bool | None = None,
        terms_accepted: bool | None = None,
    ) -> MeResponse:
        await self._service.update_profile(
            user,
            name=name,
            marketing_opt_in=marketing_opt_in,
            terms_accepted=terms_accepted,
        )
        return await self.me(user)

    async def delete_account(self, user: User) -> None:
        await self._service.delete_account(user)

    async def my_products(
        self, user: User, *, limit: int, offset: int
    ) -> AccountProductsResponse:
        items, has_more = await self._service.my_products(user, limit=limit, offset=offset)
        return AccountProductsResponse(
            products=[
                UsedProduct(
                    slug=item.slug,
                    title=item.title,
                    what=item.what,
                    who=item.who,
                    cost_credits=item.cost_credits,
                    active=item.active,
                    last_used_at=item.last_used_at,
                    run_count=item.run_count,
                )
                for item in items
            ],
            has_more=has_more,
        )
