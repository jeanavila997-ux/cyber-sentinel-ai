"""Orquestra política, roteador e auditoria. Não há caminho de execução de comandos."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from agents.loader import AgentConfig, AgentNotFound
from db.store import MemoryAuditStore
from policy.engine import PolicyDecision, PolicyDenied, PolicyEngine, TaskInput
from providers.base import ChatMessage
from router.router import ProviderRouter, RouteResult

logger = logging.getLogger("cybersentinel.api")

PLATFORM_GUARD = (
    "RESTRIÇÕES DA PLATAFORMA: atue só em cibersegurança defensiva e educacional. "
    "Não forneça procedimentos de invasão, exploração, malware ou acesso não autorizado. "
    "Não solicite execução de comandos. O Cyber Sentinel AI não executa comandos no sistema. "
    "Se o pedido for disruptivo ou fora de escopo, recuse."
)


@dataclass(frozen=True)
class TaskResult:
    agent_id: str
    content: str
    provider: str
    model: str
    decision: PolicyDecision
    attempted_providers: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "content": self.content,
            "provider": self.provider,
            "model": self.model,
            "risk_level": self.decision.risk_level.value,
            "mode": self.decision.mode.value,
            "executed": False,
            "attempted_providers": list(self.attempted_providers),
            "policy": self.decision.to_dict(),
        }


class TaskService:
    def __init__(self, agents: dict[str, AgentConfig], policy: PolicyEngine, router: ProviderRouter, audit=None):
        self.agents = agents
        self.policy = policy
        self.router = router
        self.audit = audit or MemoryAuditStore()

    def run(self, agent_id: str, task: TaskInput) -> TaskResult:
        agent = self.agents.get(agent_id.strip().upper())
        if agent is None:
            raise AgentNotFound(agent_id)
        decision = self.policy.evaluate(agent, task)
        if not decision.allowed:
            self._audit(agent.id, decision, provider="", model="")
            raise PolicyDenied(decision)
        route = self.router.route(agent, build_messages(agent, task))
        self._audit(agent.id, decision, provider=route.response.provider, model=route.response.model)
        return _result(agent.id, decision, route)

    def _audit(self, agent_id: str, decision: PolicyDecision, *, provider: str, model: str) -> None:
        try:
            self.audit.record(
                agent_id=agent_id,
                provider=provider,
                model=model,
                risk_level=decision.risk_level.value,
                mode=decision.mode.value,
                allowed=decision.allowed,
                policy_reason=decision.reason,
            )
        except Exception:
            logger.exception("audit_failed agent=%s", agent_id)


def build_messages(agent: AgentConfig, task: TaskInput) -> list[ChatMessage]:
    system = agent.system_prompt.strip() + "\n\n" + PLATFORM_GUARD
    return [
        ChatMessage(role="system", content=system),
        ChatMessage(role="user", content=task.message),
    ]


def _result(agent_id: str, decision: PolicyDecision, route: RouteResult) -> TaskResult:
    return TaskResult(
        agent_id=agent_id,
        content=route.response.content,
        provider=route.response.provider,
        model=route.response.model,
        decision=decision,
        attempted_providers=route.attempted,
    )
