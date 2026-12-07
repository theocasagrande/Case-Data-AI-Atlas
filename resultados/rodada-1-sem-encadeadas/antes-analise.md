# Análise da rodada `antes`

120 tarefas com trace. Gerado por `scripts/analisar.py` a partir dos traces no Tempo (cópia em `resultados/antes-traces.json.gz`). Percentis pelo posto mais próximo.

## 1. Resumo por nível de concorrência

| Nível | Tarefas | Ok | p50 | p90 | p95 | Máx | Custo médio | Custo total | Voltas médias | Respostas 429 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 60 | 60 (100%) | 6.62 s | 14.84 s | 18.00 s | 26.09 s | US$ 0.00050 | US$ 0.03004 | 2.00 | 0 |
| 5 | 60 | 60 (100%) | 5.87 s | 16.14 s | 18.28 s | 24.60 s | US$ 0.00044 | US$ 0.02647 | 2.00 | 0 |

Fonte: span `tarefa` (duração e atributos `tarefa.resultado`, `tarefa.custo_total`, `tarefa.voltas`, `tarefa.respostas_429`).

## 2. Tempo por etapa e por nível

Por tarefa. "% do total" = soma da etapa em todas as tarefas ÷ soma das durações das tarefas.

| Etapa | N1 p50 | N1 p90 | N1 máx | N1 % do total | N5 p50 | N5 p90 | N5 máx | N5 % do total | Fonte |
|---|---|---|---|---|---|---|---|---|---|
| Tarefa inteira | 6.62 s | 14.84 s | 26.09 s | 100.0% | 5.87 s | 16.14 s | 24.60 s | 100.0% | span `tarefa` (duração) |
| Modelo (todas as voltas) | 6.51 s | 14.74 s | 25.90 s | 98.2% | 5.73 s | 16.04 s | 24.48 s | 98.2% | soma dos spans `volta` |
|   das quais: espera de retry | 0 ms | 0 ms | 0 ms | 0.0% | 0 ms | 0 ms | 0 ms | 0.0% | `tarefa.tempo_espera_ms` |
| Ferramenta (busca, visto do agente) | 120 ms | 290 ms | 588 ms | 1.8% | 104 ms | 285 ms | 587 ms | 1.8% | soma dos spans `ferramenta` |
|   Busca (no serviço) | 119 ms | 288 ms | 586 ms | 1.7% | 103 ms | 283 ms | 586 ms | 1.8% | soma dos spans `busca` |
|     Consulta ao banco | 4 ms | 6 ms | 9 ms | 0.0% | 4 ms | 6 ms | 19 ms | 0.1% | soma dos spans `consulta_banco` |
|     Checagens no OpenFGA | 115 ms | 281 ms | 576 ms | 1.7% | 102 ms | 276 ms | 578 ms | 1.7% | soma dos spans `checagem` |
| Agente (o resto) | 0 ms | 0 ms | 1 ms | 0.0% | 0 ms | 0 ms | 0 ms | 0.0% | `tarefa` − voltas − ferramentas |

## 3. Por categoria de pergunta

| Categoria | Provoca | Tarefas | Voltas | Buscas | Tokens entrada | Tokens saída | Custo médio | p50 | Máx |
|---|---|---|---|---|---|---|---|---|---|
| direta | base | 20 | 2.0 | 1.0 | 1318 | 433 | US$ 0.00045 | 8.02 s | 12.07 s |
| ampla | H2 | 20 | 2.0 | 1.0 | 1790 | 490 | US$ 0.00054 | 7.42 s | 19.09 s |
| comparativa | H1 | 20 | 2.0 | 3.0 | 3312 | 248 | US$ 0.00055 | 5.06 s | 12.51 s |
| relatorio | H3 | 20 | 2.0 | 1.0 | 1386 | 1093 | US$ 0.00086 | 15.60 s | 26.09 s |
| texto | H4 | 20 | 2.0 | 1.0 | 1174 | 224 | US$ 0.00031 | 4.77 s | 6.75 s |
| sem_resultado | H1 | 20 | 2.0 | 1.0 | 611 | 44 | US$ 0.00012 | 2.45 s | 2.80 s |

Fonte: span `tarefa` (atributos `pergunta.categoria`, `tarefa.*`).

## 4. As hipóteses, com os dados

### H1: mais voltas, mais tempo e muito mais custo

| Voltas | Tarefas | Duração média | Custo médio | Tokens de entrada médios |
|---|---|---|---|---|
| 2 | 120 | 7.83 s | US$ 0.00047 | 1599 |

Fonte: span `tarefa` (`tarefa.voltas`, duração, `tarefa.custo_total`, `tarefa.tokens_entrada_total`).

### H2: resultado de busca grande encarece as voltas seguintes

| Resultados de busca já na conversa | Voltas | Tokens de entrada médios | Custo médio da volta | Duração média |
|---|---|---|---|---|
| 0 (1ª volta) | 120 | 293 | US$ 0.00007 | 1.47 s |
| até 2 KB | 41 | 542 | US$ 0.00022 | 4.06 s |
| 2 a 8 KB | 71 | 1489 | US$ 0.00051 | 7.89 s |
| mais de 8 KB | 8 | 3585 | US$ 0.00043 | 2.44 s |

