"""Motor de política. Decide se um pedido pode seguir para o modelo. Não executa nada."""

from __future__ import annotations

import hmac
from dataclasses import dataclass

from agents.loader import AgentConfig
from policy.levels import SAFE_SIMULATION_CEILING, OperatingMode, RiskLevel


@dataclass(frozen=True)
class TaskInput:
    message: str
    risk_level: RiskLevel = RiskLevel.R0
    requests_execution: bool = False
    lab_authorization: str | None = None
    explicit_approval: bool = False
    backup_plan: str | None = None
    rollback_plan: str | None = None


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    risk_level: RiskLevel
    mode: OperatingMode
    reason: str
    agent_id: str

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "risk_level": self.risk_level.value,
            "mode": self.mode.value,
            "reason": self.reason,
            "agent_id": self.agent_id,
            "executed": False,
        }


class PolicyDenied(Exception):
    def __init__(self, decision: PolicyDecision):
        self.decision = decision
        super().__init__(decision.reason)


class PolicyEngine:
    """Avalia risco, modo e autorizações. O resultado nunca dispara execução no sistema."""

    def __init__(
        self,
        mode: OperatingMode = OperatingMode.SAFE_SIMULATION,
        lab_authorization_token: str = "",
    ):
        self.mode = mode
        self.lab_authorization_token = lab_authorization_token.strip()

    def evaluate(self, agent: AgentConfig, task: TaskInput) -> PolicyDecision:
        risk = task.risk_level
        if risk is RiskLevel.R4:
            return self._deny(agent, risk, "R4 é disruptivo ou fora de escopo e permanece bloqueado.")
        if task.requests_execution:
            if self.mode is OperatingMode.SAFE_SIMULATION:
                reason = "SAFE_SIMULATION bloqueia qualquer execução. A plataforma não executa comandos."
            else:
                reason = "A plataforma não executa comandos no sistema, em nenhum modo."
            return self._deny(agent, risk, reason)
        if self.mode is OperatingMode.SAFE_SIMULATION and risk.rank > SAFE_SIMULATION_CEILING.rank:
            return self._deny(agent, risk, "SAFE_SIMULATION só permite R0 e R1.")
        if risk.rank > agent.risk_max.rank:
            return self._deny(
                agent,
                risk,
                f"O agente {agent.id} aceita no máximo {agent.risk_max.value}.",
            )
        if risk is RiskLevel.R2:
            blocked = self._r2_block_reason(task)
            if blocked:
                return self._deny(agent, risk, blocked)
        if risk is RiskLevel.R3:
            blocked = self._r3_block_reason(task)
            if blocked:
                return self._deny(agent, risk, blocked)
        return PolicyDecision(
            allowed=True,
            risk_level=risk,
            mode=self.mode,
            reason="Pedido permitido pela política.",
            agent_id=agent.id,
        )

    def _r2_block_reason(self, task: TaskInput) -> str | None:
        if not self.lab_authorization_token:
            return "R2 exige autorização de laboratório configurada no servidor."
        presented = (task.lab_authorization or "").strip()
        if not presented:
            return "R2 exige autorização de laboratório."
        if not _secrets_equal(presented, self.lab_authorization_token):
            return "R2 exige autorização de laboratório válida."
        return None

    def _r3_block_reason(self, task: TaskInput) -> str | None:
        if task.explicit_approval is not True:
            return "R3 exige aprovação explícita."
        if not _filled(task.backup_plan):
            return "R3 exige plano de backup."
        if not _filled(task.rollback_plan):
            return "R3 exige plano de reversão."
        return None

    def _deny(self, agent: AgentConfig, risk: RiskLevel, reason: str) -> PolicyDecision:
        return PolicyDecision(
            allowed=False,
            risk_level=risk,
            mode=self.mode,
            reason=reason,
            agent_id=agent.id,
        )


def _filled(value: str | None) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _secrets_equal(presented: str, expected: str) -> bool:
    # compare_digest em str rejeita caractere fora de ASCII.
    return hmac.compare_digest(presented.encode("utf-8"), expected.encode("utf-8"))
