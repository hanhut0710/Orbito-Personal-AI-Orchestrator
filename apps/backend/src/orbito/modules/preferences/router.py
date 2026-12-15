"""FastAPI router for singleton user preferences and Gemini API key management (ADR-0005)."""

from __future__ import annotations

from fastapi import APIRouter

from orbito.modules.preferences.schemas import (
    LlmApiKeyUpdate,
    UserPreferencesResponse,
    UserPreferencesUpdate,
)
from orbito.modules.preferences.service import PreferencesService
from orbito.shared.dependencies import DbSession, SecretStoreDep

router = APIRouter(prefix="/api/v1/preferences", tags=["preferences"])


@router.get("", response_model=UserPreferencesResponse)
def get_preferences(
    session: DbSession,
    secret_store: SecretStoreDep,
) -> UserPreferencesResponse:
    return PreferencesService(session, secret_store).get_preferences()


@router.patch("", response_model=UserPreferencesResponse)
def update_preferences(
    payload: UserPreferencesUpdate,
    session: DbSession,
    secret_store: SecretStoreDep,
) -> UserPreferencesResponse:
    return PreferencesService(session, secret_store).update_preferences(payload)


@router.put("/llm-api-key", response_model=UserPreferencesResponse)
def set_llm_api_key(
    payload: LlmApiKeyUpdate,
    session: DbSession,
    secret_store: SecretStoreDep,
) -> UserPreferencesResponse:
    return PreferencesService(session, secret_store).set_llm_api_key(payload)


@router.delete("/llm-api-key", response_model=UserPreferencesResponse)
def delete_llm_api_key(
    session: DbSession,
    secret_store: SecretStoreDep,
) -> UserPreferencesResponse:
    return PreferencesService(session, secret_store).delete_llm_api_key()
