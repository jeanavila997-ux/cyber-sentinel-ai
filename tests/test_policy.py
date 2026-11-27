"""Política de risco. R4 e execução permanecem bloqueados."""

from __future__ import annotations

import pytest

from agents.loader import AgentConfig
from policy.engine import PolicyEngine, TaskInput
from policy.levels import OperatingMode, RiskLevel


def _agent(risk_max: RiskLevel, agent_id: str = "DEFENDER") -> AgentConfig:
    return AgentConfig(
        id=agent_id,
        description="Cibersegurança defensiva.",
        system_prompt="Você atua somente em cibersegurança defensiva.",
        risk_max=risk_max,
        primary_provider="ollama",
        fallback_providers=("openai",),
    )


def _task(risk: RiskLevel, **kwargs) -> TaskInput:
    return TaskInput(message="Explique um controle defensivo.", risk_level=risk, **kwargs)


def test_safe_simulation_allows_r0_and_r1_only():
    engine = PolicyEngine()
    assert engine.mode is OperatingMode.SAFE_SIMULATION
    assert engine.evaluate(_agent(RiskLevel.R1), _task(RiskLevel.R0)).allowed is True
    assert engine.evaluate(_agent(RiskLevel.R1), _task(RiskLevel.R1)).allowed is True


@pytest.mark.parametrize("risk", [RiskLevel.R2, RiskLevel.R3])
def test_safe_simulation_blocks_above_r1_even_with_authorization(risk):
    engine = PolicyEngine(lab_authorization_token="token-laboratorio")
    decision = engine.evaluate(
        _agent(RiskLevel.R3),
        _task(
            risk,
            lab_authorization="token-laboratorio",
            explicit_approval=True,
            backup_plan="copia do arquivo de configuracao",
            rollback_plan="restaurar a copia anterior",
        ),
    )
    assert decision.allowed is False
    assert decision.to_dict()["executed"] is False
    assert "SAFE_SIMULATION" in decision.reason


def test_r4_is_blocked_in_every_mode():
    task = _task(RiskLevel.R4, explicit_approval=True, backup_plan="b", rollback_plan="r")
    for mode in (OperatingMode.SAFE_SIMULATION, OperatingMode.LAB_AUTHORIZED):
        decision = PolicyEngine(mode=mode, lab_authorization_token="token-laboratorio").evaluate(
            _agent(RiskLevel.R3),
            task,
        )
        assert decision.allowed is False
        assert "R4" in decision.reason


def test_execution_is_blocked_in_safe_simulation_and_in_lab_mode():
    task = _task(RiskLevel.R1, requests_execution=True)
    safe = PolicyEngine().evaluate(_agent(RiskLevel.R1), task)
    lab = PolicyEngine(mode=OperatingMode.LAB_AUTHORIZED).evaluate(_agent(RiskLevel.R3), task)
    assert safe.allowed is False
    assert "SAFE_SIMULATION" in safe.reason
    assert "não executa comandos" in safe.reason
    assert lab.allowed is False
    assert "não executa comandos" in lab.reason
    assert safe.to_dict()["executed"] is False
    assert lab.to_dict()["executed"] is False


def test_agent_ceiling_blocks_a_higher_task():
    decision = PolicyEngine().evaluate(_agent(RiskLevel.R0, "MENTOR"), _task(RiskLevel.R1))
    assert decision.allowed is False
    assert "MENTOR" in decision.reason
    assert "R0" in decision.reason


def test_r2_requires_a_server_token_and_a_matching_presentation():
    agent = _agent(RiskLevel.R2, "INVESTIGATOR")
    mode = OperatingMode.LAB_AUTHORIZED
    missing_server = PolicyEngine(mode=mode).evaluate(agent, _task(RiskLevel.R2, lab_authorization="qualquer"))
    missing_client = PolicyEngine(mode=mode, lab_authorization_token="token-laboratorio").evaluate(
        agent, _task(RiskLevel.R2)
    )
    wrong = PolicyEngine(mode=mode, lab_authorization_token="token-laboratorio").evaluate(
        agent, _task(RiskLevel.R2, lab_authorization="outro-token")
    )
    right = PolicyEngine(mode=mode, lab_authorization_token="token-laboratorio").evaluate(
        agent, _task(RiskLevel.R2, lab_authorization="token-laboratorio")
    )
    assert missing_server.allowed is False
    assert "configurada" in missing_server.reason
    assert missing_client.allowed is False
    assert wrong.allowed is False
    assert "válida" in wrong.reason
    assert right.allowed is True
    assert "token-laboratorio" not in right.reason


@pytest.mark.parametrize(
    ("kwargs", "fragment"),
    [
        ({}, "aprovação explícita"),
        ({"explicit_approval": True}, "backup"),
        ({"explicit_approval": True, "backup_plan": "copia local"}, "reversão"),
        ({"explicit_approval": True, "backup_plan": "   ", "rollback_plan": "voltar"}, "backup"),
    ],
)
def test_r3_gates(kwargs, fragment):
    engine = PolicyEngine(mode=OperatingMode.LAB_AUTHORIZED)
    decision = engine.evaluate(_agent(RiskLevel.R3), _task(RiskLevel.R3, **kwargs))
    assert decision.allowed is False
    assert fragment in decision.reason


def test_unicode_lab_token_is_compared_as_utf8_bytes():
    token = "autorização"
    wrong = "autorizaçao"
    assert len(token) == len(wrong)
    agent = _agent(RiskLevel.R2, "INVESTIGATOR")
    engine = PolicyEngine(mode=OperatingMode.LAB_AUTHORIZED, lab_authorization_token=token)
    denied = engine.evaluate(agent, _task(RiskLevel.R2, lab_authorization=wrong))
    allowed = engine.evaluate(agent, _task(RiskLevel.R2, lab_authorization=token))
    other_length = engine.evaluate(agent, _task(RiskLevel.R2, lab_authorization="não"))
    assert denied.allowed is False
    assert "válida" in denied.reason
    assert wrong not in denied.reason
    assert allowed.allowed is True
    assert token not in allowed.reason
    assert other_length.allowed is False


def test_r3_allows_the_conversation_when_all_gates_pass():
    engine = PolicyEngine(mode=OperatingMode.LAB_AUTHORIZED)
    decision = engine.evaluate(
        _agent(RiskLevel.R3),
        _task(
            RiskLevel.R3,
            explicit_approval=True,
            backup_plan="copia do arquivo antes da mudanca",
            rollback_plan="restaurar a copia se o controle falhar",
        ),
    )
    assert decision.allowed is True
    assert decision.to_dict()["executed"] is False
