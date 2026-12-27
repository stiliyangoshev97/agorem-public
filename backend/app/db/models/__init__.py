"""Model registry — import every ORM model here so Alembic autogenerate sees them all."""

from app.db.models.agreement import Agreement, AgreementSignature
from app.db.models.app_settings import AppSetting
from app.db.models.auth_token import AuthToken
from app.db.models.contract_evaluation import ContractEvaluation
from app.db.models.credit import CreditTransaction, StripeEvent, Subscription, Wallet
from app.db.models.diagnostic import DiagnosticMessage, DiagnosticSession
from app.db.models.feedback import ProductFeedback
from app.db.models.info import InfoQuestion
from app.db.models.invoice import InvoiceRead, InvoiceRow, InvoiceStack
from app.db.models.knowledge_assistant import (
    KnowledgeAssistant,
    KnowledgeChunk,
    KnowledgeQuestion,
    KnowledgeSource,
)
from app.db.models.lead import Lead
from app.db.models.llm_usage import LlmUsage
from app.db.models.matching import UserProductMatch
from app.db.models.product import Product, ProductRun
from app.db.models.user import User

__all__ = [
    "Agreement",
    "AgreementSignature",
    "AppSetting",
    "AuthToken",
    "ContractEvaluation",
    "CreditTransaction",
    "DiagnosticMessage",
    "DiagnosticSession",
    "InfoQuestion",
    "InvoiceRead",
    "InvoiceRow",
    "InvoiceStack",
    "KnowledgeAssistant",
    "KnowledgeChunk",
    "KnowledgeQuestion",
    "KnowledgeSource",
    "Lead",
    "LlmUsage",
    "Product",
    "ProductFeedback",
    "ProductRun",
    "StripeEvent",
    "Subscription",
    "User",
    "UserProductMatch",
    "Wallet",
]
