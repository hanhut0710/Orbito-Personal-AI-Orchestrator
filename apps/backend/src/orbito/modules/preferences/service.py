"""Application service for singleton user preferences and OS-stored Gemini API keys."""

from __future__ import annotations

from typing import cast

from sqlalchemy.orm import Session

from orbito.modules.preferences.models import UserPreferences
from orbito.modules.preferences.repository import PreferencesRepository
from orbito.modules.preferences.schemas import (
    ApprovalMode,
    LlmApiKeyUpdate,
    UserPreferencesResponse,
    UserPreferencesUpdate,
)
from orbito.shared.clock import utc_now_iso
from orbito.shared.secrets import SecretStoreProtocol, mask_api_key


class PreferencesService:
    def __init__(
        self,
        session: Session,
        secret_store: SecretStoreProtocol | None = None,
    ) -> None:
        self._session = session
        self._repo = PreferencesRepository(session)
        self._secret_store = secret_store

    def _ensure_singleton(self) -> UserPreferences:
        prefs = self._repo.get_singleton()
        if prefs is None:
            prefs = self._repo.create_default()
            self._session.commit()
            self._session.refresh(prefs)
        return prefs

    def _to_response(self, prefs: UserPreferences) -> UserPreferencesResponse:
        raw_key = (
            self._secret_store.get_gemini_api_key() if self._secret_store is not None else None
        )
        return UserPreferencesResponse(
            id=prefs.id,
            llm_base_url=prefs.llm_base_url,
            llm_model=prefs.llm_model,
            llm_api_key_configured=bool(raw_key),
            llm_api_key_masked=mask_api_key(raw_key),
            timezone=prefs.timezone,
            work_day_start=prefs.work_day_start,
            work_day_end=prefs.work_day_end,
            default_approval_mode=cast(ApprovalMode, prefs.default_approval_mode),
            updated_at=prefs.updated_at,
        )

    def get_preferences(self) -> UserPreferencesResponse:
        prefs = self._ensure_singleton()
        return self._to_response(prefs)

    def update_preferences(self, payload: UserPreferencesUpdate) -> UserPreferencesResponse:
        prefs = self._repo.get_singleton()
        if prefs is None:
            prefs = self._repo.create_default()

        updates = payload.model_dump(exclude_unset=True)
        for field_name, value in updates.items():
            if value is not None:
                setattr(prefs, field_name, value)
        prefs.updated_at = utc_now_iso()

        self._session.commit()
        self._session.refresh(prefs)
        return self._to_response(prefs)

    def set_llm_api_key(self, payload: LlmApiKeyUpdate) -> UserPreferencesResponse:
        if self._secret_store is None:
            raise RuntimeError("SecretStoreProtocol is required to store an API key.")
        self._secret_store.set_gemini_api_key(payload.api_key)
        prefs = self._ensure_singleton()
        prefs.updated_at = utc_now_iso()
        self._session.commit()
        self._session.refresh(prefs)
        return self._to_response(prefs)

    def delete_llm_api_key(self) -> UserPreferencesResponse:
        if self._secret_store is None:
            raise RuntimeError("SecretStoreProtocol is required to delete an API key.")
        self._secret_store.delete_gemini_api_key()
        prefs = self._ensure_singleton()
        prefs.updated_at = utc_now_iso()
        self._session.commit()
        self._session.refresh(prefs)
        return self._to_response(prefs)
