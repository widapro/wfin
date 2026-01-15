"""Data models for transactions."""
from datetime import datetime
from typing import Optional
from sqlalchemy import Column, String, Float, DateTime, Integer
from sqlalchemy.ext.declarative import declarative_base
from pydantic import BaseModel, Field
import hashlib

Base = declarative_base()


class Transaction(Base):
    """SQLAlchemy model for transactions."""
    
    __tablename__ = "transactions"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    transaction_id = Column(String, unique=True, nullable=False, index=True)
    transaction_hash = Column(String, unique=True, nullable=False, index=True)
    date = Column(DateTime, nullable=False, index=True)
    description = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    category = Column(String, nullable=True)
    bank = Column(String, nullable=False, index=True)
    account_name = Column(String, nullable=True)
    account_mask = Column(String, nullable=True)  # Last 4 digits
    account_type = Column(String, nullable=True)  # credit, depository, etc.
    is_pending = Column(String, nullable=True, default='false')  # 'true' or 'false'
    is_excluded = Column(Integer, nullable=True, default=0)  # 0=included, 1=excluded by user
    created_at = Column(DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f"<Transaction(date={self.date}, bank={self.bank}, amount={self.amount}, desc={self.description[:30]})>"


class Account(Base):
    """Model for bank accounts to store settings."""
    
    __tablename__ = "accounts"
    
    id = Column(String, primary_key=True)  # SimpleFIN ID or unique composite
    org_name = Column(String, nullable=False)  # Bank Name (display)
    normalized_bank = Column(String, nullable=False)  # BOFA, CHASE (for matching)
    original_name = Column(String, nullable=False)
    custom_name = Column(String, nullable=True)
    mask = Column(String, nullable=False)
    is_visible = Column(Integer, default=1)  # 1=True, 0=False
    currency = Column(String, default="USD")
    balance = Column(Float, nullable=True)
    last_updated = Column(DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f"<Account(name={self.original_name}, custom={self.custom_name}, visible={self.is_visible})>"


class UserRule(Base):
    """User-defined categorization rules - applied with highest priority."""
    
    __tablename__ = "user_rules"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    pattern = Column(String, nullable=False)  # Normalized description pattern (unique with direction)
    category = Column(String, nullable=False)
    direction = Column(String, nullable=True, default='both')  # 'expense', 'income', 'both'
    is_active = Column(Integer, default=1)  # 1=True, 0=False
    created_at = Column(DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f"<UserRule(pattern={self.pattern[:30]}, category={self.category}, direction={self.direction})>"


class AccountSchema(BaseModel):
    """Pydantic schema for accounts."""
    
    id: str
    org_name: str
    normalized_bank: str
    original_name: str
    custom_name: Optional[str] = None
    mask: str
    is_visible: bool = True
    currency: str = "USD"
    balance: Optional[float] = None
    last_updated: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class TransactionSchema(BaseModel):
    """Pydantic schema for transaction validation and serialization."""
    
    id: Optional[int] = None
    transaction_id: str
    transaction_hash: str
    date: datetime
    description: str
    amount: float
    category: Optional[str] = None
    bank: str
    account_name: Optional[str] = None
    account_mask: Optional[str] = None
    account_type: Optional[str] = None
    is_pending: Optional[str] = 'false'
    is_excluded: Optional[int] = 0
    created_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True
    
    @staticmethod
    def generate_hash(date: datetime, amount: float, description: str, bank: str) -> str:
        """Generate unique hash for transaction deduplication."""
        key = f"{date.strftime('%Y-%m-%d')}|{amount}|{description}|{bank}"
        return hashlib.sha256(key.encode()).hexdigest()


class TransactionStats(BaseModel):
    """Statistics for transactions."""
    
    total_transactions: int
    total_spent: float
    total_income: float
    net: float
    budget: float  # Pro-rated budget for the period
    budget_remaining: float  # budget - abs(spent)
    by_bank: dict[str, float]
    by_category: dict[str, float]
    month: str
    year: int


class Setting(Base):
    """SQLAlchemy model for application settings."""
    
    __tablename__ = "settings"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String, unique=True, nullable=False, index=True)
    value = Column(String, nullable=False)  # Encrypted value
    is_encrypted = Column(Integer, default=1)  # 1 = encrypted, 0 = plain text
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f"<Setting(key={self.key}, encrypted={bool(self.is_encrypted)})>"


class SettingSchema(BaseModel):
    """Pydantic schema for settings."""
    
    key: str
    value: str
    is_encrypted: bool = True
    
    class Config:
        from_attributes = True


class SimpleFINSettingsSchema(BaseModel):
    """Schema for SimpleFIN-specific settings."""
    
    access_url: str = ""  # SimpleFIN access URL (contains embedded credentials)


class AppSettingsSchema(BaseModel):
    """Schema for application settings."""
    
    collection_interval_hours: int = 24
    log_level: str = "INFO"
    initial_sync_months: int = 3  # How many months to sync on first run (1 = current month only, 2 = current + previous)
    monthly_budget: float = 0.0  # User defined monthly budget target

