"""FastAPI router for singleton user preferences."""

from __future__ import annotations

from fastapi import APIRouter

from orbito.modules.preferences.schemas import UserPreferencesResponse, UserPreferencesUpdate
from orbito.modules.preferences.service import PreferencesService
from orbito.shared.dependencies import DbSession

router = APIRouter(prefix="/api/v1/preferences", tags=["preferences"])


@router.get("", response_model=UserPreferencesResponse)
def get_preferences(session: DbSession) -> UserPreferencesResponse:
    return PreferencesService(session).get_preferences()


@router.patch("", response_model=UserPreferencesResponse)
def update_preferences(
    payload: UserPreferencesUpdate,
    session: DbSession,
) -> UserPreferencesResponse:
    return PreferencesService(session).update_preferences(payload)
