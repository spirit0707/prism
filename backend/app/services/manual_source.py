from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Source


MANUAL_SOURCE_NAME = "Ручной импорт"


def get_or_create_manual_source(session: Session) -> Source:
    source = session.execute(
        select(Source).where(Source.type == "manual").limit(1)
    ).scalar_one_or_none()
    if source is not None:
        return source
    source = Source(name=MANUAL_SOURCE_NAME, url=None, type="manual", enabled=True, config={})
    session.add(source)
    session.flush()
    return source
