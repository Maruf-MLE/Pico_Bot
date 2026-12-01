"""
QR Login Session Store — in-memory, thread-safe, auto-expiring.

A QR session has 3 states:
  pending  → QR shown on desktop, phone hasn't scanned yet
  scanned  → Phone scanned, Google OAuth in progress
  confirmed → Phone completed Google login; desktop can proceed

Session TTL: 5 minutes (300 seconds).
Expired sessions are lazily cleaned on every write.
"""

import uuid
import time
import threading
from dataclasses import dataclass, field
from typing import Optional
from enum import Enum


class QRStatus(str, Enum):
    PENDING   = "pending"
    SCANNED   = "scanned"
    CONFIRMED = "confirmed"
    EXPIRED   = "expired"


@dataclass
class QRSession:
    session_id: str
    created_at: float          = field(default_factory=time.time)
    status: QRStatus           = QRStatus.PENDING
    # Filled once phone completes Google OAuth:
    access_token: Optional[str]  = None
    refresh_token: Optional[str] = None
    user_email: Optional[str]    = None
    user_name: Optional[str]     = None
    avatar_url: Optional[str]    = None

    TTL: float = 300.0  # 5 minutes

    def is_expired(self) -> bool:
        return (time.time() - self.created_at) > self.TTL


class QRSessionStore:
    """Thread-safe in-memory store for QR login sessions."""

    def __init__(self) -> None:
        self._store: dict[str, QRSession] = {}
        self._lock = threading.Lock()

    # ── Public API ────────────────────────────────────────────────────────────

    def create(self) -> QRSession:
        self._purge_expired()
        session = QRSession(session_id=str(uuid.uuid4()))
        with self._lock:
            self._store[session.session_id] = session
        return session

    def get(self, session_id: str) -> Optional[QRSession]:
        with self._lock:
            s = self._store.get(session_id)
        if s is None:
            return None
        if s.is_expired():
            self._delete(session_id)
            return None
        return s

    def mark_scanned(self, session_id: str) -> bool:
        """Phone scanned the QR — update status to scanned."""
        s = self.get(session_id)
        if s is None or s.status != QRStatus.PENDING:
            return False
        with self._lock:
            s.status = QRStatus.SCANNED
        return True

    def confirm(
        self,
        session_id: str,
        access_token: str,
        refresh_token: str,
        user_email: str,
        user_name: Optional[str],
        avatar_url: Optional[str],
    ) -> bool:
        """Phone completed Google OAuth — store tokens so desktop can pick them up."""
        s = self.get(session_id)
        if s is None or s.status not in (QRStatus.PENDING, QRStatus.SCANNED):
            return False
        with self._lock:
            s.status        = QRStatus.CONFIRMED
            s.access_token  = access_token
            s.refresh_token = refresh_token
            s.user_email    = user_email
            s.user_name     = user_name
            s.avatar_url    = avatar_url
        return True

    def delete(self, session_id: str) -> None:
        self._delete(session_id)

    # ── Internal ──────────────────────────────────────────────────────────────

    def _delete(self, session_id: str) -> None:
        with self._lock:
            self._store.pop(session_id, None)

    def _purge_expired(self) -> None:
        with self._lock:
            expired = [sid for sid, s in self._store.items() if s.is_expired()]
            for sid in expired:
                del self._store[sid]


# Single app-wide instance — imported everywhere
qr_store = QRSessionStore()
