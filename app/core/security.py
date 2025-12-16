"""
Security utilities for encryption and audit logging.

Provides:
- Fernet encryption for sensitive data at rest
- Audit logging for compliance and security monitoring
"""

import base64
import hashlib
from datetime import datetime
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class EncryptionService:
    """
    Fernet-based encryption service for sensitive data.

    Uses AES-128-CBC with HMAC-SHA256 for authenticated encryption.
    Key is derived from the encryption_key setting.
    """

    def __init__(self):
        settings = get_settings()
        self._fernet = None

        if settings.encryption_key:
            # Derive a valid Fernet key from the provided key
            # Fernet requires a 32-byte base64-encoded key
            key_bytes = hashlib.sha256(settings.encryption_key.encode()).digest()
            fernet_key = base64.urlsafe_b64encode(key_bytes)
            self._fernet = Fernet(fernet_key)

    @property
    def is_configured(self) -> bool:
        """Check if encryption is properly configured."""
        return self._fernet is not None

    def encrypt(self, plaintext: str) -> str:
        """
        Encrypt a string value.

        Args:
            plaintext: The string to encrypt

        Returns:
            Base64-encoded encrypted string

        Raises:
            RuntimeError: If encryption is not configured
        """
        if not self._fernet:
            raise RuntimeError("Encryption not configured. Set ENCRYPTION_KEY.")

        encrypted = self._fernet.encrypt(plaintext.encode())
        return encrypted.decode()

    def decrypt(self, ciphertext: str) -> str:
        """
        Decrypt an encrypted string.

        Args:
            ciphertext: Base64-encoded encrypted string

        Returns:
            Original plaintext string

        Raises:
            RuntimeError: If encryption is not configured
            ValueError: If decryption fails (invalid token or key)
        """
        if not self._fernet:
            raise RuntimeError("Encryption not configured. Set ENCRYPTION_KEY.")

        try:
            decrypted = self._fernet.decrypt(ciphertext.encode())
            return decrypted.decode()
        except InvalidToken:
            raise ValueError("Failed to decrypt: invalid token or wrong key")

    def encrypt_dict(self, data: dict, fields: list[str]) -> dict:
        """
        Encrypt specific fields in a dictionary.

        Args:
            data: Dictionary containing data
            fields: List of field names to encrypt

        Returns:
            New dictionary with specified fields encrypted
        """
        result = data.copy()
        for field in fields:
            if field in result and result[field] is not None:
                result[field] = self.encrypt(str(result[field]))
        return result

    def decrypt_dict(self, data: dict, fields: list[str]) -> dict:
        """
        Decrypt specific fields in a dictionary.

        Args:
            data: Dictionary containing encrypted data
            fields: List of field names to decrypt

        Returns:
            New dictionary with specified fields decrypted
        """
        result = data.copy()
        for field in fields:
            if field in result and result[field] is not None:
                try:
                    result[field] = self.decrypt(result[field])
                except ValueError:
                    # Field might not be encrypted, leave as-is
                    pass
        return result


# Singleton instance
_encryption_service: EncryptionService | None = None


def get_encryption_service() -> EncryptionService:
    """Get the singleton encryption service instance."""
    global _encryption_service
    if _encryption_service is None:
        _encryption_service = EncryptionService()
    return _encryption_service


def hash_for_audit(value: str) -> str:
    """
    Create a one-way hash for audit logging.

    Use this for logging sensitive values like IPs without storing
    the actual value.

    Args:
        value: The value to hash

    Returns:
        SHA-256 hash of the value (first 16 chars)
    """
    return hashlib.sha256(value.encode()).hexdigest()[:16]


def mask_email(email: str) -> str:
    """
    Mask an email address for logging.

    Example: john.doe@example.com -> j***e@example.com
    """
    if not email or "@" not in email:
        return "***"

    local, domain = email.rsplit("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "***"
    else:
        masked_local = local[0] + "***" + local[-1]

    return f"{masked_local}@{domain}"


def mask_ip(ip: str) -> str:
    """
    Mask an IP address for logging.

    Example: 192.168.1.100 -> 192.168.xxx.xxx
    """
    if not ip:
        return "unknown"

    parts = ip.split(".")
    if len(parts) == 4:  # IPv4
        return f"{parts[0]}.{parts[1]}.xxx.xxx"
    elif ":" in ip:  # IPv6
        return ip[:ip.find(":", 4)] + ":xxxx:xxxx"
    return "unknown"
