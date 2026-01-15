"""Database operations and session management."""
from datetime import datetime
from typing import List, Optional
from sqlalchemy import create_engine, desc, and_, extract
from sqlalchemy.orm import sessionmaker, Session
from pathlib import Path
import logging

from .models import Base, Transaction, TransactionSchema, Account, AccountSchema, UserRule

logger = logging.getLogger(__name__)


class Database:
    """Database manager for transactions."""
    
    def __init__(self, database_path: str):
        """Initialize database connection."""
        # Ensure data directory exists
        db_path = Path(database_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Create engine and session
        self.engine = create_engine(f"sqlite:///{database_path}", echo=False)
        self.SessionLocal = sessionmaker(bind=self.engine)
        
        # Create tables
        Base.metadata.create_all(self.engine)
        
        # Run migrations for new columns
        self._run_migrations()
        
        logger.info(f"Database initialized at {database_path}")
    
    def _run_migrations(self):
        """Run database migrations for new columns."""
        from sqlalchemy import text
        
        with self.engine.connect() as conn:
            # Check existing columns
            result = conn.execute(text("PRAGMA table_info(transactions)"))
            columns = [row[1] for row in result.fetchall()]
            
            if 'is_pending' not in columns:
                logger.info("Migrating: Adding is_pending column to transactions table")
                conn.execute(text("ALTER TABLE transactions ADD COLUMN is_pending TEXT DEFAULT 'false'"))
                conn.commit()
                logger.info("Migration complete: is_pending column added")
            
            if 'is_excluded' not in columns:
                logger.info("Migrating: Adding is_excluded column to transactions table")
                conn.execute(text("ALTER TABLE transactions ADD COLUMN is_excluded INTEGER DEFAULT 0"))
                conn.commit()
                logger.info("Migration complete: is_excluded column added")

            # Check user_rules columns
            try:
                result = conn.execute(text("PRAGMA table_info(user_rules)"))
                columns = [row[1] for row in result.fetchall()]
                
                if 'pattern' in columns and 'is_active' not in columns:
                    logger.info("Migrating: Adding is_active column to user_rules table")
                    conn.execute(text("ALTER TABLE user_rules ADD COLUMN is_active INTEGER DEFAULT 1"))
                    conn.commit()
                    logger.info("Migration complete: is_active column added")
                
                if 'pattern' in columns and 'direction' not in columns:
                    logger.info("Migrating: Adding direction column to user_rules table")
                    conn.execute(text("ALTER TABLE user_rules ADD COLUMN direction TEXT DEFAULT 'both'"))
                    conn.commit()
                    logger.info("Migration complete: direction column added")
            except Exception as e:
                # user_rules table might not exist yet (will be created by create_all), ignore
                pass
    
    def get_session(self) -> Session:
        """Get a new database session."""
        return self.SessionLocal()
    
    def transaction_exists_by_id(self, transaction_id: str) -> bool:
        """Check if a transaction already exists by Plaid transaction_id."""
        with self.get_session() as session:
            return session.query(Transaction).filter(
                Transaction.transaction_id == transaction_id
            ).first() is not None
    
    def transaction_exists(self, transaction_hash: str) -> bool:
        """Check if a transaction already exists by hash (legacy)."""
        with self.get_session() as session:
            return session.query(Transaction).filter(
                Transaction.transaction_hash == transaction_hash
            ).first() is not None
    
    def add_transaction(self, transaction_data: TransactionSchema) -> Transaction:
        """Add a new transaction to the database."""
        with self.get_session() as session:
            transaction = Transaction(**transaction_data.model_dump(exclude={'id'}))
            session.add(transaction)
            session.commit()
            session.refresh(transaction)
            logger.debug(f"Added transaction: {transaction}")
            return transaction
    
    def add_transactions_bulk(self, transactions: List[TransactionSchema]) -> int:
        """
        Add or update multiple transactions in bulk.
        
        Uses Plaid transaction_id as the unique identifier.
        If transaction exists, updates it (for tips, pending->posted changes).
        Returns count of added transactions (not updated).
        """
        added_count = 0
        updated_count = 0
        
        with self.get_session() as session:
            for trans_data in transactions:
                # Check if transaction exists by Plaid transaction_id
                existing = session.query(Transaction).filter(
                    Transaction.transaction_id == trans_data.transaction_id
                ).first()
                
                # Fallback: Check by Hash if ID not found (handles ID changes / legacy data)
                if not existing:
                    existing = session.query(Transaction).filter(
                        Transaction.transaction_hash == trans_data.transaction_hash
                    ).first()
                    if existing:
                        # Transaction found by hash -> update ID to new one
                        existing.transaction_id = trans_data.transaction_id
                
                if existing:
                    # Update existing transaction (tips added, amount changed, pending status, etc.)
                    existing.amount = trans_data.amount
                    existing.description = trans_data.description
                    existing.category = trans_data.category
                    existing.transaction_hash = trans_data.transaction_hash # Update hash in case it changed slightly (unlikely if matched by hash, but needed if matched by ID)
                    existing.is_pending = trans_data.is_pending
                    # Don't update date, bank, account info as they shouldn't change
                    updated_count += 1
                    logger.debug(f"Updated transaction {trans_data.transaction_id}: {trans_data.description}")
                else:
                    # Add new transaction
                    transaction = Transaction(**trans_data.model_dump(exclude={'id'}))
                    session.add(transaction)
                    added_count += 1
            
            session.commit()
        
        logger.info(f"Processed {len(transactions)} transactions: {added_count} added, {updated_count} updated")
        return added_count, updated_count
    
    def get_transactions_by_month(self, year: int, month: int) -> List[Transaction]:
        """Get all transactions for a specific month."""
        with self.get_session() as session:
            transactions = session.query(Transaction).filter(
                and_(
                    extract('year', Transaction.date) == year,
                    extract('month', Transaction.date) == month
                )
            ).order_by(desc(Transaction.date)).all()
            
            # Detach from session
            session.expunge_all()
            return transactions
    
    def get_transactions(self, limit: int = 100) -> List[Transaction]:
        """Get most recent transactions."""
        with self.get_session() as session:
            transactions = session.query(Transaction).order_by(
                desc(Transaction.date)
            ).limit(limit).all()
            session.expunge_all()
            return transactions

    def get_transactions_current_month(self) -> List[Transaction]:
        """Get all transactions for the current month."""
        now = datetime.now()
        return self.get_transactions_by_month(now.year, now.month)
    
    def get_transactions_date_range(self, start_date: datetime, end_date: datetime) -> List[Transaction]:
        """Get transactions within a date range."""
        with self.get_session() as session:
            transactions = session.query(Transaction).filter(
                and_(
                    Transaction.date >= start_date,
                    Transaction.date <= end_date
                )
            ).order_by(desc(Transaction.date)).all()
            
            session.expunge_all()
            return transactions
    
    def get_last_transaction_date(self) -> Optional[datetime]:
        """Get the date of the most recent transaction."""
        with self.get_session() as session:
            last_transaction = session.query(Transaction).order_by(
                desc(Transaction.date)
            ).first()
            
            return last_transaction.date if last_transaction else None
            
    def get_pending_transactions(self) -> List[Transaction]:
        """Get all currently pending transactions."""
        with self.get_session() as session:
            # is_pending is stored as string 'true'/'false'
            transactions = session.query(Transaction).filter(
                Transaction.is_pending == 'true'
            ).all()
            session.expunge_all()
            return transactions
    
    def get_transaction_count(self) -> int:
        """Get total number of transactions in database."""
        with self.get_session() as session:
            return session.query(Transaction).count()
            
    def get_available_months(self) -> List[str]:
        """Get list of months that have transactions (YYYY-MM)."""
        with self.get_session() as session:
            # Get distinct dates, lightweight query
            dates = session.query(Transaction.date).all()
            
            # Extract active months
            months = set()
            for d in dates:
                if d[0]:
                    months.add(d[0].strftime("%Y-%m"))
            
            return sorted(list(months))
    
    # Account Management
    
    def _normalize_bank_name(self, org_name: str, account_name: str) -> str:
        """Normalize bank name (copied from client logic for consistency)."""
        combined = f"{org_name} {account_name}".lower()
        
        if 'chase' in combined or 'jpmorgan' in combined:
            return 'CHASE'
        elif 'bank of america' in combined or 'bofa' in combined:
            return 'BOFA'
        elif 'citi' in combined:
            return 'CITI'
        elif 'wells fargo' in combined:
            return 'WELLS_FARGO'
        elif 'amex' in combined or 'american express' in combined:
            return 'AMEX'
        elif 'discover' in combined:
            return 'DISCOVER'
        elif 'capital one' in combined:
            return 'CAPITAL ONE'
        elif 'fidelity' in combined:
            return 'FIDELITY'
        elif 'usaa' in combined:
            return 'USAA'
        elif 'paypal' in combined:
            return 'PAYPAL'
        elif 'venmo' in combined:
            return 'VENMO'
        elif 'sofi' in combined:
            return 'SOFI'
        elif 'simplefin' in combined:
            return 'SIMPLEFIN'
        else:
            return org_name.upper().replace(' ', '_')[:20]

    def sync_accounts(self, accounts_data: List[dict]) -> int:
        """Sync accounts from SimpleFIN to database."""
        from .models import Account
        
        count = 0
        with self.get_session() as session:
            for acc in accounts_data:
                account_id = acc.get('id')
                if not account_id: continue
                
                # Get details
                org = acc.get('org', {})
                org_name = org.get('name', 'Unknown Bank') if isinstance(org, dict) else 'Unknown Bank'
                org_name = org_name or 'Unknown Bank' # handle None
                name = acc.get('name', 'Unknown Account')
                
                # Normalize bank code
                normalized = self._normalize_bank_name(org_name, name)
                
                existing = session.query(Account).filter(Account.id == account_id).first()
                
                if existing:
                    existing.balance = float(acc.get('balance', 0) or 0)
                    # Update org name if improved? No, user might rely on consistency.
                    # But update normalized code if logic changed? Yes.
                    existing.normalized_bank = normalized
                    existing.last_updated = datetime.utcnow()
                else:
                    new_acc = Account(
                        id=account_id,
                        org_name=org_name,
                        normalized_bank=normalized,
                        original_name=name,
                        mask=account_id[-4:] if len(account_id) >= 4 else account_id,
                        balance=float(acc.get('balance', 0) or 0),
                        currency=acc.get('currency', 'USD'),
                        is_visible=1
                    )
                    session.add(new_acc)
                    count += 1
            session.commit()
        return count

    def get_accounts(self) -> List[Account]:
        """Get all accounts."""
        from .models import Account
        with self.get_session() as session:
            accounts = session.query(Account).all()
            session.expunge_all()
            return accounts

    def update_account_settings(self, account_id: str, custom_name: str, is_visible: bool):
        """Update account settings."""
        from .models import Account
        with self.get_session() as session:
            account = session.query(Account).filter(Account.id == account_id).first()
            if account:
                account.custom_name = custom_name
                account.is_visible = 1 if is_visible else 0
                session.commit()
                logger.info(f"Updated settings for account {account_id}")
    
    def get_setting(self, key: str) -> Optional[str]:
        """Get a setting value by key."""
        from .models import Setting
        
        with self.get_session() as session:
            setting = session.query(Setting).filter(Setting.key == key).first()
            return setting.value if setting else None
    
    def set_setting(self, key: str, value: str, is_encrypted: bool = True):
        """Set a setting value."""
        from .models import Setting
        
        with self.get_session() as session:
            setting = session.query(Setting).filter(Setting.key == key).first()
            
            if setting:
                setting.value = value
                setting.is_encrypted = 1 if is_encrypted else 0
                setting.updated_at = datetime.utcnow()
            else:
                setting = Setting(
                    key=key,
                    value=value,
                    is_encrypted=1 if is_encrypted else 0
                )
                session.add(setting)
            
            session.commit()
            logger.debug(f"Setting '{key}' updated")
    
    def get_all_settings(self) -> dict:
        """Get all settings as a dictionary."""
        from .models import Setting
        
        with self.get_session() as session:
            settings = session.query(Setting).all()
            return {s.key: {'value': s.value, 'is_encrypted': bool(s.is_encrypted)} for s in settings}
    
    def delete_setting(self, key: str):
        """Delete a setting."""
        from .models import Setting
        
        with self.get_session() as session:
            setting = session.query(Setting).filter(Setting.key == key).first()
            if setting:
                session.delete(setting)
                session.commit()
                logger.debug(f"Setting '{key}' deleted")
    
    # User Rules Management
    
    def get_user_rules(self) -> List[UserRule]:
        """Get all user-defined categorization rules."""
        from .models import UserRule
        with self.get_session() as session:
            return session.query(UserRule).order_by(desc(UserRule.created_at)).all()
    
    def get_user_rule(self, rule_id: int) -> Optional[UserRule]:
        """Get a specific user rule by ID."""
        from .models import UserRule
        with self.get_session() as session:
            rule = session.query(UserRule).filter(UserRule.id == rule_id).first()
            if rule:
                session.expunge(rule)
                return rule
        return None

    def add_user_rule(self, pattern: str, category: str, direction: str = 'both'):
        """Add a user rule for future categorization."""
        from .models import UserRule
        with self.get_session() as session:
            # Normalize pattern
            normalized = pattern.lower().strip()
            # Check for existing rule with same pattern AND direction
            existing = session.query(UserRule).filter(
                UserRule.pattern == normalized,
                UserRule.direction == direction
            ).first()
            if existing:
                existing.category = category
                existing.is_active = 1 # Re-activate if updating
            else:
                rule = UserRule(pattern=normalized, category=category, direction=direction, is_active=1)
                session.add(rule)
            session.commit()
            logger.info(f"User rule added/updated: '{normalized}' ({direction}) -> {category}")
    
    def update_user_rule(self, rule_id: int, updates: dict) -> bool:
        """Update a user rule with provided fields."""
        from .models import UserRule
        with self.get_session() as session:
            rule = session.query(UserRule).filter(UserRule.id == rule_id).first()
            if rule:
                for key, value in updates.items():
                    if hasattr(rule, key):
                        setattr(rule, key, value)
                session.commit()
                return True
            return False

    def delete_user_rule(self, rule_id: int) -> bool:
        """Delete a user rule by ID."""
        from .models import UserRule
        with self.get_session() as session:
            rule = session.query(UserRule).filter(UserRule.id == rule_id).first()
            if rule:
                session.delete(rule)
                session.commit()
                return True
            return False

    def apply_user_rule(self, rule_id: int) -> int:
        """Apply a rule to all matching transactions retroactively, respecting direction."""
        from .models import UserRule
        with self.get_session() as session:
            rule = session.query(UserRule).filter(UserRule.id == rule_id).first()
            if not rule:
                return 0
            
            # Pattern matching logic mimics categorizer logic (contains)
            # SQL LIKE equivalent: %pattern%
            pattern = f"%{rule.pattern}%"
            
            # Find matching transactions
            query = session.query(Transaction).filter(
                Transaction.description.ilike(pattern)
            )
            
            # Filter by direction if specified
            rule_direction = getattr(rule, 'direction', 'both') or 'both'
            if rule_direction == 'expense':
                query = query.filter(Transaction.amount < 0)
            elif rule_direction == 'income':
                query = query.filter(Transaction.amount > 0)
            
            transactions = query.all()
            
            count = 0
            for t in transactions:
                if t.category != rule.category:
                    t.category = rule.category
                    count += 1
            
            session.commit()
            logger.info(f"Applied rule '{rule.pattern}' ({rule_direction}) to {count} transactions")
            return count
    
    # Transaction Updates
    
    def update_transaction_category(self, transaction_id: int, category: str):
        """Update category of a specific transaction."""
        with self.get_session() as session:
            t = session.query(Transaction).filter(Transaction.id == transaction_id).first()
            if t:
                t.category = category
                session.commit()
                logger.info(f"Transaction {transaction_id} category updated to '{category}'")
                return True
        return False
    
    def update_transaction_excluded(self, transaction_id: int, excluded: bool):
        """Update excluded status of a transaction."""
        with self.get_session() as session:
            t = session.query(Transaction).filter(Transaction.id == transaction_id).first()
            if t:
                t.is_excluded = 1 if excluded else 0
                session.commit()
                logger.info(f"Transaction {transaction_id} excluded={excluded}")
                return True
        return False
    
    def get_transaction_by_id(self, transaction_id: int):
        """Get a single transaction by ID."""
        with self.get_session() as session:
            t = session.query(Transaction).filter(Transaction.id == transaction_id).first()
            if t:
                session.expunge(t)
                return t
        return None
    
    def get_similar_transactions(self, description: str, amount: float = None, limit: int = 5):
        """Get transactions with similar descriptions, optionally filtered by direction."""
        with self.get_session() as session:
            # Simple similarity: contains same words
            words = description.lower().split()[:3]  # First 3 words
            pattern = '%' + '%'.join(words) + '%' if words else '%'
            
            query = session.query(Transaction).filter(
                Transaction.description.ilike(pattern)
            )
            
            # Filter by same direction (expense/income) if amount provided
            if amount is not None:
                if amount > 0:
                    query = query.filter(Transaction.amount > 0)
                else:
                    query = query.filter(Transaction.amount < 0)
            
            similar = query.order_by(desc(Transaction.date)).limit(limit).all()
            
            session.expunge_all()
            return similar

