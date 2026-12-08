# Análise da rodada `depois`

160 tarefas com trace. Gerado por `scripts/analisar.py` a partir dos traces no Tempo (cópia em `resultados/depois-traces.json.gz`). Percentis pelo posto mais próximo.

## 1. Resumo por nível de concorrência

| Nível | Tarefas | Ok | p50 | p90 | p95 | Máx | Custo médio | Custo total | Voltas médias | Respostas 429 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 80 | 80 (100%) | 3.37 s | 5.73 s | 6.38 s | 8.11 s | US$ 0.00034 | US$ 0.02739 | 2.38 | 0 |
| 5 | 80 | 80 (100%) | 3.16 s | 5.90 s | 6.96 s | 8.14 s | US$ 0.00034 | US$ 0.02682 | 2.38 | 0 |

Fonte: span `tarefa` (duração e atributos `tarefa.resultado`, `tarefa.custo_total`, `tarefa.voltas`, `tarefa.respostas_429`).

## 2. Tempo por etapa e por nível

Por tarefa. "% do total" = soma da etapa em todas as tarefas ÷ soma das durações das tarefas.

| Etapa | N1 p50 | N1 p90 | N1 máx | N1 % do total | N5 p50 | N5 p90 | N5 máx | N5 % do total | Fonte |
|---|---|---|---|---|---|---|---|---|---|
| Tarefa inteira | 3.37 s | 5.73 s | 8.11 s | 100.0% | 3.16 s | 5.90 s | 8.14 s | 100.0% | span `tarefa` (duração) |
| Modelo (todas as voltas) | 3.19 s | 5.62 s | 8.05 s | 97.2% | 3.03 s | 5.82 s | 7.87 s | 96.8% | soma dos spans `volta` |
|   das quais: espera de retry | 0 ms | 0 ms | 0 ms | 0.0% | 0 ms | 0 ms | 0 ms | 0.0% | `tarefa.tempo_espera_ms` |
| Ferramenta (busca, visto do agente) | 51 ms | 254 ms | 402 ms | 2.8% | 84 ms | 264 ms | 509 ms | 3.2% | soma dos spans `ferramenta` |
|   Busca (no serviço) | 49 ms | 253 ms | 394 ms | 2.8% | 83 ms | 263 ms | 504 ms | 3.1% | soma dos spans `busca` |
|     Consulta ao banco | 5 ms | 10 ms | 16 ms | 0.1% | 5 ms | 13 ms | 61 ms | 0.2% | soma dos spans `consulta_banco` |
|     Checagens no OpenFGA | 43 ms | 245 ms | 380 ms | 2.6% | 69 ms | 255 ms | 475 ms | 2.9% | soma dos spans `checagem` |
| Agente (o resto) | 0 ms | 0 ms | 0 ms | 0.0% | 0 ms | 0 ms | 1 ms | 0.0% | `tarefa` − voltas − ferramentas |

## 3. Por categoria de pergunta

| Categoria | Provoca | Tarefas | Voltas | Buscas | Tokens entrada | Tokens saída | Custo médio | p50 | Máx |
|---|---|---|---|---|---|---|---|---|---|
| direta | base | 20 | 2.0 | 1.0 | 1219 | 147 | US$ 0.00027 | 2.95 s | 4.43 s |
| ampla | H2 | 20 | 2.0 | 1.0 | 1515 | 122 | US$ 0.00029 | 2.57 s | 3.20 s |
| comparativa | H1 | 20 | 2.0 | 3.0 | 3427 | 193 | US$ 0.00056 | 3.58 s | 4.92 s |
| relatorio | H3 | 20 | 2.0 | 1.0 | 1066 | 294 | US$ 0.00034 | 4.64 s | 6.96 s |
| texto | H4 | 20 | 2.0 | 1.0 | 976 | 101 | US$ 0.00021 | 2.37 s | 3.89 s |
| sem_resultado | H1 | 20 | 2.0 | 1.0 | 733 | 40 | US$ 0.00013 | 1.62 s | 2.29 s |
| encadeada | H1 | 20 | 3.0 | 2.0 | 1461 | 141 | US$ 0.00030 | 3.43 s | 6.25 s |
| encadeada_longa | H1 | 20 | 4.0 | 3.0 | 3009 | 304 | US$ 0.00062 | 6.25 s | 8.14 s |

