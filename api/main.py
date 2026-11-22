"""API HTTP do Cyber Sentinel AI."""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from agents.loader import AgentNotFound, load_agents
from api.schemas import AgentSummary, HealthResponse, ProviderStatus, TaskRequest, TaskResponse
from api.service import TaskService
from db.store import MemoryAuditStore, SqlAuditStore
from policy.engine import PolicyDenied, PolicyEngine, TaskInput
from providers.factory import build_registry
from router.router import ProviderRouter, RouterError
from settings import Settings, get_settings

logger = logging.getLogger("cybersentinel.api")
SERVICE_NAME = "cyber-sentinel-ai"


def create_app(settings: Settings | None = None, registry=None, audit=None) -> FastAPI:
    settings = settings or get_settings()
    registry = registry or build_registry(settings)
    agents = load_agents(settings.agents_dir)
    policy = PolicyEngine(
        mode=settings.operating_mode,
        lab_authorization_token=settings.lab_authorization_token,
    )
    store = audit if audit is not None else _build_audit(settings)
    service = TaskService(agents, policy, ProviderRouter(registry), store)

    app = FastAPI(
        title="Cyber Sentinel AI",
        version="0.1.0",
        summary="Plataforma defensiva e educacional do CyberLab Academy.",
    )
    app.state.settings = settings
    app.state.service = service
    app.state.registry = registry
    app.state.agents = agents

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service=SERVICE_NAME,
            mode=settings.operating_mode,
            execution_enabled=False,
        )

    @app.get("/agents", response_model=list[AgentSummary])
    def list_agents() -> list[AgentSummary]:
        return [AgentSummary(**agent.summary()) for agent in agents.values()]

    @app.get("/providers", response_model=list[ProviderStatus])
    def list_providers() -> list[ProviderStatus]:
        return [ProviderStatus(**item) for item in registry.status()]

    @app.post("/agents/{agent_id}/tasks", response_model=TaskResponse)
    def run_task(agent_id: str, body: TaskRequest) -> TaskResponse:
        result = service.run(agent_id, _to_task(body))
        return TaskResponse(**result.to_dict())

    @app.exception_handler(PolicyDenied)
    def policy_denied(_request, exc: PolicyDenied):
        return JSONResponse(status_code=403, content={"detail": exc.decision.to_dict()})

    @app.exception_handler(AgentNotFound)
    def agent_missing(_request, exc: AgentNotFound):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(RouterError)
    def providers_failed(_request, exc: RouterError):
        return JSONResponse(status_code=502, content={"detail": exc.to_dict()})

    return app


def _to_task(body: TaskRequest) -> TaskInput:
    return TaskInput(
        message=body.message,
        risk_level=body.risk_level,
        requests_execution=body.requests_execution,
        lab_authorization=body.lab_authorization,
        explicit_approval=body.explicit_approval,
        backup_plan=body.backup_plan,
        rollback_plan=body.rollback_plan,
    )


def _build_audit(settings: Settings):
    if not settings.use_database:
        return MemoryAuditStore()
    if not settings.database_url.strip():
        raise RuntimeError("CYBERSENTINEL_USE_DB exige DATABASE_URL.")
    from sqlalchemy import create_engine

    engine = create_engine(settings.database_url, pool_pre_ping=True)
    logger.info("audit_database_enabled")
    return SqlAuditStore(engine)


app = create_app()
