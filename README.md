# Telemetria de um agente de IA

Case do processo seletivo de estágio em Dados & IA da Atlas.

Um agente responde perguntas sobre um CRM usando tool calling: o modelo decide que buscas fazer até responder. A API de
busca consulta os registros num banco de dados e só devolve os que o usuário pode ver, conferindo cada registro num
serviço de autorização (OpenFGA). Tudo é instrumentado com OpenTelemetry (traces, métricas e logs), e a análise explica,
com dados, por que algumas tarefas demoram e custam caro.

## Como rodar

Precisa de Docker Desktop (ou Docker Engine com o plugin compose) e de uma chave da OpenRouter. O primeiro build
compila os serviços em Rust e leva uns 5 a 10 minutos; depois disso, tudo sobe em menos de 1 minuto.

1. Copie `.env.example` para `.env` e preencha `OPENROUTER_API_KEY`. `MODELO` é opcional (padrão `openai/gpt-4o-mini`).
2. `docker compose up -d --build` sobe tudo: gera os dados, carrega as permissões e liga a busca e o agente.
3. Uma tarefa de teste:
   ```bash
   curl -s localhost:8082/tarefa -H 'content-type: application/json'      -d '{"usuario":"u03","pergunta":"Quais negócios em negociação temos em São Paulo?"}'
   ```
   A resposta traz o `trace_id`: no Grafana (http://localhost:3000), Explore → Tempo → cole o id.
4. Teste de permissão (nenhum usuário recebe registro privado de outro time; sai com erro se receber):
   `docker compose run --rm --no-deps dados python verificar_permissoes.py`
5. Carga e análise (cerca de 15 minutos e uns 8 centavos de dólar por rodada):
   ```bash
   docker compose run --rm scripts carga.py --rodada antes --niveis 1,5 --por-categoria 10
   docker compose run --rm scripts analisar.py --rodada antes
   ```
   A análise fica em `resultados/antes-analise.md`. Para comparar duas rodadas:
   `docker compose run --rm scripts analisar.py --rodada depois --comparar antes`.

A melhoria medida no case (respostas curtas e um teto de 400 tokens de saída) vem ligada. Para reproduzir a rodada
"antes", suba o agente sem ela e rode a carga com outro nome de rodada:

```bash
RESPOSTAS_ENXUTAS=0 MAX_TOKENS_RESPOSTA=0 docker compose up -d agente
```

No PowerShell: `$env:RESPOSTAS_ENXUTAS="0"; $env:MAX_TOKENS_RESPOSTA="0"; docker compose up -d agente`.

### Painel, alertas e demonstração

- Painel: http://localhost:3000/d/case-atlas (provisionado de `grafana/paineis/agente.json`). A primeira linha mostra
  os três SLOs e o orçamento de erro que sobra; o resto mostra os últimos minutos.
- Alertas A1 a A4 (falhas, provedor, autorização, custo): Alerting → Alert rules, pasta "Case Atlas"
  (provisionados de `grafana/alertas.yaml`).
- Demonstração ao vivo, um passo por vez (PowerShell): `.\scripts\demo.ps1 preparar`, depois `mini-carga`,
  `pergunta`, `dois-usuarios`, `derrubar-fga` (para o OpenFGA: o alerta A3 dispara em cerca de 1,5 min) e
  `religar-fga`.

Atenção: recriar o container `lgtm` apaga os traces e as métricas guardados. A análise salva uma cópia dos traces em
`resultados/<rodada>-traces.json.gz`, então ela pode ser refeita sem o Tempo.

| Serviço | Porta | O que é |
|---|---|---|
| `agente` | 8082 | `POST /tarefa` com `{"usuario": "u01", "pergunta": "..."}` |
| `busca` | 8081 | `POST /buscar` com `{"usuario": "u01", "texto": "...", "tipo": "...", "etapa": "...", "cidade": "...", "limite": 20}` |
| `openfga` | 8080 | Autorização |
| `postgres` | 5433 | Banco (usuário, senha e banco: `crm`) |
| `lgtm` | 3000, 4317, 4318 | Grafana, Tempo, Loki, Prometheus e o coletor OTLP |

## Telemetria

Um trace por tarefa: `tarefa` → `volta` (uma chamada ao modelo) → `tentativa` (um pedido HTTP; mais de um em 429, 5xx
ou timeout), e `tarefa` → `ferramenta` → `busca` (outro serviço) → `consulta_banco` + `checagem` → spans do OpenFGA.
Todo log tem o `trace_id`. Se a autorização falha 3 vezes seguidas numa busca, ela desiste (disjuntor), não devolve
nada e responde 503; o span `busca` marca `busca.interrompida`. As métricas vão para o Prometheus: `agente_tarefas_total`, `agente_tarefa_duracao_seconds`,
`agente_volta_duracao_seconds`, `agente_custo_USD_total`, `agente_tokens_total`, `agente_tentativas_total`,
`busca_duracao_seconds` e `busca_checagens_total`.

A telemetria não guarda o texto da pergunta nem o da resposta (só tamanho e categoria), nem o id do usuário (só o time
e um pseudônimo com sal), nem os valores dos filtros de busca (só os nomes). Detalhes em `docs/decisoes.md`.

## SLOs e alertas

| SLO | O que se mede (SLI) | Meta | Janela | Métrica | Alerta que protege |
|---|---|---|---|---|---|
| 1. Sucesso | Tarefas com `resultado = ok` ÷ todas | 99% | 7 dias | `agente_tarefas_total` | A1: mais de 5% de falhas em 10 min (mín. 20 tarefas), página |
| 2. Tempo | Tarefas concluídas em até 10 s ÷ todas | 95% | 7 dias | `agente_tarefa_duracao_seconds` (balde `le="10"`) | Nenhum próprio; A2 avisa antes, quando o provedor começa a recusar |
| 3. Custo | Custo total ÷ tarefas | até US$ 0,002 por tarefa | 1 dia | `agente_custo_USD_total`, `agente_tarefas_total` | A4: gasto da última hora projetado acima de US$ 5 por dia, aviso |

O alerta A3 (mais de 5 checagens de autorização com erro em 2 min, página) não protege um SLO: ele pega uma falha
silenciosa, em que a busca não devolve nada e a tarefa ainda "dá certo". As regras completas, com o roteiro de cada
alerta, estão em `grafana/alertas.yaml`.

## Estrutura

| Pasta | O que tem | Linguagem |
|---|---|---|
| `agente/` | O agente: recebe a pergunta, chama o modelo e as ferramentas até responder | Rust |
| `busca/` | A API de busca: consulta o banco e confere a permissão de cada registro | Rust |
| `telemetria/` | A configuração do OpenTelemetry (traces, métricas, logs), usada pelos dois serviços | Rust |
| `autorizacao/` | O modelo de autorização do OpenFGA (`.fga` legível e `.json` carregado) | |
| `dados/` | Geração dos dados sintéticos (semente fixa) e o teste de permissão | Python |
| `scripts/` | O script de carga (com o banco de perguntas) e o de análise | Python |
| `resultados/` | As rodadas de carga, os traces baixados, as análises e as falhas provocadas (`falhas.md`) | |
| `grafana/` | O painel e as regras de alerta, carregados quando o Grafana sobe | |
| `docs/` | O relatório e o registro de decisões | |
