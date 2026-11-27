# Cyber Sentinel AI

Plataforma de cibersegurança **defensiva e educacional** do CyberLab Academy. Os agentes explicam, planejam e redigem texto. A política de risco decide se o pedido pode ir a um modelo. Nenhum caminho do código executa comando no sistema.

## Arquitetura

```
cliente HTTP
    -> api/            FastAPI (health, agentes, provedores, tarefa)
        -> policy/     modo de operação e nível de risco
        -> router/     cadeia do agente: primário e fallbacks
            -> providers/   um contrato, vários adaptadores
        -> db/         trilha do que foi permitido e qual provedor respondeu
```

O pedido permitido vira duas mensagens: o prompt defensivo do agente e o texto do usuário. Plano de backup, plano de reversão e autorização de laboratório ficam na política e não são enviados ao modelo. A trilha no banco guarda agente, provedor, modelo, risco e decisão. O texto do pedido não é gravado.

PostgreSQL é opcional. Sem `CYBERSENTINEL_USE_DB`, a trilha fica em memória.

## Agentes

Os papéis estão em `agents/*.yaml`: descrição, prompt de sistema defensivo, provedor primário, cadeia de fallback e risco máximo.

| Agente | Teto | Primário | Fallback |
| --- | --- | --- | --- |
| NETWORK | R1 | ollama | groq, openrouter, openai |
| DEFENDER | R3 | openai | anthropic, groq, ollama |
| INVESTIGATOR | R2 | anthropic | openai, gemini, ollama |
| AUDITOR | R2 | gemini | openai, anthropic, ollama |
| DEVELOPER | R1 | groq | ollama, openrouter, openai |
| AI | R1 | openrouter | groq, gemini, ollama |
| MENTOR | R0 | ollama | gemini, openai |
| REPORTER | R0 | ninerouter | openai, anthropic, ollama |

O teto é o máximo que aquele papel aceita. O modo da plataforma pode ser mais restrito.

## Política de risco

| Nível | Uso | Regra |
| --- | --- | --- |
| R0 | Explicação e planejamento | Permitido no modo padrão |
| R1 | Código e comandos apenas como texto | Permitido no modo padrão. Nada é executado |
| R2 | Leitura em laboratório autorizado | Exige `LAB_AUTHORIZATION_TOKEN` no servidor e o mesmo valor no pedido |
| R3 | Conversa sobre alteração de configuração ou arquivo | Exige aprovação explícita, plano de backup e plano de reversão |
| R4 | Disruptivo ou fora de escopo | Sempre bloqueado |

`OPERATING_MODE=SAFE_SIMULATION` é o padrão. Nesse modo só passam R0 e R1, e qualquer pedido com `requests_execution: true` é recusado.

`LAB_AUTHORIZED` libera a conversa de R2 e R3 quando os portões passam. Continua sem executar comando, sem ler sistema e sem gravar arquivo por causa do pedido. A resposta é texto do modelo.

## Provedores

Há um contrato só: `chat` e `generate` recebem mensagens, modelo e parâmetros (`temperature`, `max_tokens`, `top_p`) e devolvem conteúdo, provedor, modelo, `finish_reason` e `usage`. Falha vira erro normalizado (`not_configured`, `authentication`, `rate_limit`, `timeout`, `network`, `provider_error`, `invalid_response`, `invalid_request`), com redação de segredo na mensagem.

Adaptadores: Ollama, 9Router, OpenAI, Anthropic, Google Gemini, Groq e OpenRouter.

O modelo padrão do Ollama é `gemma4` (Gemma 4), em `config/providers.yaml`. Se a tag publicada no seu Ollama for outra, defina `OLLAMA_MODEL`. Uma variável de ambiente de modelo, quando preenchida, substitui o YAML. Chave e URL sensível vêm só do ambiente.

O router percorre a cadeia do agente. Provedor ausente ou sem configuração é pulado. Erro de chamada também passa para o próximo. A resposta e o log `provider_responded` dizem qual provedor respondeu.

9Router usa a API compatível com OpenAI. `NINEROUTER_BASE_URL` é a base (em geral termina com `/v1`) e `NINEROUTER_API_KEY` é a chave. Os dois precisam existir para o provedor contar como configurado.

## Configuração

```bash
cp .env.example .env
chmod 600 .env
```

