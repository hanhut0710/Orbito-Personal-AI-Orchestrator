"""Application service for singleton user preferences."""

from __future__ import annotations

from sqlalchemy.orm import Session

from orbito.modules.preferences.repository import PreferencesRepository
from orbito.modules.preferences.schemas import UserPreferencesResponse, UserPreferencesUpdate
from orbito.shared.clock import utc_now_iso


class PreferencesService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = PreferencesRepository(session)

    def get_preferences(self) -> UserPreferencesResponse:
        prefs = self._repo.get_singleton()
        if prefs is None:
            prefs = self._repo.create_default()
            self._session.commit()
            self._session.refresh(prefs)
        return UserPreferencesResponse.model_validate(prefs)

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
        return UserPreferencesResponse.model_validate(prefs)
