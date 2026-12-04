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

1. Copie `.env.example` para `.env` e preencha a chave da OpenRouter e o modelo.
2. _(em construção)_

## Estrutura

| Pasta | O que tem | Linguagem |
|---|---|---|
| `agente/` | O agente: recebe a pergunta, chama o modelo e as ferramentas até responder | Rust |
| `busca/` | A API de busca: consulta o banco e confere a permissão de cada registro | Rust |
| `telemetria/` | A configuração do OpenTelemetry, usada pelos dois serviços | Rust |
| `docs/` | O relatório e o registro de decisões | |

Ainda por vir: o modelo de autorização do OpenFGA, a geração dos dados sintéticos, o script de carga e a análise.
