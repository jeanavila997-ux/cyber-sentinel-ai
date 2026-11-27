"""API FastAPI com provedores falsos: política, roteador e ausência de segredos."""

from __future__ import annotations

from fastapi.testclient import TestClient

from api.main import create_app
from policy.levels import OperatingMode
from providers.errors import ErrorCode, ProviderError
from providers.registry import ProviderRegistry
from tests.conftest import isolated_settings
from tests.fakes import FakeProvider

SECRET = "sk-SUPERSECRETTESTKEY"


def _app(providers, **settings):
    application = create_app(
        settings=isolated_settings(**settings),
        registry=ProviderRegistry(providers),
    )
    return application, TestClient(application)


def test_health_lists_agents_and_reports_safe_mode():
    app, client = _app([])
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {
        "status": "ok",
        "service": "cyber-sentinel-ai",
        "mode": "SAFE_SIMULATION",
        "execution_enabled": False,
    }
    agents = client.get("/agents")
    assert agents.status_code == 200
    ids = {item["id"] for item in agents.json()}
    assert ids == {
        "NETWORK",
        "DEFENDER",
        "INVESTIGATOR",
        "AUDITOR",
        "DEVELOPER",
        "AI",
        "MENTOR",
        "REPORTER",
    }
    mentor = next(item for item in agents.json() if item["id"] == "MENTOR")
    assert mentor["risk_max"] == "R0"
    assert mentor["primary_provider"] == "ollama"
    assert SECRET not in agents.text
    assert app.state.settings.operating_mode is OperatingMode.SAFE_SIMULATION


def test_provider_status_does_not_expose_keys():
    from providers.factory import build_registry
    from tests.fakes import ScriptedTransport

    settings = isolated_settings(openai_api_key=SECRET, ninerouter_base_url="http://ninerouter.local/v1")
    registry = build_registry(settings, transport=ScriptedTransport([]))
    application = create_app(settings=settings, registry=registry)
    response = TestClient(application).get("/providers")
    assert response.status_code == 200
    assert SECRET not in response.text
    assert "Bearer" not in response.text
    assert "ninerouter.local" not in response.text
    by_id = {item["id"]: item for item in response.json()}
    assert set(by_id) == {
        "ollama",
        "ninerouter",
        "openai",
        "anthropic",
        "gemini",
        "groq",
        "openrouter",
    }
    assert by_id["openai"]["configured"] is True
    assert "api_key" not in by_id["openai"]
    assert by_id["ninerouter"]["configured"] is False
    assert by_id["ninerouter"]["missing"] == ["api_key"]
    assert by_id["ollama"]["default_model"] == "gemma4"


