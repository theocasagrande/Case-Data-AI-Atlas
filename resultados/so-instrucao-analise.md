# Análise da rodada `so-instrucao`

24 tarefas com trace. Gerado por `scripts/analisar.py` a partir dos traces no Tempo (cópia em `resultados/so-instrucao-traces.json.gz`). Percentis pelo posto mais próximo.

## 1. Resumo por nível de concorrência

| Nível | Tarefas | Ok | p50 | p90 | p95 | Máx | Custo médio | Custo total | Voltas médias | Respostas 429 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 24 | 24 (100%) | 3.33 s | 6.24 s | 6.27 s | 6.55 s | US$ 0.00035 | US$ 0.00835 | 2.38 | 0 |

Fonte: span `tarefa` (duração e atributos `tarefa.resultado`, `tarefa.custo_total`, `tarefa.voltas`, `tarefa.respostas_429`).

## 2. Tempo por etapa e por nível

Por tarefa. "% do total" = soma da etapa em todas as tarefas ÷ soma das durações das tarefas.

| Etapa | N1 p50 | N1 p90 | N1 máx | N1 % do total | Fonte |
|---|---|---|---|---|---|
| Tarefa inteira | 3.33 s | 6.24 s | 6.55 s | 100.0% | span `tarefa` (duração) |
| Modelo (todas as voltas) | 3.21 s | 5.95 s | 6.40 s | 97.6% | soma dos spans `volta` |
|   das quais: espera de retry | 0 ms | 0 ms | 0 ms | 0.0% | `tarefa.tempo_espera_ms` |
| Ferramenta (busca, visto do agente) | 57 ms | 228 ms | 286 ms | 2.4% | soma dos spans `ferramenta` |
|   Busca (no serviço) | 55 ms | 226 ms | 284 ms | 2.4% | soma dos spans `busca` |
|     Consulta ao banco | 4 ms | 9 ms | 11 ms | 0.1% | soma dos spans `consulta_banco` |
|     Checagens no OpenFGA | 51 ms | 217 ms | 273 ms | 2.2% | soma dos spans `checagem` |
| Agente (o resto) | 0 ms | 0 ms | 0 ms | 0.0% | `tarefa` − voltas − ferramentas |

## 3. Por categoria de pergunta

| Categoria | Provoca | Tarefas | Voltas | Buscas | Tokens entrada | Tokens saída | Custo médio | p50 | Máx |
|---|---|---|---|---|---|---|---|---|---|
| direta | base | 3 | 2.0 | 1.0 | 1316 | 148 | US$ 0.00029 | 3.23 s | 3.26 s |
| ampla | H2 | 3 | 2.0 | 1.0 | 1173 | 129 | US$ 0.00025 | 2.92 s | 2.96 s |
| comparativa | H1 | 3 | 2.0 | 3.0 | 3715 | 196 | US$ 0.00058 | 3.66 s | 4.50 s |
| relatorio | H3 | 3 | 2.0 | 1.0 | 1180 | 310 | US$ 0.00036 | 4.55 s | 4.76 s |
| texto | H4 | 3 | 2.0 | 1.0 | 920 | 107 | US$ 0.00020 | 2.65 s | 3.62 s |
| sem_resultado | H1 | 3 | 2.0 | 1.0 | 735 | 39 | US$ 0.00013 | 1.93 s | 2.24 s |
| encadeada | H1 | 3 | 3.0 | 2.0 | 1405 | 132 | US$ 0.00029 | 4.09 s | 4.31 s |
| encadeada_longa | H1 | 3 | 4.0 | 3.0 | 3260 | 306 | US$ 0.00067 | 6.27 s | 6.55 s |

Fonte: span `tarefa` (atributos `pergunta.categoria`, `tarefa.*`).

## 4. As hipóteses, com os dados

### H1: mais voltas, mais tempo e muito mais custo

| Voltas | Tarefas | Duração média | Custo médio | Tokens de entrada médios |
|---|---|---|---|---|
| 2 | 18 | 3.23 s | US$ 0.00030 | 1506 |
| 3 | 3 | 3.98 s | US$ 0.00029 | 1405 |
| 4 | 3 | 6.35 s | US$ 0.00067 | 3260 |

Fonte: span `tarefa` (`tarefa.voltas`, duração, `tarefa.custo_total`, `tarefa.tokens_entrada_total`).

Cuidado: cada linha acima é um grupo diferente de perguntas, que muda também no tamanho das buscas e da resposta. As duas tabelas abaixo separam o efeito das voltas.

**Mesmo número de buscas, voltas diferentes** (buscas pedidas de uma vez ou uma depois da outra)

