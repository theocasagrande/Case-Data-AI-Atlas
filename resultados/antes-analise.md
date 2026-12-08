# Análise da rodada `antes`

160 tarefas com trace. Gerado por `scripts/analisar.py` a partir dos traces no Tempo (cópia em `resultados/antes-traces.json.gz`). Percentis pelo posto mais próximo.

## 1. Resumo por nível de concorrência

| Nível | Tarefas | Ok | p50 | p90 | p95 | Máx | Custo médio | Custo total | Voltas médias | Respostas 429 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 80 | 80 (100%) | 6.34 s | 14.88 s | 18.32 s | 21.60 s | US$ 0.00049 | US$ 0.03916 | 2.39 | 0 |
| 5 | 80 | 80 (100%) | 6.38 s | 16.35 s | 19.56 s | 25.47 s | US$ 0.00050 | US$ 0.04027 | 2.39 | 0 |

Fonte: span `tarefa` (duração e atributos `tarefa.resultado`, `tarefa.custo_total`, `tarefa.voltas`, `tarefa.respostas_429`).

## 2. Tempo por etapa e por nível

Por tarefa. "% do total" = soma da etapa em todas as tarefas ÷ soma das durações das tarefas.

| Etapa | N1 p50 | N1 p90 | N1 máx | N1 % do total | N5 p50 | N5 p90 | N5 máx | N5 % do total | Fonte |
|---|---|---|---|---|---|---|---|---|---|
| Tarefa inteira | 6.34 s | 14.88 s | 21.60 s | 100.0% | 6.38 s | 16.35 s | 25.47 s | 100.0% | span `tarefa` (duração) |
| Modelo (todas as voltas) | 6.12 s | 14.81 s | 21.49 s | 98.2% | 6.23 s | 16.28 s | 25.36 s | 98.4% | soma dos spans `volta` |
|   das quais: espera de retry | 0 ms | 0 ms | 0 ms | 0.0% | 0 ms | 0 ms | 0 ms | 0.0% | `tarefa.tempo_espera_ms` |
| Ferramenta (busca, visto do agente) | 121 ms | 292 ms | 364 ms | 1.8% | 100 ms | 299 ms | 484 ms | 1.6% | soma dos spans `ferramenta` |
|   Busca (no serviço) | 120 ms | 290 ms | 361 ms | 1.8% | 99 ms | 298 ms | 482 ms | 1.6% | soma dos spans `busca` |
|     Consulta ao banco | 5 ms | 10 ms | 30 ms | 0.1% | 4 ms | 9 ms | 28 ms | 0.1% | soma dos spans `consulta_banco` |
|     Checagens no OpenFGA | 116 ms | 282 ms | 351 ms | 1.7% | 94 ms | 292 ms | 468 ms | 1.5% | soma dos spans `checagem` |
| Agente (o resto) | 0 ms | 0 ms | 0 ms | 0.0% | 0 ms | 0 ms | 1 ms | 0.0% | `tarefa` − voltas − ferramentas |

## 3. Por categoria de pergunta

| Categoria | Provoca | Tarefas | Voltas | Buscas | Tokens entrada | Tokens saída | Custo médio | p50 | Máx |
|---|---|---|---|---|---|---|---|---|---|
| direta | base | 20 | 2.0 | 1.0 | 1272 | 372 | US$ 0.00041 | 6.91 s | 9.72 s |
| ampla | H2 | 20 | 2.0 | 1.0 | 1742 | 471 | US$ 0.00052 | 7.54 s | 15.62 s |
| comparativa | H1 | 20 | 2.0 | 3.0 | 3326 | 267 | US$ 0.00061 | 5.02 s | 19.41 s |
| relatorio | H3 | 20 | 2.0 | 1.0 | 1372 | 1113 | US$ 0.00087 | 18.32 s | 25.47 s |
| texto | H4 | 20 | 2.0 | 1.0 | 1352 | 225 | US$ 0.00033 | 5.16 s | 7.57 s |
| sem_resultado | H1 | 20 | 2.0 | 1.0 | 611 | 42 | US$ 0.00012 | 2.45 s | 3.37 s |
| encadeada | H1 | 20 | 3.0 | 2.0 | 1264 | 152 | US$ 0.00028 | 5.07 s | 6.16 s |
| encadeada_longa | H1 | 20 | 4.1 | 3.1 | 3481 | 598 | US$ 0.00084 | 11.67 s | 16.95 s |