Fonte: spans `volta` (`gen_ai.usage.input_tokens`, `volta.custo`) e soma de `ferramenta.tamanho_resultado` dos spans `ferramenta` anteriores no mesmo trace.

### H3: respostas longas deixam a chamada lenta

| Tokens de saída da volta | Voltas | Duração p50 | Duração p90 | ms por token de saída (p50) |
|---|---|---|---|---|
| até 50 tokens | 120 | 1.27 s | 1.45 s | 52.5 |
| 51 a 200 | 48 | 2.43 s | 2.96 s | 22.6 |
| 201 a 500 | 43 | 5.59 s | 6.92 s | 16.5 |
| mais de 500 | 29 | 13.47 s | 19.96 s | 14.7 |

Fonte: spans `volta` (duração menos `volta.tempo_espera_ms`, `gen_ai.usage.output_tokens`).

### H4: muitos candidatos deixam a busca lenta (checagens uma a uma)

| Checagens na busca | Buscas | Duração p50 | Duração p90 | Máx |
|---|---|---|---|---|
| até 10 checagens | 21 | 5 ms | 10 ms | 17 ms |
| 11 a 50 | 105 | 94 ms | 118 ms | 152 ms |
| 51 a 150 | 30 | 137 ms | 238 ms | 313 ms |
| mais de 150 | 4 | 402 ms | 586 ms | 586 ms |

| Time do usuário | Buscas | Checagens médias | Duração média da busca |
|---|---|---|---|
| enterprise | 28 | 35 | 82 ms |
| inbound | 16 | 58 | 130 ms |
| parcerias | 24 | 68 | 158 ms |
| vendas_rj | 34 | 39 | 97 ms |
| vendas_sp | 58 | 37 | 86 ms |

Fonte: spans `busca` (duração, `busca.checados`) e `usuario.time` do span `tarefa`.

### H5: 5 tarefas ao mesmo tempo esbarram no limite (429) e esperam

| Nível | Tentativas | Respostas 429 | Tarefas que esperaram | Espera total | Duração p50 de uma volta |
|---|---|---|---|---|---|
| 1 | 120 | 0 | 0 | 0 ms | 1.67 s |
| 5 | 120 | 0 | 0 | 0 ms | 1.83 s |

Fonte: span `tarefa` (`tarefa.tentativas`, `tarefa.respostas_429`, `tarefa.tempo_espera_ms`) e spans `volta`.

### H6: o provedor varia

| Provedor | Voltas | Duração p50 | Duração p90 | Máx | ms por token de saída (p50) |
|---|---|---|---|---|---|
| OpenAI | 240 | 1.83 s | 10.62 s | 24.49 s | 29.5 |

Fonte: spans `volta` (`volta.provedor`, duração, `gen_ai.usage.output_tokens`). Mesmo modelo, mesmas perguntas: a diferença entre p50 e p90 é a variação que não depende de nós.

## 5. Piores casos (abra o trace_id no Grafana: Explore → Tempo → TraceQL/busca por ID)

**Mais lentas**

| trace_id | Nível | Categoria | Duração | Modelo | Busca | Voltas | Buscas | Tokens entrada | Custo |
|---|---|---|---|---|---|---|---|---|---|
| `f67f14ae782b0c398446a5197da9cb62` | 1 | relatorio | 26.09 s | 25.90 s | 187 ms | 2 | 1 | 1615 | US$ 0.00115 |
| `100af0f116f99c37d881a8670f82a0ee` | 5 | relatorio | 24.60 s | 24.48 s | 112 ms | 2 | 1 | 1492 | US$ 0.00112 |
| `4667ef34b37e13c22d4f1a4e5d0e5713` | 1 | relatorio | 21.40 s | 21.28 s | 120 ms | 2 | 1 | 1545 | US$ 0.00109 |
| `2be739393613cf316ad742f563e7b059` | 5 | ampla | 19.09 s | 18.50 s | 587 ms | 2 | 1 | 2806 | US$ 0.00118 |
| `33c56667782c166d1b415423236cd5ed` | 5 | relatorio | 18.28 s | 18.18 s | 101 ms | 2 | 1 | 1268 | US$ 0.00091 |

**Mais caras**

| trace_id | Nível | Categoria | Duração | Modelo | Busca | Voltas | Buscas | Tokens entrada | Custo |
|---|---|---|---|---|---|---|---|---|---|
| `2be739393613cf316ad742f563e7b059` | 5 | ampla | 19.09 s | 18.50 s | 587 ms | 2 | 1 | 2806 | US$ 0.00118 |
| `f67f14ae782b0c398446a5197da9cb62` | 1 | relatorio | 26.09 s | 25.90 s | 187 ms | 2 | 1 | 1615 | US$ 0.00115 |
| `100af0f116f99c37d881a8670f82a0ee` | 5 | relatorio | 24.60 s | 24.48 s | 112 ms | 2 | 1 | 1492 | US$ 0.00112 |
| `4667ef34b37e13c22d4f1a4e5d0e5713` | 1 | relatorio | 21.40 s | 21.28 s | 120 ms | 2 | 1 | 1545 | US$ 0.00109 |
| `cd721268499d17e6951d4ef2001b1670` | 1 | ampla | 13.99 s | 13.58 s | 402 ms | 2 | 1 | 2909 | US$ 0.00095 |

