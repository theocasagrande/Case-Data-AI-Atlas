# Telemetria de um agente de IA

Case do processo seletivo de estágio em Dados & IA da Atlas.

Um agente responde perguntas sobre um CRM usando tool calling: o modelo decide que buscas fazer até responder. A API de
busca consulta os registros num banco de dados e só devolve os que o usuário pode ver, conferindo cada registro num
serviço de autorização (OpenFGA). Tudo é instrumentado com OpenTelemetry (traces, métricas e logs), e a análise explica,
com dados, por que algumas tarefas demoram e custam caro.

> Em construção.

## Como rodar

O objetivo é rodar tudo com um comando, em até 15 minutos. As instruções completas entram quando o sistema estiver
pronto.

Precisa de Docker Desktop (ou Docker Engine com o plugin compose).

1. Copie `.env.example` para `.env` e preencha a chave da OpenRouter e o modelo.
2. `docker compose up -d --build` sobe tudo: gera os dados, carrega as permissões e liga a busca.
3. `docker compose run --rm --no-deps dados python verificar_permissoes.py` confere que nenhum usuário recebe registro
   privado de outro time (sai com erro se receber).
4. Grafana em http://localhost:3000 (Explore: Tempo para traces, Loki para logs).

| Serviço | Porta | O que é |
|---|---|---|
| `busca` | 8081 | `POST /buscar` com `{"usuario": "u01", "texto": "...", "tipo": "...", "etapa": "...", "cidade": "...", "limite": 20}` |
| `openfga` | 8080 | Autorização |
| `postgres` | 5433 | Banco (usuário, senha e banco: `crm`) |
| `lgtm` | 3000, 4317, 4318 | Grafana, Tempo, Loki, Prometheus e o coletor OTLP |

## Estrutura

| Pasta | O que tem | Linguagem |
|---|---|---|
| `agente/` | O agente: recebe a pergunta, chama o modelo e as ferramentas até responder | Rust |
| `busca/` | A API de busca: consulta o banco e confere a permissão de cada registro | Rust |
| `telemetria/` | A configuração do OpenTelemetry, usada pelos dois serviços | Rust |
| `autorizacao/` | O modelo de autorização do OpenFGA (`.fga` legível e `.json` carregado) | |
| `dados/` | Geração dos dados sintéticos (semente fixa) e o teste de permissão | Python |
| `docs/` | O relatório e o registro de decisões | |

Ainda por vir: o agente, o script de carga e a análise.
