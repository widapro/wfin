"""Main application entry point."""
import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path
from contextlib import asynccontextmanager

import uvicorn
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from src.config import settings as env_settings
from src.database import Database
from src.settings_manager import SettingsManager
from src.transaction_collector import TransactionCollector
from src.web_server import app, init_db, init_settings_manager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('app.log')
    ]
)

logger = logging.getLogger(__name__)

# Global instances
db: Database = None
settings_manager: SettingsManager = None
collector: TransactionCollector = None
scheduler: AsyncIOScheduler = None


def scheduled_collection():
    """Scheduled task to collect transactions."""
    try:
        logger.info("Starting scheduled transaction collection")
        
        # Check if Plaid is configured
        if not settings_manager.is_configured():
            logger.warning("Plaid not configured - skipping collection")
            return
        
        result = collector.collect_transactions()
        logger.info(f"Scheduled collection completed: {result}")
    except Exception as e:
        logger.error(f"Error in scheduled collection: {e}", exc_info=True)


def get_collection_interval() -> int:
    """Get collection interval from settings or default."""
    try:
        app_settings = settings_manager.get_app_settings()
        return app_settings.collection_interval_hours
    except:
        return 24


@asynccontextmanager
async def lifespan(app):
    """Lifespan context manager for FastAPI app."""
    global db, settings_manager, collector, scheduler
    
    # Startup
    logger.info("="*60)
    logger.info("Credit Card Transaction Collector")
    logger.info("="*60)
    logger.info("Starting application...")
    
    # Initialize database
    db = Database(env_settings.database_path)
    init_db(db)
    logger.info(f"Database initialized with {db.get_transaction_count()} existing transactions")
    
    # Initialize settings manager
    settings_manager = SettingsManager(db)
    init_settings_manager(settings_manager)
    logger.info("Settings manager initialized")
    
    # Check if SimpleFIN is configured
    if settings_manager.is_configured():
        logger.info("SimpleFIN is configured")
        
        # Initialize collector
        collector = TransactionCollector(settings_manager, db)
        
        # Run initial collection
        try:
            logger.info("Running initial transaction collection...")
            result = collector.collect_transactions()
            logger.info(f"Initial collection completed: {result}")
        except Exception as e:
            logger.error(f"Error in initial collection: {e}", exc_info=True)
        
        # Start scheduler
        scheduler = AsyncIOScheduler()
        interval_hours = get_collection_interval()
        scheduler.add_job(
            scheduled_collection,
            trigger=IntervalTrigger(hours=interval_hours),
            id='transaction_collection',
            name='Collect transactions from banks',
            replace_existing=True
        )
        scheduler.start()
        logger.info(f"Scheduler started - will collect transactions every {interval_hours} hours")
    else:
        logger.warning("SimpleFIN not configured - skipping transaction collection")
        logger.warning("Please configure SimpleFIN at http://localhost:80/settings")
    
    logger.info("Web server ready at http://localhost:80")
    logger.info("="*60)
    
    yield
    
    # Shutdown
    logger.info("Shutting down application...")
    if scheduler:
        scheduler.shutdown()
    logger.info("Application shutdown complete")


# Update app with lifespan
app.router.lifespan_context = lifespan


def main():
    """Run the web server."""
    # Run uvicorn server
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=80,
        log_level="info",
        access_log=True
    )


if __name__ == "__main__":
    main()