| Buscas | Voltas | Tarefas | Categorias | Tokens de entrada | Tokens de saída | Duração média | Custo médio |
|---|---|---|---|---|---|---|---|
| 3 | 2 | 3 | comparativa | 3715 | 196 | 3.83 s | US$ 0.00058 |
| 3 | 4 | 3 | encadeada_longa | 3260 | 306 | 6.35 s | US$ 0.00067 |

**Efeito de uma volta a mais com a mesma saída** (reta: duração ≈ a + b·voltas + c·tokens de saída)

| Tarefas | Cada volta a mais | Cada token de saída a mais | R² |
|---|---|---|---|
| 24 | +0.90 s (± 0.23) | +8.8 ms (± 1.7) | 0.94 |

O custo não depende das voltas em si: é o preço dos tokens. Uma volta a mais só encarece pelo que ela reenvia (a conversa inteira, com os resultados de busca) e pelo que escreve.

### H2: resultado de busca grande encarece as voltas seguintes

Cada linha é um grupo de **voltas** (não de tarefas), pelo total de resultados de busca que já estavam na conversa quando a volta começou. Toda tarefa tem uma 1ª volta, antes de qualquer busca: por isso a 1ª linha tem uma volta por tarefa. As 57 voltas de 24 tarefas somam as linhas.

| Resultados de busca já na conversa | Voltas | Tokens de entrada médios | dos quais em cache | Custo da entrada | Custo da saída | Custo médio da volta |
|---|---|---|---|---|---|---|
| 1ª volta (nenhuma busca ainda) | 24 | 358 | 0 | US$ 0.00005 | US$ 0.00002 | US$ 0.00008 |
| até 2 KB | 23 | 561 | 0 | US$ 0.00008 | US$ 0.00004 | US$ 0.00013 |
| 2 a 8 KB | 9 | 1763 | 0 | US$ 0.00026 | US$ 0.00010 | US$ 0.00036 |
| mais de 8 KB | 1 | 3739 | 3712 | US$ 0.00028 | US$ 0.00005 | US$ 0.00033 |

Fonte: spans `volta` (`gen_ai.usage.input_tokens`, `volta.tokens_cache`, `gen_ai.usage.output_tokens`, `volta.custo`) e soma de `ferramenta.tamanho_resultado` dos spans `ferramenta` anteriores no mesmo trace. Custo da entrada e da saída: tokens × preço do modelo; a diferença máxima entre essa soma e `volta.custo` foi US$ 0.00000000.

Reta: tokens de entrada da volta ≈ 345 + 362 (± 12) por KB de busca na conversa (R² = 0.99). Cada KB de resultado custa uns US$ 0.054 a mais por mil voltas, em **cada** volta seguinte da tarefa.

O custo médio da volta também inclui a saída, que é a H3: nas faixas do meio estão as respostas finais longas. Para a H2, a coluna que importa é o custo da entrada. O efeito da entrada no **tempo** está na tabela "a regra" da H3 (linha "com a entrada mantida igual").

### H3: respostas longas deixam a chamada lenta

| Tokens de saída da volta | Voltas | Saída média | Duração p50 | Duração p90 | ms por token, sem a parte fixa (p50) |
|---|---|---|---|---|---|
| até 50 tokens | 33 | 26 | 1.02 s | 1.25 s | 6.7 |
| 51 a 200 | 18 | 96 | 1.84 s | 2.33 s | 10.0 |
| 201 a 500 | 6 | 254 | 3.15 s | 3.60 s | 9.5 |

Fonte: spans `volta` (duração menos `volta.tempo_espera_ms`, `gen_ai.usage.output_tokens`).

"Sem a parte fixa" = (duração − 0.85 s) ÷ tokens de saída. Os 0.85 s são o tempo de uma chamada que não escreve nada (rede, fila, leitura da conversa), a parte fixa da reta abaixo. Sem descontá-los, as voltas curtas parecem muito mais lentas por token. Nas voltas curtas este valor oscila mais, porque a parte fixa varia uns décimos de segundo de uma volta para outra.

**A regra** (reta: duração da volta ≈ parte fixa + ms por token × tokens de saída)

| Voltas usadas | Voltas | Parte fixa | ms por token de saída | Efeito de mil tokens de entrada | R² |
|---|---|---|---|---|---|
| Todas | 57 | 0.85 s (± 0.08) | 9.4 ms (± 0.8) | — | 0.92 |
| Nível 1 | 57 | 0.85 s (± 0.08) | 9.4 ms (± 0.8) | — | 0.92 |
| Todas, com a entrada mantida igual | 57 | 0.86 s (± 0.09) | 9.4 ms (± 0.8) | -0.01 s (± 0.09) | 0.92 |