Fonte: span `tarefa` (atributos `pergunta.categoria`, `tarefa.*`).

## 4. As hipóteses, com os dados

### H1: mais voltas, mais tempo e muito mais custo

| Voltas | Tarefas | Duração média | Custo médio | Tokens de entrada médios |
|---|---|---|---|---|
| 2 | 120 | 3.12 s | US$ 0.00030 | 1489 |
| 3 | 20 | 3.66 s | US$ 0.00030 | 1461 |
| 4 | 20 | 6.48 s | US$ 0.00062 | 3009 |

Fonte: span `tarefa` (`tarefa.voltas`, duração, `tarefa.custo_total`, `tarefa.tokens_entrada_total`).

Cuidado: cada linha acima é um grupo diferente de perguntas, que muda também no tamanho das buscas e da resposta. As duas tabelas abaixo separam o efeito das voltas.

**Mesmo número de buscas, voltas diferentes** (buscas pedidas de uma vez ou uma depois da outra)

| Buscas | Voltas | Tarefas | Categorias | Tokens de entrada | Tokens de saída | Duração média | Custo médio |
|---|---|---|---|---|---|---|---|
| 3 | 2 | 20 | comparativa | 3427 | 193 | 3.74 s | US$ 0.00056 |
| 3 | 4 | 20 | encadeada_longa | 3009 | 304 | 6.48 s | US$ 0.00062 |

**Efeito de uma volta a mais com a mesma saída** (reta: duração ≈ a + b·voltas + c·tokens de saída)

| Tarefas | Cada volta a mais | Cada token de saída a mais | R² |
|---|---|---|---|
| 160 | +0.72 s (± 0.16) | +12.2 ms (± 1.2) | 0.85 |

O custo não depende das voltas em si: é o preço dos tokens. Uma volta a mais só encarece pelo que ela reenvia (a conversa inteira, com os resultados de busca) e pelo que escreve.

### H2: resultado de busca grande encarece as voltas seguintes

Cada linha é um grupo de **voltas** (não de tarefas), pelo total de resultados de busca que já estavam na conversa quando a volta começou. Toda tarefa tem uma 1ª volta, antes de qualquer busca: por isso a 1ª linha tem uma volta por tarefa. As 380 voltas de 160 tarefas somam as linhas.

| Resultados de busca já na conversa | Voltas | Tokens de entrada médios | dos quais em cache | Custo da entrada | Custo da saída | Custo médio da volta |
|---|---|---|---|---|---|---|
| 1ª volta (nenhuma busca ainda) | 160 | 358 | 0 | US$ 0.00005 | US$ 0.00002 | US$ 0.00008 |
| até 2 KB | 161 | 582 | 0 | US$ 0.00009 | US$ 0.00005 | US$ 0.00014 |
| 2 a 8 KB | 53 | 1798 | 391 | US$ 0.00024 | US$ 0.00008 | US$ 0.00032 |
| mais de 8 KB | 6 | 3650 | 1237 | US$ 0.00045 | US$ 0.00006 | US$ 0.00051 |

Fonte: spans `volta` (`gen_ai.usage.input_tokens`, `volta.tokens_cache`, `gen_ai.usage.output_tokens`, `volta.custo`) e soma de `ferramenta.tamanho_resultado` dos spans `ferramenta` anteriores no mesmo trace. Custo da entrada e da saída: tokens × preço do modelo; a diferença máxima entre essa soma e `volta.custo` foi US$ 0.00000000.

Reta: tokens de entrada da volta ≈ 354 + 357 (± 5) por KB de busca na conversa (R² = 0.98). Cada KB de resultado custa uns US$ 0.053 a mais por mil voltas, em **cada** volta seguinte da tarefa.

O custo médio da volta também inclui a saída, que é a H3: nas faixas do meio estão as respostas finais longas. Para a H2, a coluna que importa é o custo da entrada. O efeito da entrada no **tempo** está na tabela "a regra" da H3 (linha "com a entrada mantida igual").

### H3: respostas longas deixam a chamada lenta