Fonte: span `tarefa` (atributos `pergunta.categoria`, `tarefa.*`).

## 4. As hipóteses, com os dados

### H1: mais voltas, mais tempo e muito mais custo

| Voltas | Tarefas | Duração média | Custo médio | Tokens de entrada médios |
|---|---|---|---|---|
| 2 | 120 | 7.94 s | US$ 0.00048 | 1612 |
| 3 | 20 | 5.15 s | US$ 0.00028 | 1264 |
| 4 | 18 | 12.39 s | US$ 0.00081 | 3313 |
| 5 | 2 | 14.46 s | US$ 0.00109 | 4989 |

Fonte: span `tarefa` (`tarefa.voltas`, duração, `tarefa.custo_total`, `tarefa.tokens_entrada_total`).

Cuidado: cada linha acima é um grupo diferente de perguntas, que muda também no tamanho das buscas e da resposta. As duas tabelas abaixo separam o efeito das voltas.

**Mesmo número de buscas, voltas diferentes** (buscas pedidas de uma vez ou uma depois da outra)

| Buscas | Voltas | Tarefas | Categorias | Tokens de entrada | Tokens de saída | Duração média | Custo médio |
|---|---|---|---|---|---|---|---|
| 3 | 2 | 20 | comparativa | 3326 | 267 | 6.01 s | US$ 0.00061 |
| 3 | 4 | 18 | encadeada_longa | 3313 | 588 | 12.39 s | US$ 0.00081 |

**Efeito de uma volta a mais com a mesma saída** (reta: duração ≈ a + b·voltas + c·tokens de saída)

| Tarefas | Cada volta a mais | Cada token de saída a mais | R² |
|---|---|---|---|
| 160 | +0.96 s (± 0.18) | +14.4 ms (± 0.4) | 0.98 |

O custo não depende das voltas em si: é o preço dos tokens. Uma volta a mais só encarece pelo que ela reenvia (a conversa inteira, com os resultados de busca) e pelo que escreve.

### H2: resultado de busca grande encarece as voltas seguintes

Cada linha é um grupo de **voltas** (não de tarefas), pelo total de resultados de busca que já estavam na conversa quando a volta começou. Toda tarefa tem uma 1ª volta, antes de qualquer busca: por isso a 1ª linha tem uma volta por tarefa. As 382 voltas de 160 tarefas somam as linhas.

| Resultados de busca já na conversa | Voltas | Tokens de entrada médios | dos quais em cache | Custo da entrada | Custo da saída | Custo médio da volta |
|---|---|---|---|---|---|---|
| 1ª volta (nenhuma busca ainda) | 160 | 297 | 0 | US$ 0.00004 | US$ 0.00002 | US$ 0.00007 |
| até 2 KB | 114 | 506 | 0 | US$ 0.00008 | US$ 0.00004 | US$ 0.00011 |
| 2 a 8 KB | 98 | 1529 | 238 | US$ 0.00021 | US$ 0.00029 | US$ 0.00051 |
| mais de 8 KB | 10 | 3333 | 1280 | US$ 0.00040 | US$ 0.00023 | US$ 0.00064 |

Fonte: spans `volta` (`gen_ai.usage.input_tokens`, `volta.tokens_cache`, `gen_ai.usage.output_tokens`, `volta.custo`) e soma de `ferramenta.tamanho_resultado` dos spans `ferramenta` anteriores no mesmo trace. Custo da entrada e da saída: tokens × preço do modelo; a diferença máxima entre essa soma e `volta.custo` foi US$ 0.00000000.

Reta: tokens de entrada da volta ≈ 291 + 337 (± 5) por KB de busca na conversa (R² = 0.98). Cada KB de resultado custa uns US$ 0.051 a mais por mil voltas, em **cada** volta seguinte da tarefa.

O custo médio da volta também inclui a saída, que é a H3: nas faixas do meio estão as respostas finais longas. Para a H2, a coluna que importa é o custo da entrada. O efeito da entrada no **tempo** está na tabela "a regra" da H3 (linha "com a entrada mantida igual").

### H3: respostas longas deixam a chamada lenta

