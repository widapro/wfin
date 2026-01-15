"""SimpleFIN Bridge API client for fetching bank transactions."""
from datetime import datetime
from typing import List, Dict, Optional
import logging
import requests
from urllib.parse import urlparse
import base64

from .models import TransactionSchema
from .categorizer import categorize_transaction

logger = logging.getLogger(__name__)


class SimpleFINClient:
    """Client for interacting with SimpleFIN Bridge API."""
    
    BRIDGE_URL = "https://beta-bridge.simplefin.org/simplefin"
    
    def __init__(self, access_url: Optional[str] = None):
        """
        Initialize SimpleFIN client.
        
        Args:
            access_url: Full SimpleFIN access URL (e.g., https://username:password@bridge.simplefin.org/simplefin)
                       If None, client can only be used for claiming setup tokens.
        """
        self.access_url = access_url
        self.base_url = None
        self.auth = None
        
        self._session = requests.Session()
        self._session.headers.update({
            'User-Agent': 'FinanceAutomation/1.0'
        })
        
        if access_url:
            # Parse URL to extract auth credentials and clean URL
            parsed = urlparse(access_url)
            
            if parsed.username and parsed.password:
                # Set up HTTP Basic Auth
                self.auth = (parsed.username, parsed.password)
                
                # Build clean URL without credentials
                if parsed.port:
                    self.base_url = f"{parsed.scheme}://{parsed.hostname}:{parsed.port}{parsed.path}"
                else:
                    self.base_url = f"{parsed.scheme}://{parsed.hostname}{parsed.path}"
                
                logger.info(f"SimpleFIN client initialized - Auth: Yes, Base URL: {self.base_url}")
            else:
                # No auth in URL, use as-is
                self.base_url = access_url
                logger.info(f"SimpleFIN client initialized - Auth: No, URL: {self.base_url}")
    
    @classmethod
    def claim_access_url(cls, setup_token: str) -> str:
        """
        Exchange a setup token for a permanent access URL.
        
        This is a one-time operation. The setup token can only be used once.
        
        Args:
            setup_token: Setup token from SimpleFIN Bridge (format: https://bridge.../simplefin/claim/xxx)
        
        Returns:
            Permanent access URL to use for all future API calls
            
        Raises:
            requests.HTTPError: If claiming fails
        """
        logger.info("Claiming SimpleFIN access URL from setup token")
        
        try:
            response = requests.post(setup_token, timeout=30)
            response.raise_for_status()
            
            # Response should be the access URL
            access_url = response.text.strip()
            
            if not access_url.startswith('https://'):
                raise ValueError(f"Invalid access URL received: {access_url}")
            
            logger.info("Successfully claimed SimpleFIN access URL")
            return access_url
            
        except requests.RequestException as e:
            logger.error(f"Failed to claim SimpleFIN access URL: {e}")
            raise
    
    def test_connection(self) -> bool:
        """
        Test if the access URL is valid by fetching accounts.
        
        Returns:
            True if connection is valid, False otherwise
        """
        if not self.base_url:
            logger.error("No access URL configured")
            return False
        
        try:
            response = self._session.get(f"{self.base_url}/accounts", auth=self.auth, timeout=90)
            response.raise_for_status()
            return True
        except requests.RequestException as e:
            logger.error(f"SimpleFIN connection test failed: {e}")
            return False
    
    def get_accounts(self) -> List[Dict]:
        """
        Get all connected accounts from SimpleFIN.
        
        Returns:
            List of account dictionaries with id, name, balance, etc.
            
        Raises:
            ValueError: If no access URL is configured
            requests.HTTPError: If API request fails
        """
        if not self.base_url:
            raise ValueError("No access URL configured. Initialize client with access_url or claim one first.")
        
        try:
            logger.info("Fetching accounts from SimpleFIN")
            
            response = self._session.get(f"{self.base_url}/accounts", auth=self.auth, timeout=90)
            response.raise_for_status()
            
            data = response.json()
            accounts = data.get('accounts', [])
            
            logger.info(f"Fetched {len(accounts)} accounts from SimpleFIN")
            return accounts
            
        except requests.RequestException as e:
            logger.error(f"Failed to fetch accounts from SimpleFIN: {e}")
            raise
    
    def get_transactions(
        self,
        start_date: datetime,
        end_date: datetime,
        user_rules: list = None
    ) -> List[TransactionSchema]:
        """
        Fetch transactions from all connected accounts.
        
        SimpleFIN returns transactions within the account objects.
        We extract and normalize them into our TransactionSchema format.
        
        Args:
            start_date: Start date for transactions (inclusive)
            end_date: End date for transactions (inclusive)
            user_rules: Optional list of UserRule objects for categorization
            
        Returns:
            List of TransactionSchema objects from all accounts
            
        Raises:
            ValueError: If no access URL is configured
            requests.HTTPError: If API request fails
        """
        if not self.base_url:
            raise ValueError("No access URL configured")
        
        try:
            logger.info(f"Fetching transactions from {start_date.date()} to {end_date.date()}")
            
            # SimpleFIN accepts start/end as Unix timestamps or date strings
            # Using Unix timestamps for clarity
            start_ts = int(start_date.timestamp())
            end_ts = int(end_date.timestamp())
            
            # Fetch accounts with transactions (include pending!)
            url = f"{self.base_url}/accounts"
            params = {
                'start-date': start_ts,
                'end-date': end_ts,
                'pending': 1  # Required to include pending transactions!
            }
            
            logger.info(f"SimpleFIN API Request: GET {url}")
            logger.info(f"SimpleFIN API Params: start-date={start_ts}, end-date={end_ts}, pending=1")
            
            response = self._session.get(url, params=params, auth=self.auth, timeout=90)
            
            logger.info(f"SimpleFIN API Response Status: {response.status_code}")
            logger.debug(f"SimpleFIN API Response Body: {response.text[:500]}...")
            
            response.raise_for_status()
            
            data = response.json()
            accounts = data.get('accounts', [])
            
            logger.info(f"SimpleFIN returned {len(accounts)} accounts")
            
            # Extract and normalize transactions
            all_transactions = []
            
            for account in accounts:
                account_id = account.get('id', '')
                account_name = account.get('name', 'Unknown Account')
                account_org = account.get('org', {})
                bank_name = account_org.get('name', 'Unknown Bank') if isinstance(account_org, dict) else 'Unknown Bank'
                
                # Normalize bank name to our standard format
                bank_code = self._normalize_bank_name(bank_name, account_name)
                
                transactions = account.get('transactions', [])
                logger.info(f"Account '{account_name}' ({bank_code}): {len(transactions)} transactions")
                
                # DEBUG: Log raw transactions to find missing deposits
                if len(transactions) > 0:
                    logger.debug(f"First transaction raw: {transactions[0]}")
                
                for trans in transactions:
                    # Parse transaction data
                    trans_id = trans.get('id', '')
                    description = trans.get('description', '')
                    amount = float(trans.get('amount', 0))
                    
                    # SimpleFIN convention: negative = expense/withdrawal, positive = income/deposit
                    # This matches standard banking convention - no inversion needed!
                    
                    # Parse date - handle pending transactions
                    posted = trans.get('posted', 0)
                    is_pending = (posted == 0)
                    
                    if is_pending:
                        # Pending transaction - use 'transacted' date
                        trans_date_ts = trans.get('transacted', int(datetime.now().timestamp()))
                        logger.debug(f"PENDING transaction found: {description[:40]}... amount={amount}")
                    else:
                        trans_date_ts = posted
                    
                    trans_date = datetime.fromtimestamp(trans_date_ts)
                    
                    # For pending transactions, don't filter by date strictly
                    # They might have future "transacted" dates
                    if not is_pending and not (start_date <= trans_date <= end_date):
                        continue
                    
                    # Create TransactionSchema
                    # Get category from SimpleFIN's extra field, or fallback to pattern matching
                    extra = trans.get('extra', {})
                    simplefin_category = extra.get('category') if isinstance(extra, dict) else None
                    
                    effective_account_type = account.get('type', 'unknown')
                    if effective_account_type == 'unknown':
                        # Use centralized inference from categorizer
                        from .categorizer import infer_account_type
                        effective_account_type = infer_account_type(account_name, bank_code)

                    # Prioritize local logic (now with smart Amount/Account checks)
                    local_category = categorize_transaction(
                        description, 
                        amount=amount, 
                        account_type=effective_account_type,
                        account_name=account_name,
                        user_rules=user_rules
                    )
                    
                    if local_category != 'Other':
                        category = local_category
                        cat_source = "Pattern"
                    else:
                        category = simplefin_category or 'Other'
                        cat_source = "API" if simplefin_category else "Fallback"
                    logger.debug(f"  → {description[:40]:40s} | ${amount:>9.2f} | {category:15s} ({cat_source})")
                    
                    transaction = TransactionSchema(
                        transaction_id=f"{account_id}_{trans_id}",  # Ensure uniqueness across accounts
                        transaction_hash=TransactionSchema.generate_hash(
                            date=trans_date,
                            amount=amount,
                            description=description,
                            bank=bank_code
                        ),
                        date=trans_date,
                        description=description,
                        amount=amount,
                        category=category,
                        bank=bank_code,
                        account_name=account_name,
                        account_mask=account_id[-4:] if len(account_id) >= 4 else account_id,
                        account_type=effective_account_type,  # Save inferred type
                        is_pending='true' if is_pending else 'false'
                    )
                    
                    all_transactions.append(transaction)
            
            logger.info(f"Fetched {len(all_transactions)} transactions from SimpleFIN")
            return all_transactions
            
        except requests.RequestException as e:
            logger.error(f"Failed to fetch transactions from SimpleFIN: {e}")
            raise
        except (ValueError, KeyError) as e:
            logger.error(f"Error parsing SimpleFIN response: {e}")
            raise
    
    def _normalize_bank_name(self, org_name: str, account_name: str) -> str:
        """
        Normalize bank name to our standard codes (BOFA, CITI, CHASE).
        
        Args:
            org_name: Organization name from SimpleFIN
            account_name: Account name from SimpleFIN
            
        Returns:
            Normalized bank code
        """
        combined = f"{org_name} {account_name}".lower()
        
        if 'chase' in combined or 'jpmorgan' in combined:
            return 'CHASE'
        elif 'bank of america' in combined or 'bofa' in combined:
            return 'BOFA'
        elif 'citi' in combined:
            return 'CITI'
        elif 'wells fargo' in combined:
            return 'WELLS_FARGO'
        else:
            # Return org name as-is, uppercased
            return org_name.upper().replace(' ', '_')[:20]
