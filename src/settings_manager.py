"""Settings manager for loading configuration from database."""
from typing import Optional
import logging

from .database import Database
from .encryption import get_encryption_service
from .models import SimpleFINSettingsSchema, AppSettingsSchema

logger = logging.getLogger(__name__)


class SettingsManager:
    """Manager for application settings stored in database."""
    
    def __init__(self, database: Database):
        """Initialize settings manager."""
        self.db = database
        self.encryption = get_encryption_service()
    
    def get_simplefin_settings(self) -> SimpleFINSettingsSchema:
        """Get SimpleFIN settings from database."""
        try:
            access_url = self._get_decrypted('simplefin_access_url') or ""
            return SimpleFINSettingsSchema(access_url=access_url)
        except Exception as e:
            logger.error(f"Error loading SimpleFIN settings: {e}")
            return SimpleFINSettingsSchema()
    
    def save_simplefin_settings(self, settings: SimpleFINSettingsSchema):
        """Save SimpleFIN settings to database."""
        if settings.access_url:
            self._set_encrypted('simplefin_access_url', settings.access_url)
            logger.info("SimpleFIN settings saved successfully")
    
    def get_app_settings(self) -> AppSettingsSchema:
        """Get application general settings."""
        try:
            interval = self._get_plain('collection_interval_hours')
            log_level = self._get_plain('log_level')
            sync_months = self._get_plain('initial_sync_months')
            budget = self._get_plain('monthly_budget')
            
            return AppSettingsSchema(
                collection_interval_hours=int(interval) if interval else 24,
                log_level=log_level or "INFO",
                initial_sync_months=int(sync_months) if sync_months else 3,
                monthly_budget=float(budget) if budget else 0.0
            )
        except Exception as e:
            logger.error(f"Error loading app settings: {e}")
            return AppSettingsSchema()
            
    def save_app_settings(self, settings: AppSettingsSchema):
        """Save application general settings."""
        self._set_plain('collection_interval_hours', str(settings.collection_interval_hours))
        self._set_plain('log_level', settings.log_level)
        self._set_plain('initial_sync_months', str(settings.initial_sync_months))
        self._set_plain('monthly_budget', str(settings.monthly_budget))
        logger.info("Application settings saved successfully")
    
    def is_configured(self) -> bool:
        """Check if SimpleFIN is configured."""
        settings = self.get_simplefin_settings()
        return bool(settings.access_url)
    
    def _get_encrypted(self, key: str) -> Optional[str]:
        """Get and decrypt a setting value."""
        encrypted_value = self.db.get_setting(key)
        if encrypted_value:
            try:
                return self.encryption.decrypt(encrypted_value)
            except Exception as e:
                logger.error(f"Failed to decrypt setting '{key}': {e}")
                return None
        return None
    
    def _get_decrypted(self, key: str) -> Optional[str]:
        """Alias for _get_encrypted for clarity."""
        return self._get_encrypted(key)
    
    def _get_plain(self, key: str) -> Optional[str]:
        """Get a plain text setting value."""
        return self.db.get_setting(key)
    
    def _set_encrypted(self, key: str, value: str):
        """Encrypt and save a setting value."""
        if value:
            encrypted_value = self.encryption.encrypt(value)
            self.db.set_setting(key, encrypted_value, is_encrypted=True)
    
    def _set_plain(self, key: str, value: str):
        """Save a plain text setting value."""
        if value:
            self.db.set_setting(key, value, is_encrypted=False)
