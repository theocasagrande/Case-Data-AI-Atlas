# Análise da rodada `antes2`

160 tarefas com trace. Gerado por `scripts/analisar.py` a partir dos traces no Tempo (cópia em `resultados/antes2-traces.json.gz`). Percentis pelo posto mais próximo.

## 1. Resumo por nível de concorrência

| Nível | Tarefas | Ok | p50 | p90 | p95 | Máx | Custo médio | Custo total | Voltas médias | Respostas 429 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 80 | 80 (100%) | 6.24 s | 15.87 s | 18.14 s | 21.05 s | US$ 0.00054 | US$ 0.04300 | 2.40 | 0 |
| 5 | 80 | 80 (100%) | 5.49 s | 14.81 s | 18.51 s | 21.34 s | US$ 0.00051 | US$ 0.04048 | 2.39 | 0 |

Fonte: span `tarefa` (duração e atributos `tarefa.resultado`, `tarefa.custo_total`, `tarefa.voltas`, `tarefa.respostas_429`).

## 2. Tempo por etapa e por nível

Por tarefa. "% do total" = soma da etapa em todas as tarefas ÷ soma das durações das tarefas.

| Etapa | N1 p50 | N1 p90 | N1 máx | N1 % do total | N5 p50 | N5 p90 | N5 máx | N5 % do total | Fonte |
|---|---|---|---|---|---|---|---|---|---|
| Tarefa inteira | 6.24 s | 15.87 s | 21.05 s | 100.0% | 5.49 s | 14.81 s | 21.34 s | 100.0% | span `tarefa` (duração) |
| Modelo (todas as voltas) | 6.15 s | 15.78 s | 20.89 s | 98.2% | 5.39 s | 14.56 s | 21.27 s | 98.2% | soma dos spans `volta` |
|   das quais: espera de retry | 0 ms | 0 ms | 0 ms | 0.0% | 0 ms | 0 ms | 0 ms | 0.0% | `tarefa.tempo_espera_ms` |
| Ferramenta (busca, visto do agente) | 112 ms | 288 ms | 522 ms | 1.8% | 105 ms | 275 ms | 481 ms | 1.8% | soma dos spans `ferramenta` |
|   Busca (no serviço) | 111 ms | 286 ms | 521 ms | 1.8% | 104 ms | 274 ms | 480 ms | 1.8% | soma dos spans `busca` |
|     Consulta ao banco | 5 ms | 13 ms | 17 ms | 0.1% | 5 ms | 9 ms | 16 ms | 0.1% | soma dos spans `consulta_banco` |
|     Checagens no OpenFGA | 107 ms | 276 ms | 511 ms | 1.7% | 102 ms | 270 ms | 473 ms | 1.7% | soma dos spans `checagem` |
| Agente (o resto) | 0 ms | 0 ms | 1 ms | 0.0% | 0 ms | 0 ms | 2 ms | 0.0% | `tarefa` − voltas − ferramentas |

## 3. Por categoria de pergunta

| Categoria | Provoca | Tarefas | Voltas | Buscas | Tokens entrada | Tokens saída | Custo médio | p50 | Máx |
|---|---|---|---|---|---|---|---|---|---|
| direta | base | 20 | 2.0 | 1.0 | 1272 | 384 | US$ 0.00041 | 7.31 s | 9.90 s |
| ampla | H2 | 20 | 2.0 | 1.0 | 2198 | 623 | US$ 0.00066 | 11.76 s | 15.34 s |
| comparativa | H1 | 20 | 2.0 | 3.0 | 3349 | 270 | US$ 0.00064 | 4.80 s | 13.65 s |
| relatorio | H3 | 20 | 2.0 | 1.0 | 1375 | 1159 | US$ 0.00089 | 18.14 s | 21.34 s |
| texto | H4 | 20 | 2.0 | 1.0 | 1348 | 199 | US$ 0.00032 | 4.45 s | 6.75 s |
| sem_resultado | H1 | 20 | 2.0 | 1.0 | 611 | 44 | US$ 0.00012 | 2.47 s | 4.36 s |
| encadeada | H1 | 20 | 3.0 | 2.0 | 1265 | 154 | US$ 0.00028 | 4.65 s | 6.12 s |
| encadeada_longa | H1 | 20 | 4.2 | 3.1 | 3572 | 585 | US$ 0.00085 | 11.43 s | 17.75 s |

