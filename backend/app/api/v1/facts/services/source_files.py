"""
File:    app/api/v1/facts/services/source_files.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Recognises a file by its content, so another name does not make it a new file.
"""
from datetime import datetime
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SourceFile


def save_file(session: Session, data: bytes, name: str, kind: str, by: str, now: datetime) -> tuple[SourceFile, bool]:
    """Returns the file, and if CLEM already had it."""
    fingerprint = sha256(data).hexdigest()
    known = session.scalar(select(SourceFile).where(SourceFile.fingerprint == fingerprint))
    if known:
        return known, True
    file = SourceFile(fingerprint=fingerprint, name=name[:200], format=kind[:20], loaded_by=by, loaded_at=now)
    session.add(file)
    session.flush()
    return file, False


def list_files(session: Session) -> list[dict]:
    """The newest first. A file of an earlier demo day is gone, but one with accounts or history stays."""
    return [{"id": f.id, "name": f.name, "format": f.format, "loaded_by": f.loaded_by, "loaded_at": f.loaded_at,
             "fingerprint": f.fingerprint, "rows": f.rows_read, "loaded": f.rows_loaded,
             "quarantined": f.rows_quarantined}
            for f in session.scalars(select(SourceFile).order_by(SourceFile.id.desc()).limit(100))]