| Tokens de saída da volta | Voltas | Saída média | Duração p50 | Duração p90 | ms por token, sem a parte fixa (p50) |
|---|---|---|---|---|---|
| até 50 tokens | 221 | 26 | 910 ms | 1.14 s | 11.2 |
| 51 a 200 | 122 | 97 | 1.63 s | 2.35 s | 10.7 |
| 201 a 500 | 37 | 247 | 3.52 s | 5.22 s | 11.1 |

Fonte: spans `volta` (duração menos `volta.tempo_espera_ms`, `gen_ai.usage.output_tokens`).

"Sem a parte fixa" = (duração − 0.61 s) ÷ tokens de saída. Os 0.61 s são o tempo de uma chamada que não escreve nada (rede, fila, leitura da conversa), a parte fixa da reta abaixo. Sem descontá-los, as voltas curtas parecem muito mais lentas por token. Nas voltas curtas este valor oscila mais, porque a parte fixa varia uns décimos de segundo de uma volta para outra.

**A regra** (reta: duração da volta ≈ parte fixa + ms por token × tokens de saída)

| Voltas usadas | Voltas | Parte fixa | ms por token de saída | Efeito de mil tokens de entrada | R² |
|---|---|---|---|---|---|
| Todas | 380 | 0.61 s (± 0.06) | 12.2 ms (± 0.6) | — | 0.83 |
| Nível 1 | 190 | 0.65 s (± 0.08) | 11.8 ms (± 0.8) | — | 0.81 |
| Nível 5 | 190 | 0.58 s (± 0.08) | 12.6 ms (± 0.8) | — | 0.84 |
| Todas, com a entrada mantida igual | 380 | 0.62 s (± 0.06) | 12.3 ms (± 0.6) | -0.02 s (± 0.06) | 0.83 |

A última linha põe a entrada na mesma reta: o valor por token de saída quase não muda, e a coluna "efeito de mil tokens de entrada" mostra quanto a entrada soma ao tempo com a saída mantida igual. Para comparar o peso das duas: a saída das voltas vai de 22 a 191 tokens (p10 a p90), o que dá 2.1 s de diferença; a entrada vai de 347 a 1261 tokens, o que dá -0.01 s. O tempo da volta é decidido pela saída.

**De onde vem o custo** (entrada × US$ 0,15 por milhão de tokens, metade no cache; saída × US$ 0,60)

| Tarefas | Quantas | Tokens de entrada por tarefa | Tokens de saída por tarefa | Saída, em % dos tokens | Custo da entrada (por mil tarefas) | Custo da saída (por mil tarefas) | Saída, em % do custo |
|---|---|---|---|---|---|---|---|
| Nível 1 | 80 | 1659 | 167 | 9% | US$ 0.242 | US$ 0.100 | 29% |
| Nível 5 | 80 | 1692 | 169 | 9% | US$ 0.234 | US$ 0.101 | 30% |
| Todas | 160 | 1676 | 168 | 9% | US$ 0.238 | US$ 0.101 | 30% |

O token de saída custa 4 vezes o de entrada: por isso a saída pesa no custo muito mais do que no número de tokens. A entrada (H2) ganha no volume, a saída (H3) no preço.

### H4: muitos candidatos deixam a busca lenta (checagens uma a uma)

| Checagens na busca | Buscas | Duração p50 | Duração p90 | Máx |
|---|---|---|---|---|
| até 10 checagens | 99 | 13 ms | 44 ms | 88 ms |
| 11 a 50 | 132 | 76 ms | 113 ms | 169 ms |
| 51 a 150 | 29 | 161 ms | 272 ms | 415 ms |

Reta: duração da busca ≈ 11.9 ms + 2.08 ms (± 0.10) por checagem (R² = 0.87, 260 buscas).

Fonte: spans `busca` (duração, `busca.checados`). O peso da busca no tempo da tarefa está na seção 2 (linha "Busca (no serviço)", coluna "% do total").

### H5: 5 tarefas ao mesmo tempo esbarram no limite (429) e esperam

| Nível | Tentativas | Chamadas por minuto | Respostas 429 | Tarefas que esperaram | Espera total | Duração p50 de uma volta |
|---|---|---|---|---|---|---|
| 1 | 190 | 39 | 0 | 0 | 0 ms | 1.11 s |
| 5 | 190 | 185 | 0 | 0 | 0 ms | 1.12 s |