Fonte: span `tarefa` (atributos `pergunta.categoria`, `tarefa.*`).

## 4. As hipóteses, com os dados

### H1: mais voltas, mais tempo e muito mais custo

| Voltas | Tarefas | Duração média | Custo médio | Tokens de entrada médios |
|---|---|---|---|---|
| 2 | 120 | 7.86 s | US$ 0.00051 | 1692 |
| 3 | 20 | 4.84 s | US$ 0.00028 | 1265 |
| 4 | 17 | 11.64 s | US$ 0.00078 | 3131 |
| 5 | 3 | 12.87 s | US$ 0.00124 | 6071 |

Fonte: span `tarefa` (`tarefa.voltas`, duração, `tarefa.custo_total`, `tarefa.tokens_entrada_total`).

Cuidado: cada linha acima é um grupo diferente de perguntas, que muda também no tamanho das buscas e da resposta. As duas tabelas abaixo separam o efeito das voltas.

**Mesmo número de buscas, voltas diferentes** (buscas pedidas de uma vez ou uma depois da outra)

| Buscas | Voltas | Tarefas | Categorias | Tokens de entrada | Tokens de saída | Duração média | Custo médio |
|---|---|---|---|---|---|---|---|
| 3 | 2 | 20 | comparativa | 3349 | 270 | 5.54 s | US$ 0.00064 |
| 3 | 4 | 17 | encadeada_longa | 3131 | 570 | 11.64 s | US$ 0.00078 |

**Efeito de uma volta a mais com a mesma saída** (reta: duração ≈ a + b·voltas + c·tokens de saída)

| Tarefas | Cada volta a mais | Cada token de saída a mais | R² |
|---|---|---|---|
| 160 | +0.94 s (± 0.15) | +13.1 ms (± 0.3) | 0.98 |

O custo não depende das voltas em si: é o preço dos tokens. Uma volta a mais só encarece pelo que ela reenvia (a conversa inteira, com os resultados de busca) e pelo que escreve.

### H2: resultado de busca grande encarece as voltas seguintes

Cada linha é um grupo de **voltas** (não de tarefas), pelo total de resultados de busca que já estavam na conversa quando a volta começou. Toda tarefa tem uma 1ª volta, antes de qualquer busca: por isso a 1ª linha tem uma volta por tarefa. As 383 voltas de 160 tarefas somam as linhas.

| Resultados de busca já na conversa | Voltas | Tokens de entrada médios | dos quais em cache | Custo da entrada | Custo da saída | Custo médio da volta |
|---|---|---|---|---|---|---|
| 1ª volta (nenhuma busca ainda) | 160 | 297 | 0 | US$ 0.00004 | US$ 0.00002 | US$ 0.00007 |
| até 2 KB | 121 | 520 | 0 | US$ 0.00008 | US$ 0.00004 | US$ 0.00012 |
| 2 a 8 KB | 91 | 1650 | 262 | US$ 0.00023 | US$ 0.00034 | US$ 0.00057 |
| mais de 8 KB | 11 | 3558 | 861 | US$ 0.00047 | US$ 0.00017 | US$ 0.00064 |

Fonte: spans `volta` (`gen_ai.usage.input_tokens`, `volta.tokens_cache`, `gen_ai.usage.output_tokens`, `volta.custo`) e soma de `ferramenta.tamanho_resultado` dos spans `ferramenta` anteriores no mesmo trace. Custo da entrada e da saída: tokens × preço do modelo; a diferença máxima entre essa soma e `volta.custo` foi US$ 0.00000000.

Reta: tokens de entrada da volta ≈ 298 + 330 (± 5) por KB de busca na conversa (R² = 0.98). Cada KB de resultado custa uns US$ 0.049 a mais por mil voltas, em **cada** volta seguinte da tarefa.

O custo médio da volta também inclui a saída, que é a H3: nas faixas do meio estão as respostas finais longas. Para a H2, a coluna que importa é o custo da entrada. O efeito da entrada no **tempo** está na tabela "a regra" da H3 (linha "com a entrada mantida igual").

### H3: respostas longas deixam a chamada lenta

