"""Repositórios de auditoria em memória e em SQLAlchemy."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import AuditEvent, Base


@dataclass(frozen=True)
class AuditRecord:
    agent_id: str
    provider: str
    model: str
    risk_level: str
    mode: str
    allowed: bool
    policy_reason: str
    created_at: datetime


class MemoryAuditStore:
    def __init__(self):
        self._records: list[AuditRecord] = []

    def record(
        self,
        *,
        agent_id: str,
        provider: str,
        model: str,
        risk_level: str,
        mode: str,
        allowed: bool,
        policy_reason: str,
    ) -> AuditRecord:
        item = AuditRecord(
            agent_id=agent_id,
            provider=provider,
            model=model,
            risk_level=risk_level,
            mode=mode,
            allowed=allowed,
            policy_reason=policy_reason,
            created_at=datetime.now(timezone.utc),
        )
        self._records.append(item)
        return item

    def recent(self, limit: int = 20) -> list[AuditRecord]:
        return list(reversed(self._records[-limit:]))


class SqlAuditStore:
    def __init__(self, engine):
        self.engine = engine
        Base.metadata.create_all(engine)

    def record(
        self,
        *,
        agent_id: str,
        provider: str,
        model: str,
        risk_level: str,
        mode: str,
        allowed: bool,
        policy_reason: str,
    ) -> AuditRecord:
        event = AuditEvent(
            agent_id=agent_id,
            provider=provider,
            model=model,
            risk_level=risk_level,
            mode=mode,
            allowed=allowed,
            policy_reason=policy_reason,
        )
        with Session(self.engine) as session:
            session.add(event)
            session.commit()
            session.refresh(event)
            return _from_row(event)

    def recent(self, limit: int = 20) -> list[AuditRecord]:
        with Session(self.engine) as session:
            rows = session.scalars(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)).all()
        return [_from_row(row) for row in rows]


def _from_row(event: AuditEvent) -> AuditRecord:
    created = event.created_at or datetime.now(timezone.utc)
    return AuditRecord(
        agent_id=event.agent_id,
        provider=event.provider,
        model=event.model,
        risk_level=event.risk_level,
        mode=event.mode,
        allowed=event.allowed,
        policy_reason=event.policy_reason,
        created_at=created,
    )