Fonte: span `tarefa` (`tarefa.tentativas`, `tarefa.respostas_429`, `tarefa.tempo_espera_ms`) e spans `volta`. Chamadas por minuto: tentativas do nível ÷ tempo do início da primeira tarefa ao fim da última.

Com o modelo pago, o limite de chamadas do provedor é alto e não foi atingido: nenhuma resposta 429, e a espera foi 0% do tempo. Um modelo gratuito da OpenRouter aceita 20 chamadas por minuto; com as 185 do nível mais alto, ele passaria do limite e a espera pesaria no tempo. No custo, não: uma chamada recusada com 429 não é cobrada. Não testamos com um modelo gratuito porque o uso real é com modelo pago.

Cuidado: os níveis rodam um depois do outro (nível 1: 19:04 a 19:09 UTC; nível 5: 19:10 a 19:11 UTC), então uma diferença entre eles pode ser o provedor mudando no tempo (H6). A tabela da H3 por nível mostra a velocidade por token de cada um.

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
| `9c508cb8dec2a587cda88120bc885855` | 5 | encadeada_longa | 8.14 s | 7.87 s | 271 ms | 4 | 3 | 3162 | US$ 0.00067 |
| `1f417937ee5cb47228d779430b44b60c` | 1 | encadeada_longa | 8.11 s | 8.05 s | 56 ms | 4 | 3 | 2777 | US$ 0.00061 |
| `8eb646100c564766de7ceaa04c9dd468` | 5 | encadeada_longa | 7.93 s | 7.69 s | 244 ms | 4 | 3 | 3169 | US$ 0.00065 |
| `bcc370e268b410f495a84f5121d5a8f0` | 5 | encadeada_longa | 7.57 s | 7.43 s | 144 ms | 4 | 3 | 3230 | US$ 0.00067 |
| `ccdd21c13a1357a300d262804663e670` | 5 | encadeada_longa | 7.44 s | 7.29 s | 153 ms | 4 | 3 | 2597 | US$ 0.00055 |

**Mais caras**

| trace_id | Nível | Categoria | Duração | Modelo | Busca | Voltas | Buscas | Tokens entrada | Custo |
|---|---|---|---|---|---|---|---|---|---|
| `ef3b14fc79d2ab68e4f6133af57e3fd4` | 5 | comparativa | 4.19 s | 3.94 s | 255 ms | 2 | 3 | 4097 | US$ 0.00075 |
| `91204bda6641d51231ada0d4b1b14d60` | 1 | comparativa | 3.56 s | 3.30 s | 254 ms | 2 | 3 | 4097 | US$ 0.00073 |
| `538da15dbe268372d73431d7a959c3dd` | 5 | encadeada_longa | 6.25 s | 6.08 s | 169 ms | 4 | 3 | 3380 | US$ 0.00071 |
| `2c27938b62a3db99466c7bc602bb8534` | 1 | comparativa | 4.60 s | 4.32 s | 284 ms | 2 | 3 | 3828 | US$ 0.00071 |
| `cbff269d9f069737a23f4a528d705534` | 5 | encadeada_longa | 6.61 s | 6.43 s | 182 ms | 4 | 3 | 3400 | US$ 0.00070 |

## 6. Comparação com `antes` (mesmas perguntas, mesmos usuários, mesmos níveis)