A última linha põe a entrada na mesma reta: o valor por token de saída quase não muda, e a coluna "efeito de mil tokens de entrada" mostra quanto a entrada soma ao tempo com a saída mantida igual. Para comparar o peso das duas: a saída das voltas vai de 21 a 221 tokens (p10 a p90), o que dá 1.9 s de diferença; a entrada vai de 347 a 1575 tokens, o que dá -0.01 s. O tempo da volta é decidido pela saída.

**De onde vem o custo** (entrada × US$ 0,15 por milhão de tokens, metade no cache; saída × US$ 0,60)

| Tarefas | Quantas | Tokens de entrada por tarefa | Tokens de saída por tarefa | Saída, em % dos tokens | Custo da entrada (por mil tarefas) | Custo da saída (por mil tarefas) | Saída, em % do custo |
|---|---|---|---|---|---|---|---|
| Nível 1 | 24 | 1713 | 171 | 9% | US$ 0.245 | US$ 0.102 | 29% |
| Todas | 24 | 1713 | 171 | 9% | US$ 0.245 | US$ 0.102 | 29% |

O token de saída custa 4 vezes o de entrada: por isso a saída pesa no custo muito mais do que no número de tokens. A entrada (H2) ganha no volume, a saída (H3) no preço.

### H4: muitos candidatos deixam a busca lenta (checagens uma a uma)

| Checagens na busca | Buscas | Duração p50 | Duração p90 | Máx |
|---|---|---|---|---|
| até 10 checagens | 16 | 13 ms | 43 ms | 49 ms |
| 11 a 50 | 19 | 62 ms | 112 ms | 115 ms |
| 51 a 150 | 4 | 115 ms | 245 ms | 245 ms |

Reta: duração da busca ≈ 6.6 ms + 1.99 ms (± 0.20) por checagem (R² = 0.92, 39 buscas).

Fonte: spans `busca` (duração, `busca.checados`). O peso da busca no tempo da tarefa está na seção 2 (linha "Busca (no serviço)", coluna "% do total").

### H5: 5 tarefas ao mesmo tempo esbarram no limite (429) e esperam

| Nível | Tentativas | Chamadas por minuto | Respostas 429 | Tarefas que esperaram | Espera total | Duração p50 de uma volta |
|---|---|---|---|---|---|---|
| 1 | 57 | 38 | 0 | 0 | 0 ms | 1.25 s |

Fonte: span `tarefa` (`tarefa.tentativas`, `tarefa.respostas_429`, `tarefa.tempo_espera_ms`) e spans `volta`. Chamadas por minuto: tentativas do nível ÷ tempo do início da primeira tarefa ao fim da última.

Com o modelo pago, o limite de chamadas do provedor é alto e não foi atingido: nenhuma resposta 429, e a espera foi 0% do tempo. Um modelo gratuito da OpenRouter aceita 20 chamadas por minuto; com as 38 do nível mais alto, ele passaria do limite e a espera pesaria no tempo. No custo, não: uma chamada recusada com 429 não é cobrada. Não testamos com um modelo gratuito porque o uso real é com modelo pago.

Cuidado: os níveis rodam um depois do outro (nível 1: 19:29 a 19:30 UTC), então uma diferença entre eles pode ser o provedor mudando no tempo (H6). A tabela da H3 por nível mostra a velocidade por token de cada um.

### H6: a velocidade do provedor muda com o tempo, e a mesma carga leva tempos diferentes

A mesma carga rodou duas vezes, sem mudar nada: `antes` e `antes2` (mesmas perguntas, mesmos usuários, mesmo código e mesmo modelo). A diferença entre as duas vem do que não controlamos: a velocidade do provedor e o modelo escrever um pouco mais ou menos (a mesma pergunta não gera a mesma resposta duas vezes). Ela é a margem de erro de qualquer comparação entre rodadas.

