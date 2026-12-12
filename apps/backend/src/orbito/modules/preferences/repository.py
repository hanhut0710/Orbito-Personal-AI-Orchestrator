"""Persistence repository for singleton user_preferences."""

from __future__ import annotations

from sqlalchemy.orm import Session

from orbito.modules.preferences.models import UserPreferences


class PreferencesRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_singleton(self) -> UserPreferences | None:
        return self._session.get(UserPreferences, 1)

    def create_default(self) -> UserPreferences:
        prefs = UserPreferences(id=1)
        self._session.add(prefs)
        self._session.flush()
        return prefs