| Nível | Medida | antes | depois | Variação |
|---|---|---|---|---|
| 1 | Duração p50 | 6.34 s | 3.37 s | -47% |
| 1 | Duração p90 | 14.88 s | 5.73 s | -61% |
| 1 | Busca p50 | 81 ms | 46 ms | -43% |
| 1 | Busca p90 | 146 ms | 127 ms | -13% |
| 1 | Modelo p50 | 6.12 s | 3.19 s | -48% |
| 1 | Custo médio | US$ 0.00049 | US$ 0.00034 | -30% |
| 1 | Custo da entrada (por tarefa) | US$ 0.00026 | US$ 0.00024 | -5% |
| 1 | Custo da saída (por tarefa) | US$ 0.00023 | US$ 0.00010 | -57% |
| 1 | Tokens de saída médios | 390 | 167 | -57% |
| 1 | Tamanho médio da resposta (caracteres) | 1276 | 407 | -68% |
| 1 | Respostas cortadas pelo teto | 0% | 0% | +0 p.p. |
| 1 | Taxa de sucesso | 100% | 100% | +0 p.p. |
| 5 | Duração p50 | 6.38 s | 3.16 s | -50% |
| 5 | Duração p90 | 16.35 s | 5.90 s | -64% |
| 5 | Busca p50 | 74 ms | 62 ms | -16% |
| 5 | Busca p90 | 184 ms | 129 ms | -30% |
| 5 | Modelo p50 | 6.23 s | 3.03 s | -51% |
| 5 | Custo médio | US$ 0.00050 | US$ 0.00034 | -33% |
| 5 | Custo da entrada (por tarefa) | US$ 0.00025 | US$ 0.00023 | -7% |
| 5 | Custo da saída (por tarefa) | US$ 0.00025 | US$ 0.00010 | -60% |
| 5 | Tokens de saída médios | 420 | 169 | -60% |
| 5 | Tamanho médio da resposta (caracteres) | 1333 | 422 | -68% |
| 5 | Respostas cortadas pelo teto | 0% | 0% | +0 p.p. |
| 5 | Taxa de sucesso | 100% | 100% | +0 p.p. |

Fonte: span `tarefa` de cada rodada (duração, `tarefa.custo_total`, `tarefa.tokens_saida_total`, `resposta.caracteres`, `resposta.cortada`) e spans `volta` e `busca`.

**Por categoria (os dois níveis juntos)**

| Categoria | p50 antes | p50 depois | Variação | Média antes | Média depois | Variação | Custo antes | Custo depois | Variação | Tokens de saída | Cortadas |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direta | 6.91 s | 2.95 s | -57% | 7.28 s | 3.24 s | -55% | US$ 0.00041 | US$ 0.00027 | -35% | 372 → 147 (-60%) | 0/20 |
| ampla | 7.54 s | 2.57 s | -66% | 8.69 s | 2.72 s | -69% | US$ 0.00052 | US$ 0.00029 | -45% | 471 → 122 (-74%) | 0/20 |
| comparativa | 5.02 s | 3.58 s | -29% | 6.01 s | 3.74 s | -38% | US$ 0.00061 | US$ 0.00056 | -9% | 267 → 193 (-28%) | 0/20 |
| relatorio | 18.32 s | 4.64 s | -75% | 17.84 s | 4.83 s | -73% | US$ 0.00087 | US$ 0.00034 | -61% | 1113 → 294 (-74%) | 0/20 |
| texto | 5.16 s | 2.37 s | -54% | 5.32 s | 2.48 s | -53% | US$ 0.00033 | US$ 0.00021 | -38% | 225 → 101 (-55%) | 0/20 |
| sem_resultado | 2.45 s | 1.62 s | -34% | 2.54 s | 1.72 s | -32% | US$ 0.00012 | US$ 0.00013 | +14% | 42 → 40 (-6%) | 0/20 |
| encadeada | 5.07 s | 3.43 s | -32% | 5.15 s | 3.66 s | -29% | US$ 0.00028 | US$ 0.00030 | +8% | 152 → 141 (-8%) | 0/20 |
| encadeada_longa | 11.67 s | 6.25 s | -46% | 12.60 s | 6.48 s | -49% | US$ 0.00084 | US$ 0.00062 | -26% | 598 → 304 (-49%) | 0/20 |

Com 20 tarefas por categoria, o p50 de uma categoria é instável; a média e os tokens de saída mostram melhor o que mudou.

## 7. Custo da própria telemetria

Quanto cada tarefa gera de traces. Os spans do OpenFGA são internos dele (uns 30 por checagem) e não entram em nenhuma tabela desta análise: o nosso span `checagem` já guarda a decisão e o tempo de cada uma.

| Serviço | Spans por tarefa (média) | % dos spans |
|---|---|---|
| agente | 7 | 1% |
| busca | 45 | 5% |
| openfga | 773 | 94% |
| **Total** | 826 | 100% |

Tamanho do trace comprimido (gzip): 32 KB por tarefa, em média (máximo 99 KB).

Fonte: os traces de `resultados/depois-traces.json.gz`, contando os spans pelo `service.name` do recurso e comprimindo cada trace sozinho.

