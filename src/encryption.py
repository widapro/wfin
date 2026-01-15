"""Encryption utilities for sensitive data."""
import os
from pathlib import Path
from cryptography.fernet import Fernet
import logging

logger = logging.getLogger(__name__)


class EncryptionService:
    """Service for encrypting and decrypting sensitive data."""
    
    def __init__(self, key_path: str = "data/.encryption_key"):
        """
        Initialize encryption service.
        
        Args:
            key_path: Path to encryption key file
        """
        self.key_path = Path(key_path)
        self.key = self._load_or_create_key()
        self.cipher = Fernet(self.key)
    
    def _load_or_create_key(self) -> bytes:
        """Load existing encryption key or create new one."""
        if self.key_path.exists():
            logger.info(f"Loading encryption key from {self.key_path}")
            with open(self.key_path, 'rb') as f:
                return f.read()
        else:
            logger.info(f"Generating new encryption key at {self.key_path}")
            key = Fernet.generate_key()
            
            # Ensure directory exists
            self.key_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Save key with restricted permissions
            with open(self.key_path, 'wb') as f:
                f.write(key)
            
            # Set file permissions to 600 (read/write for owner only)
            os.chmod(self.key_path, 0o600)
            
            logger.warning("⚠️  NEW ENCRYPTION KEY GENERATED - Back up this file!")
            return key
    
    def encrypt(self, data: str) -> str:
        """
        Encrypt string data.
        
        Args:
            data: Plain text string to encrypt
            
        Returns:
            Encrypted string (base64 encoded)
        """
        if not data:
            return ""
        
        encrypted_bytes = self.cipher.encrypt(data.encode())
        return encrypted_bytes.decode()
    
    def decrypt(self, encrypted_data: str) -> str:
        """
        Decrypt encrypted string data.
        
        Args:
            encrypted_data: Encrypted string (base64 encoded)
            
        Returns:
            Decrypted plain text string
        """
        if not encrypted_data:
            return ""
        
        try:
            decrypted_bytes = self.cipher.decrypt(encrypted_data.encode())
            return decrypted_bytes.decode()
        except Exception as e:
            logger.error(f"Failed to decrypt data: {e}")
            raise ValueError("Invalid encrypted data or encryption key changed")


# Global encryption service instance
_encryption_service = None


def get_encryption_service() -> EncryptionService:
    """Get global encryption service instance."""
    global _encryption_service
    if _encryption_service is None:
        _encryption_service = EncryptionService()
    return _encryption_service
