"""Transaction collector service."""
from datetime import datetime, timedelta
from typing import List
import logging

from .simplefin_client import SimpleFINClient
from .database import Database
from .models import TransactionSchema

logger = logging.getLogger(__name__)


class TransactionCollector:
    """Service for collecting transactions from banks."""
    
    def __init__(self, settings_manager, database: Database):
        """Initialize transaction collector."""
        self.settings_manager = settings_manager
        self.database = database
        self.simplefin_client = None
        
        # Initialize SimpleFIN client if configured
        simplefin_settings = settings_manager.get_simplefin_settings()
        if simplefin_settings.access_url:
            self.simplefin_client = SimpleFINClient(simplefin_settings.access_url)
        else:
            logger.warning("SimpleFIN client not initialized - missing access URL")
    
    def determine_date_range(self) -> tuple[datetime, datetime]:
        """
        Determine the date range for fetching transactions.
        
        Strategy:
        - First run: fetch N months back (configurable via initial_sync_months setting)
        - Subsequent runs: fetch from start of current month (to capture updates to existing transactions)
        - Always fetch up to today
        
        This ensures that transaction updates (tips, pending->posted, etc.) are always captured.
        """
        end_date = datetime.now()
        
        last_transaction_date = self.database.get_last_transaction_date()
        
        if last_transaction_date:
            # Even if we have data, we should fetch the full window (e.g. 90 days)
            # to ensure we capture any changes to past transactions (tips, category changes, etc.)
            # and populate any gaps if the user changes the sync window setting.
            # SimpleFIN is fast enough to handle this.
            pass

        # Always calculate start date based on configured months back
        app_settings = self.settings_manager.get_app_settings()
        months_back = app_settings.initial_sync_months
        
        # Get first day of current month
        first_day_current_month = end_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        
        # Go back N months (e.g. 3 = Current Month + 3 Previous Months) to ensure full coverage
        start_date = first_day_current_month
        for _ in range(months_back): # inclusive of full previous months
            if start_date.month == 1:
                start_date = start_date.replace(year=start_date.year - 1, month=12)
            else:
                start_date = start_date.replace(month=start_date.month - 1)
        
        logger.info(f"Sync range: {months_back} months ({start_date.date()} to today)")
        
        return start_date, end_date
    
    def collect_transactions(self) -> dict:
        """
        Collect transactions from SimpleFIN and store in database.
        
        Returns:
            Dictionary with collection statistics
        """
        if not self.simplefin_client:
            logger.error("SimpleFIN client not initialized")
            return {
                'success': False,
                'error': 'SimpleFIN not configured',
                'added': 0,
                'updated': 0
            }
        
        try:
            # Determine date range
            start_date, end_date = self.determine_date_range()
            
            logger.info(f"Collecting transactions from {start_date.date()} to {end_date.date()}")
            
            # Sync Accounts Metadata first
            try:
                logger.info("Syncing accounts metadata...")
                accounts_data = self.simplefin_client.get_accounts()
                accounts_synced = self.database.sync_accounts(accounts_data)
                logger.info(f"Synced {accounts_synced} new/updated accounts")
            except Exception as e:
                logger.error(f"Failed to sync accounts metadata: {e}")
                # Continue to transactions even if account sync fails? 
                # Yes, but associated data might be missing if relying on it.
            
            # Load user-defined categorization rules
            user_rules = self.database.get_user_rules()
            logger.info(f"Loaded {len(user_rules)} user categorization rules")
            
            # Fetch transactions from SimpleFIN
            transactions = self.simplefin_client.get_transactions(start_date, end_date, user_rules=user_rules)
            
            if not transactions:
                logger.warning("No transactions fetched from SimpleFIN")
                return {
                    'success': True,
                    'added': 0,
                    'updated': 0,
                    'total_fetched': 0
                }
            
            # Add to database (with deduplication and update logic)
            added, updated = self.database.add_transactions_bulk(transactions)
            
            logger.info(f"Transaction collection complete: {added} added, {updated} updated")
            
            return {
                'success': True,
                'added': added,
                'updated': updated,
                'total_fetched': len(transactions),
                'date_range': {
                    'start': start_date.isoformat(),
                    'end': end_date.isoformat()
                }
            }
            
        except Exception as e:
            logger.error(f"Error collecting transactions: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e),
                'added': 0,
                'updated': 0
            }
    
    
    def collect_transactions_manual(self) -> dict:
        """
        Manually trigger transaction collection.
        This is the same as collect_transactions() for SimpleFIN.
        
        Returns:
            Dictionary with collection statistics
        """
        logger.info("Manual transaction collection triggered")
        return self.collect_transactions()

