"""OS-native secret storage abstraction for Gemini BYOK API keys (ADR-0005).

Hard security invariants:
- Never persist user LLM API keys in SQLite (`orbito.db` or `agent_checkpoints.db`).
- Never log raw API keys or include them in exception messages / REST payloads.
- Store credentials in Windows Credential Manager via `keyring` under
  service="Orbito", account="gemini_api_key".
"""

from __future__ import annotations

from typing import Protocol

import keyring
from keyring.errors import PasswordDeleteError

from orbito.shared.errors import OrbitoError

KEYRING_SERVICE_NAME = "Orbito"
GEMINI_API_KEY_ACCOUNT = "gemini_api_key"


class SecretStoreError(OrbitoError):
    """Raised when the host OS credential store cannot be accessed."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="secret_store_error", status_code=503)


class SecretStoreProtocol(Protocol):
    """Protocol allowing deterministic in-memory doubles in tests and CI."""

    def get_gemini_api_key(self) -> str | None: ...

    def set_gemini_api_key(self, api_key: str) -> None: ...

    def delete_gemini_api_key(self) -> None: ...


class KeyringSecretStore:
    """Windows Credential Manager (and OS keychain) backed secret store via `keyring`."""

    def __init__(
        self,
        *,
        service_name: str = KEYRING_SERVICE_NAME,
        account_name: str = GEMINI_API_KEY_ACCOUNT,
    ) -> None:
        self._service_name = service_name
        self._account_name = account_name

    def get_gemini_api_key(self) -> str | None:
        try:
            value = keyring.get_password(self._service_name, self._account_name)
        except Exception as exc:
            raise SecretStoreError(
                "Unable to read Gemini API key from the OS credential store."
            ) from exc
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None

    def set_gemini_api_key(self, api_key: str) -> None:
        cleaned = api_key.strip()
        try:
            keyring.set_password(self._service_name, self._account_name, cleaned)
        except Exception as exc:
            raise SecretStoreError(
                "Unable to save Gemini API key to the OS credential store."
            ) from exc

    def delete_gemini_api_key(self) -> None:
        try:
            keyring.delete_password(self._service_name, self._account_name)
        except PasswordDeleteError:
            # Deleting an already-absent key is idempotent.
            return
        except Exception as exc:
            raise SecretStoreError(
                "Unable to delete Gemini API key from the OS credential store."
            ) from exc


class InMemorySecretStore:
    """In-memory secret store for unit/integration tests without touching host OS keychain."""

    def __init__(self, initial_key: str | None = None) -> None:
        cleaned = initial_key.strip() if initial_key else None
        self._api_key: str | None = cleaned if cleaned else None

    def get_gemini_api_key(self) -> str | None:
        return self._api_key

    def set_gemini_api_key(self, api_key: str) -> None:
        cleaned = api_key.strip()
        self._api_key = cleaned if cleaned else None

    def delete_gemini_api_key(self) -> None:
        self._api_key = None


def mask_api_key(api_key: str | None) -> str | None:
    """Mask an API key for safe display (e.g. `AIza...7x9Q`), never returning the full secret."""
    if api_key is None:
        return None
    cleaned = api_key.strip()
    if not cleaned:
        return None
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def scrub_secret(text: str, secret: str | None) -> str:
    """Remove any accidental occurrence of a secret from error or diagnostic strings."""
    if not secret:
        return text
    cleaned = secret.strip()
    if not cleaned:
        return text
    return text.replace(cleaned, "[REDACTED]")
