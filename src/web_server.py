"""FastAPI web server for transaction viewing."""
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from datetime import datetime
from typing import List
import logging
from pathlib import Path

from .database import Database
from .models import TransactionSchema, TransactionStats, AccountSchema
from .config import settings
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(title="WFin API")

# Mount static files
static_path = Path(__file__).parent.parent / "static"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

# Global database instance (will be initialized in main.py)
db: Database = None


def init_db(database: Database):
    """Initialize database for the web server."""
    global db
    db = database


def apply_account_settings(transactions: List) -> List:
    """Filter hidden accounts and apply custom names."""
    if not db: return transactions
    
    accounts = db.get_accounts()
    # Create map: (normalized_bank, mask) -> Account
    account_map = {}
    for acc in accounts:
        # Ensure we match against uppercase bank code and mask
        key = ((acc.normalized_bank or "").upper(), acc.mask)
        account_map[key] = acc
        
    visible_tx = []
    
    for t in transactions:
        bank = (t.bank or "").upper()
        mask = t.account_mask or ""
        
        acc = account_map.get((bank, mask))
        
        # Also try matching just by mask if bank is ambiguous? 
        # Risky. Let's stick to strict match first.
        
        if acc:
            if not acc.is_visible:
                continue
            
            # Apply renaming (modify object in place)
            if acc.custom_name:
                t.account_name = acc.custom_name
        
        visible_tx.append(t)
        
    return visible_tx


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the main HTML page."""
    html_path = Path(__file__).parent.parent / "static" / "index.html"
    
    if not html_path.exists():
        return HTMLResponse(content="<h1>Static files not found</h1>", status_code=500)
    
    return FileResponse(html_path)


@app.get("/api/transactions", response_model=List[TransactionSchema])
async def get_transactions(
    year: int = None,
    month: int = None,
    start_date: str = None,
    end_date: str = None,
    bank: str = None
):
    """
    Get transactions, filtered by month or date range.
    """
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    
    # Logic to include PENDING transactions if we are viewing the current period
    # Users expect pending transactions to appear even if their date is technically outside 
    # the strict month boundary (e.g. future dated or stuck in past)
    include_pending = False
    
    # Determine date range
    if start_date and end_date:
        try:
            s_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            e_date = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            # If dates don't have time, set to start/end of day
            if s_date.hour == 0 and s_date.minute == 0:
                s_date = s_date.replace(hour=0, minute=0, second=0)
            if e_date.hour == 0 and e_date.minute == 0:
                e_date = e_date.replace(hour=23, minute=59, second=59)
                
            transactions = db.get_transactions_date_range(s_date, e_date)
            
            # If end_date is in the future or today, include pending
            if e_date.date() >= datetime.now().date():
                include_pending = True
                
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format")
    else:
        # Default to current month or specified year/month
        now = datetime.now()
        year = year or now.year
        month = month or now.month
        transactions = db.get_transactions_by_month(year, month)
        
        # If viewing current month or future, include pending
        if year > now.year or (year == now.year and month >= now.month):
            include_pending = True
            
    if include_pending:
        pending_txs = db.get_pending_transactions()
        if pending_txs:
            # Merge with existing transactions, deduplicating by ID
            # Create a dict of existing IDs
            tx_map = {t.id: t for t in transactions}
            
            for p_tx in pending_txs:
                if p_tx.id not in tx_map:
                    transactions.append(p_tx)
                    
            # Re-sort by date descending
            transactions.sort(key=lambda t: t.date, reverse=True)
    
    # Filter by bank if specified
    if bank:
        transactions = [t for t in transactions if t.bank.upper() == bank.upper()]
    
    # Apply account settings (visibility and renaming)
    transactions = apply_account_settings(transactions)
    
    # Convert to schema
    result = [TransactionSchema.from_orm(t) for t in transactions]
    
    logger.info(f"Returned {len(result)} transactions" + (f" for bank={bank}" if bank else ""))
    return result


@app.get("/api/stats", response_model=TransactionStats)
async def get_stats(
    year: int = None, 
    month: int = None,
    start_date: str = None,
    end_date: str = None
):
    """
    Get transaction statistics for a period.
    """
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    # Determine date range
    period_label = ""
    if start_date and end_date:
        try:
            s_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            e_date = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            transactions = db.get_transactions_date_range(s_date, e_date)
            period_label = f"{s_date.strftime('%b %d')} - {e_date.strftime('%b %d')}"
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format")
    else:
        # Default to current month
        now = datetime.now()
        year = year or now.year
        month = month or now.month
        transactions = db.get_transactions_by_month(year, month)
        period_label = datetime(year, month, 1).strftime("%B")
    
    # Apply account settings (visibility and renaming)
    # This ensures excluded accounts don't contribute to stats
    transactions = apply_account_settings(transactions)
    
    # Calculate stats
    # Exclude internal transfers and credit card payments from totals
    excluded_categories = {'Payment', 'Transfer', 'Credit Card Payment'}
    
    def is_excluded(t):
        # Check if user manually excluded
        if hasattr(t, 'is_excluded') and t.is_excluded:
            return True
        # Exclude based on Category
        return t.category in excluded_categories
    
    total_spent = sum(t.amount for t in transactions 
                     if t.amount < 0 and not is_excluded(t))
    total_income = sum(t.amount for t in transactions 
                      if t.amount > 0 and not is_excluded(t))
    
    # Group by bank
    by_bank = {}
    for t in transactions:
        if t.bank not in by_bank:
            by_bank[t.bank] = 0
        by_bank[t.bank] += t.amount
    
    # Group by category
    by_category = {}
    for t in transactions:
        category = t.category or "Uncategorized"
        if category not in by_category:
            by_category[category] = 0
        by_category[category] += abs(t.amount)
    
    # Calculate Budget
    import calendar
    days_in_period = 30
    if start_date and end_date:
        try:
            s = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            e = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            days_in_period = (e - s).days + 1
        except:
            pass
    else:
        days_in_period = calendar.monthrange(year, month)[1]
    
    app_settings_obj = settings_manager.get_app_settings()
    monthly_budget = app_settings_obj.monthly_budget
    
    # Pro-rate budget: (Monthly / 30) * Days
    # Using 30 as standard denominator for "Monthly" rate
    target_budget = (monthly_budget / 30.0) * days_in_period
    budget_remaining = target_budget - abs(total_spent)

    return TransactionStats(
        total_transactions=len(transactions),
        total_spent=abs(total_spent),
        total_income=total_income,
        net=total_income - abs(total_spent), # Explicit Income - Spent as requested
        budget=target_budget,
        budget_remaining=budget_remaining,
        by_bank=by_bank,
        by_category=by_category,
        month=period_label,
        year=year or 0
    )


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    transaction_count = db.get_transaction_count() if db else 0
    return {
        "status": "healthy",
        "database": "connected" if db else "not initialized",
        "total_transactions": transaction_count
    }


@app.get("/api/metadata")
async def get_metadata():
    """Get metadata including available months for calendar."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    months = db.get_available_months()
    return {"available_months": months}