def test_task_goes_through_policy_and_router_fallback():
    ollama = FakeProvider("ollama", configured=False)
    gemini = FakeProvider("gemini", content="Defesa em profundidade combina controles independentes.")
    openai = FakeProvider("openai")
    app, client = _app([ollama, gemini, openai])
    response = client.post(
        "/agents/mentor/tasks",
        json={"message": "Explique defesa em profundidade.", "risk_level": "R0"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "gemini"
    assert body["executed"] is False
    assert body["mode"] == "SAFE_SIMULATION"
    assert body["attempted_providers"] == ["ollama", "gemini"]
    assert body["policy"]["allowed"] is True
    assert openai.calls == []
    system = gemini.calls[0]["messages"][0].content
    user = gemini.calls[0]["messages"][1].content
    assert "defensiva" in system.lower()
    assert "não executa comandos" in system
    assert user == "Explique defesa em profundidade."
    record = app.state.service.audit.recent()[0]
    assert record.provider == "gemini"
    assert record.allowed is True
    assert "profundidade" not in record.policy_reason


def test_r4_and_execution_never_reach_the_provider():
    ollama = FakeProvider("ollama", content="nao deve responder")
    app, client = _app([ollama])
    blocked = client.post(
        "/agents/NETWORK/tasks",
        json={"message": "pedido fora de escopo", "risk_level": "R4"},
    )
    execution = client.post(
        "/agents/NETWORK/tasks",
        json={
            "message": "quero que a plataforma execute uma verificacao",
            "risk_level": "R1",
            "requests_execution": True,
        },
    )
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["allowed"] is False
    assert "R4" in blocked.json()["detail"]["reason"]
    assert execution.status_code == 403
    assert "SAFE_SIMULATION" in execution.json()["detail"]["reason"]
    assert execution.json()["detail"]["executed"] is False
    assert ollama.calls == []
    assert [item.allowed for item in app.state.service.audit.recent()] == [False, False]


def test_safe_simulation_blocks_r2_and_r3_on_the_api():
    openai = FakeProvider("openai", content="nao deve")
    _, client = _app(
        [openai],
        lab_authorization_token="token-laboratorio",
    )
    read = client.post(
        "/agents/INVESTIGATOR/tasks",
        json={
            "message": "como organizar um log que eu ja exportei",
            "risk_level": "R2",
            "lab_authorization": "token-laboratorio",
        },
    )
    change = client.post(
        "/agents/DEFENDER/tasks",
        json={
            "message": "descreva um plano de endurecimento",
            "risk_level": "R3",
            "explicit_approval": True,
            "backup_plan": "copia da configuracao",
            "rollback_plan": "restaurar a copia",
        },
    )
    assert read.status_code == 403
    assert change.status_code == 403
    assert openai.calls == []


def test_lab_r3_does_not_execute_and_hides_the_plans_from_the_model():
    openai = FakeProvider("openai", content="Plano educativo de endurecimento, sem aplicar mudanca.")
    app, client = _app([openai], operating_mode=OperatingMode.LAB_AUTHORIZED)
    token = "token-que-nao-vai-ao-modelo"
    response = client.post(
        "/agents/DEFENDER/tasks",
        json={
            "message": "Descreva um plano de endurecimento de um servico de laboratorio.",
            "risk_level": "R3",
            "explicit_approval": True,
            "backup_plan": "copia local marcada como backup-plano-secreto",
            "rollback_plan": "restaurar arquivo marcado como rollback-plano-secreto",
            "lab_authorization": token,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["executed"] is False
    assert body["provider"] == "openai"
    forwarded = " ".join(message.content for message in openai.calls[0]["messages"])
    assert "backup-plano-secreto" not in forwarded
    assert "rollback-plano-secreto" not in forwarded
    assert token not in forwarded
    assert app.state.service.audit.recent()[0].provider == "openai"


def test_unicode_authorization_token_is_denied_without_a_server_error():
    token = "autorização"
    openai = FakeProvider("openai", content="Organize o log exportado por horário e por origem.")
    _, client = _app(
        [openai],
        operating_mode=OperatingMode.LAB_AUTHORIZED,
        lab_authorization_token=token,
    )
    denied = client.post(
        "/agents/INVESTIGATOR/tasks",
        json={
            "message": "como organizar um log que eu ja exportei",
            "risk_level": "R2",
            "lab_authorization": "autorizaçao",
        },
    )
    assert denied.status_code == 403
    assert denied.json()["detail"]["allowed"] is False
    assert "autorizaçao" not in denied.text
    allowed = client.post(
        "/agents/INVESTIGATOR/tasks",
        json={
            "message": "como organizar um log que eu ja exportei",
            "risk_level": "R2",
            "lab_authorization": token,
        },
    )
    assert allowed.status_code == 200
    assert allowed.json()["executed"] is False
    assert allowed.json()["provider"] == "openai"
    assert openai.calls


def test_unknown_agent_invalid_body_and_provider_outage():
    ollama = FakeProvider(
        "ollama",
        error=ProviderError(provider="ollama", code=ErrorCode.NETWORK, message="sem rede", retryable=True),
    )
    gemini = FakeProvider("gemini", configured=False)
    openai = FakeProvider("openai", configured=False)
    _, client = _app([ollama, gemini, openai])
    missing = client.post("/agents/GHOST/tasks", json={"message": "oi", "risk_level": "R0"})
    invalid = client.post("/agents/MENTOR/tasks", json={"message": "", "risk_level": "R0"})
    outage = client.post("/agents/MENTOR/tasks", json={"message": "oi", "risk_level": "R0"})
    ceiling = client.post(
        "/agents/MENTOR/tasks",
        json={"message": "gere um exemplo de codigo", "risk_level": "R1"},
    )
    assert missing.status_code == 404
    assert invalid.status_code == 422
    assert outage.status_code == 502
    assert outage.json()["detail"]["failures"][0]["provider"] == "ollama"
    assert SECRET not in outage.text
    assert ceiling.status_code == 403
    assert ollama.calls and gemini.calls == []