| Tokens de saída da volta | Voltas | Saída média | Duração p50 | Duração p90 | ms por token, sem a parte fixa (p50) |
|---|---|---|---|---|---|
| até 50 tokens | 222 | 26 | 1.24 s | 1.48 s | 11.8 |
| 51 a 200 | 72 | 108 | 2.20 s | 3.10 s | 12.4 |
| 201 a 500 | 51 | 374 | 5.92 s | 7.26 s | 12.7 |
| mais de 500 | 38 | 940 | 12.50 s | 18.11 s | 13.2 |

Fonte: spans `volta` (duração menos `volta.tempo_espera_ms`, `gen_ai.usage.output_tokens`).

"Sem a parte fixa" = (duração − 0.94 s) ÷ tokens de saída. Os 0.94 s são o tempo de uma chamada que não escreve nada (rede, fila, leitura da conversa), a parte fixa da reta abaixo. Sem descontá-los, as voltas curtas parecem muito mais lentas por token. Nas voltas curtas este valor oscila mais, porque a parte fixa varia uns décimos de segundo de uma volta para outra.

**A regra** (reta: duração da volta ≈ parte fixa + ms por token × tokens de saída)

| Voltas usadas | Voltas | Parte fixa | ms por token de saída | Efeito de mil tokens de entrada | R² |
|---|---|---|---|---|---|
| Todas | 383 | 0.94 s (± 0.05) | 13.1 ms (± 0.2) | — | 0.99 |
| Nível 1 | 192 | 0.94 s (± 0.06) | 13.0 ms (± 0.2) | — | 0.99 |
| Nível 5 | 191 | 0.94 s (± 0.09) | 13.2 ms (± 0.3) | — | 0.98 |
| Todas, com a entrada mantida igual | 383 | 0.94 s (± 0.07) | 13.1 ms (± 0.2) | +0.00 s (± 0.07) | 0.99 |

A última linha põe a entrada na mesma reta: o valor por token de saída quase não muda, e a coluna "efeito de mil tokens de entrada" mostra quanto a entrada soma ao tempo com a saída mantida igual. Para comparar o peso das duas: a saída das voltas vai de 21 a 500 tokens (p10 a p90), o que dá 6.3 s de diferença; a entrada vai de 286 a 2152 tokens, o que dá +0.00 s. O tempo da volta é decidido pela saída.

**De onde vem o custo** (entrada × US$ 0,15 por milhão de tokens, metade no cache; saída × US$ 0,60)

| Tarefas | Quantas | Tokens de entrada por tarefa | Tokens de saída por tarefa | Saída, em % dos tokens | Custo da entrada (por mil tarefas) | Custo da saída (por mil tarefas) | Saída, em % do custo |
|---|---|---|---|---|---|---|---|
| Nível 1 | 80 | 1892 | 439 | 19% | US$ 0.274 | US$ 0.263 | 49% |
| Nível 5 | 80 | 1855 | 416 | 18% | US$ 0.257 | US$ 0.249 | 49% |
| Todas | 160 | 1874 | 427 | 19% | US$ 0.265 | US$ 0.256 | 49% |

O token de saída custa 4 vezes o de entrada: por isso a saída pesa no custo muito mais do que no número de tokens. A entrada (H2) ganha no volume, a saída (H3) no preço.

### H4: muitos candidatos deixam a busca lenta (checagens uma a uma)

| Checagens na busca | Buscas | Duração p50 | Duração p90 | Máx |
|---|---|---|---|---|
| até 10 checagens | 72 | 7 ms | 28 ms | 60 ms |
| 11 a 50 | 135 | 76 ms | 114 ms | 160 ms |
| 51 a 150 | 52 | 175 ms | 247 ms | 343 ms |
| mais de 150 | 4 | 448 ms | 521 ms | 521 ms |

Reta: duração da busca ≈ 11.8 ms + 1.95 ms (± 0.06) por checagem (R² = 0.94, 263 buscas).

Fonte: spans `busca` (duração, `busca.checados`). O peso da busca no tempo da tarefa está na seção 2 (linha "Busca (no serviço)", coluna "% do total").

### H5: 5 tarefas ao mesmo tempo esbarram no limite (429) e esperam

| Nível | Tentativas | Chamadas por minuto | Respostas 429 | Tarefas que esperaram | Espera total | Duração p50 de uma volta |
|---|---|---|---|---|---|---|
| 1 | 192 | 18 | 0 | 0 | 0 ms | 1.42 s |
| 5 | 191 | 85 | 0 | 0 | 0 ms | 1.41 s |