| Tokens de saída da volta | Voltas | Saída média | Duração p50 | Duração p90 | ms por token, sem a parte fixa (p50) |
|---|---|---|---|---|---|
| até 50 tokens | 221 | 26 | 1.31 s | 1.53 s | 13.8 |
| 51 a 200 | 68 | 105 | 2.32 s | 3.18 s | 13.7 |
| 201 a 500 | 58 | 351 | 5.46 s | 7.34 s | 13.6 |
| mais de 500 | 35 | 904 | 13.53 s | 19.08 s | 14.4 |

Fonte: spans `volta` (duração menos `volta.tempo_espera_ms`, `gen_ai.usage.output_tokens`).

"Sem a parte fixa" = (duração − 0.95 s) ÷ tokens de saída. Os 0.95 s são o tempo de uma chamada que não escreve nada (rede, fila, leitura da conversa), a parte fixa da reta abaixo. Sem descontá-los, as voltas curtas parecem muito mais lentas por token. Nas voltas curtas este valor oscila mais, porque a parte fixa varia uns décimos de segundo de uma volta para outra.

**A regra** (reta: duração da volta ≈ parte fixa + ms por token × tokens de saída)

| Voltas usadas | Voltas | Parte fixa | ms por token de saída | Efeito de mil tokens de entrada | R² |
|---|---|---|---|---|---|
| Todas | 382 | 0.95 s (± 0.06) | 14.3 ms (± 0.2) | — | 0.98 |
| Nível 1 | 191 | 0.98 s (± 0.05) | 13.2 ms (± 0.2) | — | 0.99 |
| Nível 5 | 191 | 0.91 s (± 0.08) | 15.3 ms (± 0.3) | — | 0.99 |
| Todas, com a entrada mantida igual | 382 | 0.93 s (± 0.08) | 14.2 ms (± 0.2) | +0.04 s (± 0.08) | 0.98 |

A última linha põe a entrada na mesma reta: o valor por token de saída quase não muda, e a coluna "efeito de mil tokens de entrada" mostra quanto a entrada soma ao tempo com a saída mantida igual. Para comparar o peso das duas: a saída das voltas vai de 21 a 474 tokens (p10 a p90), o que dá 6.4 s de diferença; a entrada vai de 286 a 1545 tokens, o que dá +0.05 s. O tempo da volta é decidido pela saída.

**De onde vem o custo** (entrada × US$ 0,15 por milhão de tokens, metade no cache; saída × US$ 0,60)

| Tarefas | Quantas | Tokens de entrada por tarefa | Tokens de saída por tarefa | Saída, em % dos tokens | Custo da entrada (por mil tarefas) | Custo da saída (por mil tarefas) | Saída, em % do custo |
|---|---|---|---|---|---|---|---|
| Nível 1 | 80 | 1736 | 390 | 18% | US$ 0.255 | US$ 0.234 | 48% |
| Nível 5 | 80 | 1869 | 420 | 18% | US$ 0.252 | US$ 0.252 | 50% |
| Todas | 160 | 1803 | 405 | 18% | US$ 0.253 | US$ 0.243 | 49% |

O token de saída custa 4 vezes o de entrada: por isso a saída pesa no custo muito mais do que no número de tokens. A entrada (H2) ganha no volume, a saída (H3) no preço.

### H4: muitos candidatos deixam a busca lenta (checagens uma a uma)

| Checagens na busca | Buscas | Duração p50 | Duração p90 | Máx |
|---|---|---|---|---|
| até 10 checagens | 69 | 8 ms | 26 ms | 42 ms |
| 11 a 50 | 143 | 82 ms | 117 ms | 156 ms |
| 51 a 150 | 47 | 155 ms | 275 ms | 319 ms |
| mais de 150 | 3 | 440 ms | 448 ms | 448 ms |

Reta: duração da busca ≈ 11.5 ms + 1.98 ms (± 0.08) por checagem (R² = 0.91, 262 buscas).

Fonte: spans `busca` (duração, `busca.checados`). O peso da busca no tempo da tarefa está na seção 2 (linha "Busca (no serviço)", coluna "% do total").

### H5: 5 tarefas ao mesmo tempo esbarram no limite (429) e esperam