Edite o `.env` na sua máquina. O arquivo não entra no Git. Não coloque chave em YAML, compose, código ou issue.

Variáveis principais:

- `OPERATING_MODE` — `SAFE_SIMULATION` (padrão) ou `LAB_AUTHORIZED`
- `LAB_AUTHORIZATION_TOKEN` — segredo do servidor para pedidos R2
- `CYBERSENTINEL_USE_DB` e `DATABASE_URL` — PostgreSQL (`postgresql+psycopg://...`)
- `OLLAMA_BASE_URL`, `OLLAMA_MODEL` — processo na máquina. No Compose, a URL do container é `OLLAMA_DOCKER_BASE_URL`
- `NINEROUTER_BASE_URL`, `NINEROUTER_API_KEY`, `NINEROUTER_MODEL`
- `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`
- `*_BASE_URL` e `*_MODEL` de cada provedor — opcionais; o Compose repassa esses overrides para o container
- `AGENTS_DIR` e `PROVIDERS_CONFIG_PATH` — opcionais. Sem eles, a aplicação lê os YAML empacotados com o código

Bases e modelos opcionais estão no `.env.example`. O status em `GET /providers` mostra `configured`, `default_model` e o nome do campo que falta (`api_key`, `base_url`). Não devolve chave, cabeçalho nem URL.

## API

- `GET /health` — serviço no ar, modo atual, `execution_enabled: false`
- `GET /agents` — os oito papéis, teto e cadeia
- `GET /providers` — configuração, sem segredos
- `POST /agents/{agente}/tasks` — passa pela política e pelo router

Exemplo no modo padrão:

```bash
curl -s http://127.0.0.1:8000/health

curl -s -X POST http://127.0.0.1:8000/agents/MENTOR/tasks \
  -H 'content-type: application/json' \
  -d '{"message":"Explique defesa em profundidade.","risk_level":"R0"}'
```

Sem um provedor alcançável a cadeia termina em HTTP 502. R4 e execução respondem 403 e o modelo não é chamado.

## Docker

A stack sobe a API e o PostgreSQL. O Ollama do Compose fica no profile `ollama`. A senha `cybersentinel_dev` existe só como padrão de laboratório local, presa a `127.0.0.1`. Troque `POSTGRES_PASSWORD` se for reutilizar o arquivo fora da sua máquina. Chaves, modelos e URLs de provedor ficam no `.env`. O Compose repassa `*_API_KEY`, `*_BASE_URL` e `*_MODEL` para o container. O arquivo `.env` não entra na imagem.

`OLLAMA_BASE_URL` no `.env` vale para o processo na máquina (`http://localhost:11434`). O container não usa esse valor. Dentro do container, localhost é a própria API. O serviço `api` recebe `OLLAMA_DOCKER_BASE_URL`:

| Onde o Ollama roda | O que definir | URL que a API no container usa |
| --- | --- | --- |
| Serviço `ollama` do Compose (`docker compose --profile ollama`) | deixe `OLLAMA_DOCKER_BASE_URL` vazio | `http://ollama:11434` |
| Ollama no host (Windows, macOS ou Linux) | `OLLAMA_DOCKER_BASE_URL=http://host.docker.internal:11434` | `http://host.docker.internal:11434` |

O serviço `api` mapeia `host.docker.internal` para o host com `extra_hosts: host-gateway`. O nome resolve no Docker Engine do Linux e no Docker Desktop.

```bash
docker compose up --build
```

Com o Ollama no serviço do Compose:

```bash
docker compose --profile ollama up --build
docker compose exec ollama ollama pull gemma4
```

Com o Ollama já instalado no host, suba a stack sem o profile e preencha `OLLAMA_DOCKER_BASE_URL` como na tabela.

A API escuta em `http://127.0.0.1:8000`.

## Testes

Os testes usam provedores falsos. Não há chamada a um modelo nem chave real.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

A suíte cobre o contrato dos adaptadores, o fallback do router, a política (R4, execução em `SAFE_SIMULATION`, portões de R2 e R3) e a API.

## Limites deste esqueleto

O código não varre rede, não aplica exploit, não altera arquivo por pedido do usuário e não chama shell. R4 permanece bloqueado. `execution_enabled` e `executed` ficam falsos. Ligar `LAB_AUTHORIZED` só muda o que a política aceita encaminhar ao modelo.
