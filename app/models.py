from pydantic import BaseModel, field_validator
from typing import Optional
from datetime import date


VALID_CATEGORIES = {
    "Groceries", "Dining", "Shopping", "Entertainment", "Travel",
    "Gas", "Healthcare", "Subscriptions", "Utilities", "Income",
    "Transfer", "Other"
}


class Transaction(BaseModel):
    id: Optional[int] = None
    date: str
    description: str
    amount: float  # negative = expense, positive = income
    category: Optional[str] = None
    bank_format: Optional[str] = None  # chase, bofa, mint, generic
    upload_id: Optional[str] = None


class TransactionOut(Transaction):
    id: int


class CategoryCache(BaseModel):
    merchant_key: str  # normalized merchant name used as cache key
    category: str
    created_at: Optional[str] = None


class UploadResponse(BaseModel):
    upload_id: str
    count: int
    new_transactions: int
    bank_format: str
    message: str


class CategorizeRequest(BaseModel):
    upload_id: str


class InsightRequest(BaseModel):
    month: str  # "2024-01"
    year: Optional[int] = None


class InsightResponse(BaseModel):
    month: str
    narrative: str
    total_spent: float
    total_income: float
    by_category: dict
    subscription_total: float


class Subscription(BaseModel):
    merchant: str
    amount: float
    interval: str  # monthly, annual, weekly
    last_charge: str
    occurrences: int
    annual_cost: float