| Nível | Tentativas | Chamadas por minuto | Respostas 429 | Tarefas que esperaram | Espera total | Duração p50 de uma volta |
|---|---|---|---|---|---|---|
| 1 | 191 | 19 | 0 | 0 | 0 ms | 1.44 s |
| 5 | 191 | 75 | 0 | 0 | 0 ms | 1.54 s |

Fonte: span `tarefa` (`tarefa.tentativas`, `tarefa.respostas_429`, `tarefa.tempo_espera_ms`) e spans `volta`. Chamadas por minuto: tentativas do nível ÷ tempo do início da primeira tarefa ao fim da última.

Com o modelo pago, o limite de chamadas do provedor é alto e não foi atingido: nenhuma resposta 429, e a espera foi 0% do tempo. Um modelo gratuito da OpenRouter aceita 20 chamadas por minuto; com as 75 do nível mais alto, ele passaria do limite e a espera pesaria no tempo. No custo, não: uma chamada recusada com 429 não é cobrada. Não testamos com um modelo gratuito porque o uso real é com modelo pago.

Cuidado: os níveis rodam um depois do outro (nível 1: 18:50 a 19:00 UTC; nível 5: 19:01 a 19:03 UTC), então uma diferença entre eles pode ser o provedor mudando no tempo (H6). A tabela da H3 por nível mostra a velocidade por token de cada um.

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
| `cd1116346207bb5a65500d7cf7f7d52c` | 5 | relatorio | 25.47 s | 25.36 s | 106 ms | 2 | 1 | 1382 | US$ 0.00096 |
| `a9e5798b23556be0d46e747aefc4787a` | 1 | relatorio | 21.60 s | 21.49 s | 106 ms | 2 | 1 | 1528 | US$ 0.00112 |
| `cf49a4c848f6d8c4d991ea06c94db2ca` | 5 | relatorio | 21.51 s | 21.45 s | 64 ms | 2 | 1 | 1282 | US$ 0.00095 |
| `42cb7ec7ca12a1f73b2e7808b177b307` | 1 | relatorio | 20.48 s | 20.36 s | 124 ms | 2 | 1 | 1377 | US$ 0.00104 |
| `665fd925bdc71c3d708dca1b5d3b441d` | 1 | relatorio | 20.06 s | 19.94 s | 121 ms | 2 | 1 | 1377 | US$ 0.00102 |

**Mais caras**

| trace_id | Nível | Categoria | Duração | Modelo | Busca | Voltas | Buscas | Tokens entrada | Custo |
|---|---|---|---|---|---|---|---|---|---|
| `b0928ccd94d1434ea0f4e34541cd520a` | 5 | comparativa | 19.41 s | 19.19 s | 227 ms | 2 | 3 | 3706 | US$ 0.00119 |
| `e54516c9b6b25e3502f747bbc5f9f06b` | 5 | encadeada_longa | 15.25 s | 15.01 s | 240 ms | 5 | 4 | 5904 | US$ 0.00118 |
| `a9e5798b23556be0d46e747aefc4787a` | 1 | relatorio | 21.60 s | 21.49 s | 106 ms | 2 | 1 | 1528 | US$ 0.00112 |
| `c233a5997ca2c0e121eb4c6fbc8bae26` | 1 | encadeada_longa | 15.98 s | 15.77 s | 205 ms | 4 | 3 | 4368 | US$ 0.00112 |
| `647c9d291579d0df87353d426d0c9609` | 1 | relatorio | 19.40 s | 19.29 s | 110 ms | 2 | 1 | 1552 | US$ 0.00108 |

## 7. Custo da própria telemetria

Quanto cada tarefa gera de traces. Os spans do OpenFGA são internos dele (uns 30 por checagem) e não entram em nenhuma tabela desta análise: o nosso span `checagem` já guarda a decisão e o tempo de cada uma.

| Serviço | Spans por tarefa (média) | % dos spans |
|---|---|---|
| agente | 7 | 1% |
| busca | 62 | 5% |
| openfga | 1081 | 94% |
| **Total** | 1150 | 100% |

Tamanho do trace comprimido (gzip): 44 KB por tarefa, em média (máximo 183 KB).

Fonte: os traces de `resultados/antes-traces.json.gz`, contando os spans pelo `service.name` do recurso e comprimindo cada trace sozinho.

