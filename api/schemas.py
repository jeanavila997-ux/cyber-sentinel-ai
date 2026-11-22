"""Modelos HTTP. execution_enabled e executed permanecem falsos."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from policy.levels import OperatingMode, RiskLevel


class HealthResponse(BaseModel):
    status: str
    service: str
    mode: OperatingMode
    execution_enabled: bool

    @field_validator("execution_enabled")
    @classmethod
    def execution_stays_off(cls, value: bool) -> bool:
        if value is not False:
            raise ValueError("execution_enabled deve ser falso")
        return value


class AgentSummary(BaseModel):
    id: str
    description: str
    risk_max: RiskLevel
    primary_provider: str
    fallback_providers: list[str]


class ProviderStatus(BaseModel):
    id: str
    configured: bool
    default_model: str
    missing: list[str]


class TaskRequest(BaseModel):
    message: str = Field(min_length=1, max_length=16000)
    risk_level: RiskLevel = RiskLevel.R0
    requests_execution: bool = False
    lab_authorization: str | None = None
    explicit_approval: bool = False
    backup_plan: str | None = None
    rollback_plan: str | None = None


class TaskResponse(BaseModel):
    agent_id: str
    content: str
    provider: str
    model: str
    risk_level: RiskLevel
    mode: OperatingMode
    executed: bool
    attempted_providers: list[str]
    policy: dict

    @field_validator("executed")
    @classmethod
    def never_executed(cls, value: bool) -> bool:
        if value is not False:
            raise ValueError("executed deve ser falso")
        return value