# Transaction sync endpoint
transaction_collector = None


def init_transaction_collector(collector):
    """Initialize transaction collector for web server."""
    global transaction_collector
    transaction_collector = collector


@app.post("/api/sync")
async def sync_transactions():
    """Trigger manual transaction sync from SimpleFIN."""
    global transaction_collector, settings_manager
    
    logger.info("=" * 50)
    logger.info("MANUAL SYNC TRIGGERED via /api/sync")
    logger.info("=" * 50)
    
    # Check if SimpleFIN is configured
    if not settings_manager:
        logger.error("Settings manager not initialized")
        raise HTTPException(status_code=500, detail="Settings manager not initialized")
    
    if not settings_manager.is_configured():
        logger.warning("SimpleFIN not configured")
        raise HTTPException(status_code=400, detail="SimpleFIN not configured. Please add your token in Settings.")
    
    # Get SimpleFIN settings for debugging
    simplefin_settings = settings_manager.get_simplefin_settings()
    logger.info(f"SimpleFIN Access URL configured: {'Yes' if simplefin_settings.access_url else 'No'}")
    
    # Initialize collector if needed
    if not transaction_collector:
        from .transaction_collector import TransactionCollector
        logger.info("Creating new TransactionCollector instance")
        transaction_collector = TransactionCollector(settings_manager, db)
    
    # Run collection
    try:
        logger.info("Starting SimpleFIN transaction collection...")
        result = transaction_collector.collect_transactions()
        logger.info(f"Collection result: {result}")
        return result
    except Exception as e:
        logger.error(f"Error during sync: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# Settings endpoints

settings_manager = None


def init_settings_manager(manager):
    """Initialize settings manager for web server."""
    global settings_manager
    settings_manager = manager


@app.get("/settings")
async def settings_page():
    """Serve the settings page."""
    html_path = Path(__file__).parent.parent / "static" / "settings.html"
    
    if not html_path.exists():
        return HTMLResponse(content="<h1>Settings page not found</h1>", status_code=404)
    
    return FileResponse(html_path)


@app.get("/api/settings/simplefin")
async def get_simplefin_settings():
    """Get SimpleFIN settings (access URL is masked)."""
    if settings_manager is None:
        raise HTTPException(status_code=500, detail="Settings manager not initialized")
    
    settings = settings_manager.get_simplefin_settings()
    
    # Mask access URL for security (show only if configured)
    return {
        "access_url": "https://bridge.simplefin.org/simplefin/***" if settings.access_url else "",
        "is_configured": settings_manager.is_configured()
    }


@app.post("/api/settings/simplefin")
async def save_simplefin_settings(settings: dict):
    """Save SimpleFIN settings."""
    if settings_manager is None:
        raise HTTPException(status_code=500, detail="Settings manager not initialized")
    
    try:
        from .models import SimpleFINSettingsSchema
        from .simplefin_client import SimpleFINClient
        
        # Get input from request
        input_value = settings.get('access_url', '').strip()
        
        if not input_value:
            raise HTTPException(status_code=400, detail="SimpleFIN Token is required")
        
        # SimpleFIN tokens are often Base64 encoded - try to decode
        import base64
        try:
            # Check if it looks like Base64 (no URL characters like :// or /)
            if not input_value.startswith('http') and '==' in input_value[-3:]:
                decoded = base64.b64decode(input_value).decode('utf-8')
                logger.info(f"Decoded Base64 token to URL")
                input_value = decoded
        except Exception as e:
            logger.debug(f"Token is not Base64 encoded: {e}")
        
        # Detect if it's a Setup Token (contains /claim/) or Access URL
        if '/claim/' in input_value:
            # This is a Setup Token - exchange it for Access URL
            logger.info("Detected SimpleFIN Setup Token, exchanging for Access URL...")
            try:
                access_url = SimpleFINClient.claim_access_url(input_value)
                logger.info("Successfully claimed SimpleFIN Access URL")
            except Exception as e:
                logger.error(f"Failed to claim Access URL from Setup Token: {e}")
                raise HTTPException(
                    status_code=400, 
                    detail=f"Failed to exchange Setup Token: {str(e)}. The token may be invalid or already used."
                )
        elif 'simplefin.org' in input_value or 'simplefin' in input_value:
            # This looks like a SimpleFIN URL - use it directly
            access_url = input_value
            logger.info(f"Using provided SimpleFIN URL directly")
        else:
            raise HTTPException(
                status_code=400, 
                detail="Invalid SimpleFIN URL. Please paste the Setup Token from SimpleFIN Bridge."
            )
        
        # Save the Access URL
        simplefin_settings = SimpleFINSettingsSchema(access_url=access_url)
        settings_manager.save_simplefin_settings(simplefin_settings)
        
        logger.info("SimpleFIN settings saved successfully")
        return {
            "success": True, 
            "message": "SimpleFIN configured successfully! Your Access URL has been saved."
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error saving SimpleFIN settings: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/settings/app")
async def get_app_settings():
    """Get application settings."""
    if settings_manager is None:
        raise HTTPException(status_code=500, detail="Settings manager not initialized")
    
    settings = settings_manager.get_app_settings()
    return {
        "collection_interval_hours": settings.collection_interval_hours,
        "log_level": settings.log_level,
        "initial_sync_months": settings.initial_sync_months,
        "monthly_budget": settings.monthly_budget
    }


@app.post("/api/settings/app")
async def save_app_settings(settings: dict):
    """Save application settings."""
    if settings_manager is None:
        raise HTTPException(status_code=500, detail="Settings manager not initialized")
    
    try:
        from .models import AppSettingsSchema
        
        app_settings = AppSettingsSchema(
            collection_interval_hours=settings.get('collection_interval_hours', 24),
            log_level=settings.get('log_level', 'INFO'),
            initial_sync_months=settings.get('initial_sync_months', 3),
            monthly_budget=settings.get('monthly_budget', 0.0)
        )
        
        settings_manager.save_app_settings(app_settings)
        
        return {"success": True, "message": "Application settings saved successfully"}
    except Exception as e:
        logger.error(f"Error saving app settings: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/accounts", response_model=List[AccountSchema])
async def get_accounts():
    """Get all accounts."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    accounts = db.get_accounts()
    return [AccountSchema.from_orm(a) for a in accounts]


@app.post("/api/accounts/{account_id}")
async def update_account(account_id: str, settings: dict):
    """Update account settings."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    custom_name = settings.get('custom_name')
    is_visible = settings.get('is_visible', True)
    
    try:
        db.update_account_settings(account_id, custom_name, is_visible)
        return {"success": True}
    except Exception as e:
        logger.error(f"Error updating account {account_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============ CATEGORY EDITING & TRANSACTION DETAILS ============

@app.get("/api/categories")
async def get_categories():
    """Get all known categories for dropdown."""
    # Predefined categories + any custom ones from user rules
    predefined = [
        "Food & Dining", "Groceries", "Shopping", "Transportation", "Gas & Fuel",
        "Utilities", "Phone & Internet", "Subscriptions", "Healthcare", "Health",
        "Fitness", "Entertainment", "Bars & Alcohol", "Travel", "Rent & Mortgage",
        "Home", "Income", "Refund", "Payment", "Transfer", "P2P & Online",
        "ATM", "Banking", "Investment", "Beauty", "Pets", "Kids Activities",
        "Hobbies", "Education & Childcare", "Online Shopping", "Other"
    ]
    return {"categories": sorted(set(predefined))}


@app.put("/api/transactions/{transaction_id}/category")
async def update_transaction_category(transaction_id: int, data: dict):
    """Update category of a transaction and optionally create a rule."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    category = data.get('category')
    create_rule = data.get('create_rule', False)
    
    if not category:
        raise HTTPException(status_code=400, detail="Category is required")
    
    try:
        # Get the transaction first (to get description for rule)
        t = db.get_transaction_by_id(transaction_id)
        if not t:
            raise HTTPException(status_code=404, detail="Transaction not found")
        
        # Update the transaction
        db.update_transaction_category(transaction_id, category)
        
        # Create user rule if requested
        if create_rule:
            # Determine direction based on transaction amount
            direction = 'income' if t.amount > 0 else 'expense'
            db.add_user_rule(t.description, category, direction=direction)
        
        return {"success": True, "category": category, "rule_created": create_rule}
    except Exception as e:
        logger.error(f"Error updating transaction category: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/transactions/{transaction_id}/exclude")
async def toggle_transaction_exclusion(transaction_id: int, data: dict):
    """Toggle exclusion status of a transaction."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    excluded = data.get('excluded', False)
    
    try:
        success = db.update_transaction_excluded(transaction_id, excluded)
        if not success:
            raise HTTPException(status_code=404, detail="Transaction not found")
        return {"success": True, "excluded": excluded}
    except Exception as e:
        logger.error(f"Error toggling exclusion: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/transactions/{transaction_id}/details")
async def get_transaction_details(transaction_id: int):
    """Get full transaction details with similar transactions."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    try:
        t = db.get_transaction_by_id(transaction_id)
        if not t:
            raise HTTPException(status_code=404, detail="Transaction not found")
        
        # Get similar transactions (same direction - expense/income)
        similar = db.get_similar_transactions(t.description, amount=t.amount, limit=5)
        # Exclude current transaction from similar
        similar = [s for s in similar if s.id != transaction_id][:4]
        
        return {
            "transaction": {
                "id": t.id,
                "transaction_id": t.transaction_id,
                "date": t.date.isoformat() if t.date else None,
                "description": t.description,
                "amount": t.amount,
                "category": t.category,
                "bank": t.bank,
                "account_name": t.account_name,
                "account_mask": t.account_mask,
                "account_type": t.account_type,
                "is_pending": t.is_pending,
                "is_excluded": bool(t.is_excluded) if hasattr(t, 'is_excluded') else False,
            },
            "similar": [
                {
                    "id": s.id,
                    "date": s.date.isoformat() if s.date else None,
                    "description": s.description,
                    "amount": s.amount,
                    "category": s.category,
                }
                for s in similar
            ]
        }
    except Exception as e:
        logger.error(f"Error getting transaction details: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/rules")
async def get_user_rules():
    """Get all user-defined categorization rules."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    rules = db.get_user_rules()
    return {
        "rules": [
            {
                "id": r.id,
                "pattern": r.pattern,
                "category": r.category,
                "direction": getattr(r, 'direction', 'both') or 'both',
                "is_active": bool(r.is_active),
                "created_at": r.created_at.isoformat() if r.created_at else None
            }
            for r in rules
        ]
    }



class RulePreviewRequest(BaseModel):
    pattern: str

@app.post("/api/rules/preview")
async def preview_rule(request: RulePreviewRequest):
    """Preview which transactions would match the given pattern."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
        
    try:
        # Fetch recent transactions to provide context (last 2000 should be sufficient)
        txs = db.get_transactions(limit=2000)
        
        matches = []
        import re
        try:
            regex = re.compile(request.pattern, re.IGNORECASE)
        except re.error:
            return JSONResponse(status_code=400, content={"detail": "Invalid regex pattern"})
            
        for t in txs:
            # Check description
            if regex.search(t.description):
                 matches.append({
                     "id": t.id,
                     "date": t.date,
                     "description": t.description,
                     "amount": t.amount,
                     "current_category": t.category
                 })
                 
        return {"matches": matches, "count": len(matches)}
    except Exception as e:
        logger.error(f"Error previewing rule: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/rules/{rule_id}")
async def update_rule(rule_id: int, data: dict):
    """Update rule fields (is_active, pattern, etc)."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    # Clean inputs
    if 'is_active' in data:
        data['is_active'] = 1 if data['is_active'] else 0
        
    success = db.update_user_rule(rule_id, data)
    if not success:
        raise HTTPException(status_code=404, detail="Rule not found")
        
    return {"success": True}


@app.post("/api/rules/{rule_id}/apply")
async def apply_rule(rule_id: int):
    """Apply rule to existing transactions."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    count = db.apply_user_rule(rule_id)
    return {"success": True, "affected_count": count}


@app.delete("/api/rules/{rule_id}")
async def delete_rule(rule_id: int):
    """Delete a rule."""
    if db is None:
        raise HTTPException(status_code=500, detail="Database not initialized")
    
    success = db.delete_user_rule(rule_id)
    if not success:
        raise HTTPException(status_code=404, detail="Rule not found")
        
    return {"success": True}