Fonte: span `tarefa` (`tarefa.tentativas`, `tarefa.respostas_429`, `tarefa.tempo_espera_ms`) e spans `volta`. Chamadas por minuto: tentativas do nível ÷ tempo do início da primeira tarefa ao fim da última.

Com o modelo pago, o limite de chamadas do provedor é alto e não foi atingido: nenhuma resposta 429, e a espera foi 0% do tempo. Um modelo gratuito da OpenRouter aceita 20 chamadas por minuto; com as 85 do nível mais alto, ele passaria do limite e a espera pesaria no tempo. No custo, não: uma chamada recusada com 429 não é cobrada. Não testamos com um modelo gratuito porque o uso real é com modelo pago.

Cuidado: os níveis rodam um depois do outro (nível 1: 19:13 a 19:24 UTC; nível 5: 19:25 a 19:27 UTC), então uma diferença entre eles pode ser o provedor mudando no tempo (H6). A tabela da H3 por nível mostra a velocidade por token de cada um.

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
| `51fa7f0e2b7bfa9c39d336ecbd3722df` | 5 | relatorio | 21.34 s | 21.27 s | 64 ms | 2 | 1 | 1282 | US$ 0.00092 |
| `87c36310c8ec60199cd022e3db707873` | 1 | relatorio | 21.05 s | 20.89 s | 159 ms | 2 | 1 | 1547 | US$ 0.00116 |
| `e34656db059a016af54bdc932eeec0c9` | 5 | relatorio | 20.98 s | 20.87 s | 110 ms | 2 | 1 | 1552 | US$ 0.00108 |
| `a3182bf94c320f5de78f205fad81a4d9` | 1 | relatorio | 19.41 s | 19.30 s | 115 ms | 2 | 1 | 1566 | US$ 0.00106 |
| `e4e626c3cbb8fa1fabca5048947970b3` | 1 | relatorio | 19.14 s | 19.08 s | 64 ms | 2 | 1 | 1233 | US$ 0.00089 |

**Mais caras**

| trace_id | Nível | Categoria | Duração | Modelo | Busca | Voltas | Buscas | Tokens entrada | Custo |
|---|---|---|---|---|---|---|---|---|---|
| `7aa89d1a17382f4e1760fd77acdb9dbe` | 1 | encadeada_longa | 17.75 s | 17.32 s | 424 ms | 5 | 4 | 9611 | US$ 0.00186 |
| `87c36310c8ec60199cd022e3db707873` | 1 | relatorio | 21.05 s | 20.89 s | 159 ms | 2 | 1 | 1547 | US$ 0.00116 |
| `09dcf2e6435369bdb44b501664efd3c9` | 1 | encadeada_longa | 11.67 s | 11.33 s | 334 ms | 5 | 4 | 5304 | US$ 0.00114 |
| `e34656db059a016af54bdc932eeec0c9` | 5 | relatorio | 20.98 s | 20.87 s | 110 ms | 2 | 1 | 1552 | US$ 0.00108 |
| `fb0b82871b60976f234909b5d7f59975` | 1 | comparativa | 13.65 s | 13.38 s | 270 ms | 2 | 3 | 3349 | US$ 0.00108 |

## 6. Comparação com `antes` (mesmas perguntas, mesmos usuários, mesmos níveis)