| Nível | Medida | antes | antes2 | Variação |
|---|---|---|---|---|
| 1 | Começou às (UTC) | 18:50 | 19:13 |  |
| 1 | Tarefa, p50 | 6.34 s | 6.24 s | -2% |
| 1 | Tarefa, p90 | 14.88 s | 15.87 s | +7% |
| 1 | Tarefa, média | 7.63 s | 8.11 s | +6% |
| 1 | Tokens de saída por tarefa | 390 | 439 | +12% |
| 1 | Volta curta (até 50 tokens), p50 | 1.28 s | 1.22 s | -5% |
| 1 | Parte fixa de cada volta (regra da H3) | 983 ms | 935 ms | -5% |
| 1 | ms por token de saída (regra da H3) | 13.2 | 13.0 | -1% |
| 5 | Começou às (UTC) | 19:01 | 19:25 |  |
| 5 | Tarefa, p50 | 6.38 s | 5.49 s | -14% |
| 5 | Tarefa, p90 | 16.35 s | 14.81 s | -9% |
| 5 | Tarefa, média | 8.73 s | 7.84 s | -10% |
| 5 | Tokens de saída por tarefa | 420 | 416 | -1% |
| 5 | Volta curta (até 50 tokens), p50 | 1.34 s | 1.28 s | -4% |
| 5 | Parte fixa de cada volta (regra da H3) | 910 ms | 936 ms | +3% |
| 5 | ms por token de saída (regra da H3) | 15.3 | 13.2 | -14% |

Fonte: spans `tarefa` e `volta` de `antes` e `antes2`. Quem atendeu as voltas (`volta.provedor`): OpenAI. Onde a saída quase não mudou (nível 5), a diferença de tempo é a velocidade do provedor naquele momento: o ms por token caiu. Volta curta: a chamada em que o modelo quase não escreve, então o tempo dela é quase só a parte fixa (rede, fila e leitura).

## 5. Piores casos (abra o trace_id no Grafana: Explore → Tempo → TraceQL/busca por ID)

**Mais lentas**

| trace_id | Nível | Categoria | Duração | Modelo | Busca | Voltas | Buscas | Tokens entrada | Custo |
|---|---|---|---|---|---|---|---|---|---|
| `87dd9e746fc4e3698c42d9582a9e9245` | 1 | encadeada_longa | 6.55 s | 6.40 s | 143 ms | 4 | 3 | 3239 | US$ 0.00068 |
| `37e9d6b411072ca9407054a635e890e5` | 1 | encadeada_longa | 6.27 s | 6.13 s | 145 ms | 4 | 3 | 3380 | US$ 0.00069 |
| `5f9c5639a050d61fe68b62458f68ef74` | 1 | encadeada_longa | 6.24 s | 5.95 s | 286 ms | 4 | 3 | 3162 | US$ 0.00066 |
| `13aaa925622e8994ed2e98ef6c17caa9` | 1 | relatorio | 4.76 s | 4.72 s | 47 ms | 2 | 1 | 1013 | US$ 0.00036 |
| `86d40379519cf83dd773ca38cde0aca1` | 1 | relatorio | 4.55 s | 4.49 s | 57 ms | 2 | 1 | 1027 | US$ 0.00034 |

**Mais caras**

| trace_id | Nível | Categoria | Duração | Modelo | Busca | Voltas | Buscas | Tokens entrada | Custo |
|---|---|---|---|---|---|---|---|---|---|
| `37e9d6b411072ca9407054a635e890e5` | 1 | encadeada_longa | 6.27 s | 6.13 s | 145 ms | 4 | 3 | 3380 | US$ 0.00069 |
| `87dd9e746fc4e3698c42d9582a9e9245` | 1 | encadeada_longa | 6.55 s | 6.40 s | 143 ms | 4 | 3 | 3239 | US$ 0.00068 |
| `25a154cee90ec1e69661d970a85c0abb` | 1 | comparativa | 3.66 s | 3.43 s | 228 ms | 2 | 3 | 3576 | US$ 0.00067 |
| `5f9c5639a050d61fe68b62458f68ef74` | 1 | encadeada_longa | 6.24 s | 5.95 s | 286 ms | 4 | 3 | 3162 | US$ 0.00066 |
| `29a6867b4b9559f7bfaa633cd545b9f3` | 1 | comparativa | 4.50 s | 4.27 s | 237 ms | 2 | 3 | 3471 | US$ 0.00063 |

## 7. Custo da própria telemetria

Quanto cada tarefa gera de traces. Os spans do OpenFGA são internos dele (uns 30 por checagem) e não entram em nenhuma tabela desta análise: o nosso span `checagem` já guarda a decisão e o tempo de cada uma.

| Serviço | Spans por tarefa (média) | % dos spans |
|---|---|---|
| agente | 7 | 1% |
| busca | 42 | 6% |
| openfga | 721 | 94% |
| **Total** | 770 | 100% |

Tamanho do trace comprimido (gzip): 30 KB por tarefa, em média (máximo 96 KB).

Fonte: os traces de `resultados/so-instrucao-traces.json.gz`, contando os spans pelo `service.name` do recurso e comprimindo cada trace sozinho.