| Nível | Medida | antes | antes2 | Variação |
|---|---|---|---|---|
| 1 | Duração p50 | 6.34 s | 6.24 s | -2% |
| 1 | Duração p90 | 14.88 s | 15.87 s | +7% |
| 1 | Busca p50 | 81 ms | 76 ms | -5% |
| 1 | Busca p90 | 146 ms | 179 ms | +23% |
| 1 | Modelo p50 | 6.12 s | 6.15 s | +0% |
| 1 | Custo médio | US$ 0.00049 | US$ 0.00054 | +10% |
| 1 | Custo da entrada (por tarefa) | US$ 0.00026 | US$ 0.00027 | +7% |
| 1 | Custo da saída (por tarefa) | US$ 0.00023 | US$ 0.00026 | +12% |
| 1 | Tokens de saída médios | 390 | 439 | +12% |
| 1 | Tamanho médio da resposta (caracteres) | 1276 | 1353 | +6% |
| 1 | Respostas cortadas pelo teto | 0% | 0% | +0 p.p. |
| 1 | Taxa de sucesso | 100% | 100% | +0 p.p. |
| 5 | Duração p50 | 6.38 s | 5.49 s | -14% |
| 5 | Duração p90 | 16.35 s | 14.81 s | -9% |
| 5 | Busca p50 | 74 ms | 66 ms | -10% |
| 5 | Busca p90 | 184 ms | 191 ms | +3% |
| 5 | Modelo p50 | 6.23 s | 5.39 s | -14% |
| 5 | Custo médio | US$ 0.00050 | US$ 0.00051 | +1% |
| 5 | Custo da entrada (por tarefa) | US$ 0.00025 | US$ 0.00026 | +2% |
| 5 | Custo da saída (por tarefa) | US$ 0.00025 | US$ 0.00025 | -1% |
| 5 | Tokens de saída médios | 420 | 416 | -1% |
| 5 | Tamanho médio da resposta (caracteres) | 1333 | 1330 | -0% |
| 5 | Respostas cortadas pelo teto | 0% | 0% | +0 p.p. |
| 5 | Taxa de sucesso | 100% | 100% | +0 p.p. |

Fonte: span `tarefa` de cada rodada (duração, `tarefa.custo_total`, `tarefa.tokens_saida_total`, `resposta.caracteres`, `resposta.cortada`) e spans `volta` e `busca`.

**Por categoria (os dois níveis juntos)**

| Categoria | p50 antes | p50 antes2 | Variação | Média antes | Média antes2 | Variação | Custo antes | Custo antes2 | Variação | Tokens de saída | Cortadas |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direta | 6.91 s | 7.31 s | +6% | 7.28 s | 6.99 s | -4% | US$ 0.00041 | US$ 0.00041 | +1% | 372 → 384 (+3%) | 0/20 |
| ampla | 7.54 s | 11.76 s | +56% | 8.69 s | 10.33 s | +19% | US$ 0.00052 | US$ 0.00066 | +28% | 471 → 623 (+32%) | 0/20 |
| comparativa | 5.02 s | 4.80 s | -4% | 6.01 s | 5.54 s | -8% | US$ 0.00061 | US$ 0.00064 | +5% | 267 → 270 (+1%) | 0/20 |
| relatorio | 18.32 s | 18.14 s | -1% | 17.84 s | 17.06 s | -4% | US$ 0.00087 | US$ 0.00089 | +3% | 1113 → 1159 (+4%) | 0/20 |
| texto | 5.16 s | 4.45 s | -14% | 5.32 s | 4.64 s | -13% | US$ 0.00033 | US$ 0.00032 | -5% | 225 → 199 (-12%) | 0/20 |
| sem_resultado | 2.45 s | 2.47 s | +1% | 2.54 s | 2.57 s | +1% | US$ 0.00012 | US$ 0.00012 | +1% | 42 → 44 (+4%) | 0/20 |
| encadeada | 5.07 s | 4.65 s | -8% | 5.15 s | 4.84 s | -6% | US$ 0.00028 | US$ 0.00028 | +0% | 152 → 154 (+1%) | 0/20 |
| encadeada_longa | 11.67 s | 11.43 s | -2% | 12.60 s | 11.82 s | -6% | US$ 0.00084 | US$ 0.00085 | +1% | 598 → 585 (-2%) | 0/20 |

Com 20 tarefas por categoria, o p50 de uma categoria é instável; a média e os tokens de saída mostram melhor o que mudou.

## 7. Custo da própria telemetria

Quanto cada tarefa gera de traces. Os spans do OpenFGA são internos dele (uns 30 por checagem) e não entram em nenhuma tabela desta análise: o nosso span `checagem` já guarda a decisão e o tempo de cada uma.

| Serviço | Spans por tarefa (média) | % dos spans |
|---|---|---|
| agente | 7 | 1% |
| busca | 65 | 5% |
| openfga | 1138 | 94% |
| **Total** | 1210 | 100% |

Tamanho do trace comprimido (gzip): 46 KB por tarefa, em média (máximo 183 KB).

Fonte: os traces de `resultados/antes2-traces.json.gz`, contando os spans pelo `service.name` do recurso e comprimindo cada trace sozinho.

