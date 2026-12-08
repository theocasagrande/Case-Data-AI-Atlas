# Análise da rodada `so-teto`

24 tarefas com trace. Gerado por `scripts/analisar.py` a partir dos traces no Tempo (cópia em `resultados/so-teto-traces.json.gz`). Percentis pelo posto mais próximo.

## 1. Resumo por nível de concorrência

| Nível | Tarefas | Ok | p50 | p90 | p95 | Máx | Custo médio | Custo total | Voltas médias | Respostas 429 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 24 | 24 (100%) | 4.91 s | 9.81 s | 9.83 s | 10.96 s | US$ 0.00041 | US$ 0.00985 | 2.38 | 0 |

Fonte: span `tarefa` (duração e atributos `tarefa.resultado`, `tarefa.custo_total`, `tarefa.voltas`, `tarefa.respostas_429`).

## 2. Tempo por etapa e por nível

Por tarefa. "% do total" = soma da etapa em todas as tarefas ÷ soma das durações das tarefas.

| Etapa | N1 p50 | N1 p90 | N1 máx | N1 % do total | Fonte |
|---|---|---|---|---|---|
| Tarefa inteira | 4.91 s | 9.81 s | 10.96 s | 100.0% | span `tarefa` (duração) |
| Modelo (todas as voltas) | 4.64 s | 9.59 s | 10.75 s | 97.9% | soma dos spans `volta` |
|   das quais: espera de retry | 0 ms | 0 ms | 0 ms | 0.0% | `tarefa.tempo_espera_ms` |
| Ferramenta (busca, visto do agente) | 97 ms | 269 ms | 322 ms | 2.1% | soma dos spans `ferramenta` |
|   Busca (no serviço) | 96 ms | 267 ms | 319 ms | 2.0% | soma dos spans `busca` |
|     Consulta ao banco | 5 ms | 10 ms | 16 ms | 0.1% | soma dos spans `consulta_banco` |
|     Checagens no OpenFGA | 94 ms | 260 ms | 311 ms | 1.9% | soma dos spans `checagem` |
| Agente (o resto) | 0 ms | 0 ms | 0 ms | 0.0% | `tarefa` − voltas − ferramentas |

## 3. Por categoria de pergunta

| Categoria | Provoca | Tarefas | Voltas | Buscas | Tokens entrada | Tokens saída | Custo médio | p50 | Máx |
|---|---|---|---|---|---|---|---|---|---|
| direta | base | 3 | 2.0 | 1.0 | 1270 | 374 | US$ 0.00041 | 6.67 s | 8.18 s |
| ampla | H2 | 3 | 2.0 | 1.0 | 1949 | 410 | US$ 0.00045 | 6.83 s | 8.19 s |
| comparativa | H1 | 3 | 2.0 | 3.0 | 3737 | 203 | US$ 0.00051 | 4.69 s | 4.91 s |
| relatorio | H3 | 3 | 2.0 | 1.0 | 1473 | 433 | US$ 0.00048 | 7.58 s | 7.84 s |
| texto | H4 | 3 | 2.0 | 1.0 | 1111 | 185 | US$ 0.00028 | 3.93 s | 4.49 s |
| sem_resultado | H1 | 3 | 2.0 | 1.0 | 613 | 41 | US$ 0.00012 | 2.04 s | 2.23 s |
| encadeada | H1 | 3 | 3.0 | 2.0 | 1222 | 139 | US$ 0.00027 | 4.30 s | 4.60 s |
| encadeada_longa | H1 | 3 | 4.0 | 3.0 | 3435 | 479 | US$ 0.00077 | 9.83 s | 10.96 s |

Fonte: span `tarefa` (atributos `pergunta.categoria`, `tarefa.*`).

## 4. As hipóteses, com os dados

### H1: mais voltas, mais tempo e muito mais custo

| Voltas | Tarefas | Duração média | Custo médio | Tokens de entrada médios |
|---|---|---|---|---|
| 2 | 18 | 5.35 s | US$ 0.00037 | 1692 |
| 3 | 3 | 4.37 s | US$ 0.00027 | 1222 |
| 4 | 3 | 10.20 s | US$ 0.00077 | 3435 |

Fonte: span `tarefa` (`tarefa.voltas`, duração, `tarefa.custo_total`, `tarefa.tokens_entrada_total`).

Cuidado: cada linha acima é um grupo diferente de perguntas, que muda também no tamanho das buscas e da resposta. As duas tabelas abaixo separam o efeito das voltas.

**Mesmo número de buscas, voltas diferentes** (buscas pedidas de uma vez ou uma depois da outra)

| Buscas | Voltas | Tarefas | Categorias | Tokens de entrada | Tokens de saída | Duração média | Custo médio |
|---|---|---|---|---|---|---|---|
| 3 | 2 | 3 | comparativa | 3737 | 203 | 4.53 s | US$ 0.00051 |
| 3 | 4 | 3 | encadeada_longa | 3435 | 479 | 10.20 s | US$ 0.00077 |

**Efeito de uma volta a mais com a mesma saída** (reta: duração ≈ a + b·voltas + c·tokens de saída)

| Tarefas | Cada volta a mais | Cada token de saída a mais | R² |
|---|---|---|---|
| 24 | +0.98 s (± 0.25) | +14.1 ms (± 1.1) | 0.98 |

O custo não depende das voltas em si: é o preço dos tokens. Uma volta a mais só encarece pelo que ela reenvia (a conversa inteira, com os resultados de busca) e pelo que escreve.

### H2: resultado de busca grande encarece as voltas seguintes

Cada linha é um grupo de **voltas** (não de tarefas), pelo total de resultados de busca que já estavam na conversa quando a volta começou. Toda tarefa tem uma 1ª volta, antes de qualquer busca: por isso a 1ª linha tem uma volta por tarefa. As 57 voltas de 24 tarefas somam as linhas.

| Resultados de busca já na conversa | Voltas | Tokens de entrada médios | dos quais em cache | Custo da entrada | Custo da saída | Custo médio da volta |
|---|---|---|---|---|---|---|
| 1ª volta (nenhuma busca ainda) | 24 | 297 | 0 | US$ 0.00004 | US$ 0.00002 | US$ 0.00007 |
| até 2 KB | 18 | 516 | 0 | US$ 0.00008 | US$ 0.00003 | US$ 0.00011 |
| 2 a 8 KB | 13 | 1618 | 610 | US$ 0.00020 | US$ 0.00020 | US$ 0.00040 |
| mais de 8 KB | 2 | 3484 | 1984 | US$ 0.00037 | US$ 0.00015 | US$ 0.00052 |

Fonte: spans `volta` (`gen_ai.usage.input_tokens`, `volta.tokens_cache`, `gen_ai.usage.output_tokens`, `volta.custo`) e soma de `ferramenta.tamanho_resultado` dos spans `ferramenta` anteriores no mesmo trace. Custo da entrada e da saída: tokens × preço do modelo; a diferença máxima entre essa soma e `volta.custo` foi US$ 0.00000000.

Reta: tokens de entrada da volta ≈ 285 + 340 (± 14) por KB de busca na conversa (R² = 0.98). Cada KB de resultado custa uns US$ 0.051 a mais por mil voltas, em **cada** volta seguinte da tarefa.

O custo médio da volta também inclui a saída, que é a H3: nas faixas do meio estão as respostas finais longas. Para a H2, a coluna que importa é o custo da entrada. O efeito da entrada no **tempo** está na tabela "a regra" da H3 (linha "com a entrada mantida igual").

### H3: respostas longas deixam a chamada lenta

| Tokens de saída da volta | Voltas | Saída média | Duração p50 | Duração p90 | ms por token, sem a parte fixa (p50) |
|---|---|---|---|---|---|
| até 50 tokens | 33 | 26 | 1.12 s | 1.33 s | 12.8 |
| 51 a 200 | 11 | 104 | 2.03 s | 2.59 s | 13.2 |
| 201 a 500 | 13 | 369 | 6.38 s | 6.83 s | 14.0 |

Fonte: spans `volta` (duração menos `volta.tempo_espera_ms`, `gen_ai.usage.output_tokens`).

"Sem a parte fixa" = (duração − 0.76 s) ÷ tokens de saída. Os 0.76 s são o tempo de uma chamada que não escreve nada (rede, fila, leitura da conversa), a parte fixa da reta abaixo. Sem descontá-los, as voltas curtas parecem muito mais lentas por token. Nas voltas curtas este valor oscila mais, porque a parte fixa varia uns décimos de segundo de uma volta para outra.

**A regra** (reta: duração da volta ≈ parte fixa + ms por token × tokens de saída)

| Voltas usadas | Voltas | Parte fixa | ms por token de saída | Efeito de mil tokens de entrada | R² |
|---|---|---|---|---|---|
| Todas | 57 | 0.76 s (± 0.08) | 13.8 ms (± 0.4) | — | 0.99 |
| Nível 1 | 57 | 0.76 s (± 0.08) | 13.8 ms (± 0.4) | — | 0.99 |
| Todas, com a entrada mantida igual | 57 | 0.73 s (± 0.09) | 13.6 ms (± 0.5) | +0.06 s (± 0.09) | 0.99 |

A última linha põe a entrada na mesma reta: o valor por token de saída quase não muda, e a coluna "efeito de mil tokens de entrada" mostra quanto a entrada soma ao tempo com a saída mantida igual. Para comparar o peso das duas: a saída das voltas vai de 22 a 400 tokens (p10 a p90), o que dá 5.2 s de diferença; a entrada vai de 286 a 1560 tokens, o que dá +0.08 s. O tempo da volta é decidido pela saída.

**De onde vem o custo** (entrada × US$ 0,15 por milhão de tokens, metade no cache; saída × US$ 0,60)

| Tarefas | Quantas | Tokens de entrada por tarefa | Tokens de saída por tarefa | Saída, em % dos tokens | Custo da entrada (por mil tarefas) | Custo da saída (por mil tarefas) | Saída, em % do custo |
|---|---|---|---|---|---|---|---|
| Nível 1 | 24 | 1851 | 283 | 13% | US$ 0.240 | US$ 0.170 | 41% |
| Todas | 24 | 1851 | 283 | 13% | US$ 0.240 | US$ 0.170 | 41% |

O token de saída custa 4 vezes o de entrada: por isso a saída pesa no custo muito mais do que no número de tokens. A entrada (H2) ganha no volume, a saída (H3) no preço.

### H4: muitos candidatos deixam a busca lenta (checagens uma a uma)

| Checagens na busca | Buscas | Duração p50 | Duração p90 | Máx |
|---|---|---|---|---|
| até 10 checagens | 12 | 7 ms | 36 ms | 42 ms |
| 11 a 50 | 17 | 82 ms | 104 ms | 115 ms |
| 51 a 150 | 10 | 127 ms | 214 ms | 214 ms |

Reta: duração da busca ≈ 10.2 ms + 1.93 ms (± 0.11) por checagem (R² = 0.97, 39 buscas).

Fonte: spans `busca` (duração, `busca.checados`). O peso da busca no tempo da tarefa está na seção 2 (linha "Busca (no serviço)", coluna "% do total").

### H5: 5 tarefas ao mesmo tempo esbarram no limite (429) e esperam

| Nível | Tentativas | Chamadas por minuto | Respostas 429 | Tarefas que esperaram | Espera total | Duração p50 de uma volta |
|---|---|---|---|---|---|---|
| 1 | 57 | 24 | 0 | 0 | 0 ms | 1.31 s |

Fonte: span `tarefa` (`tarefa.tentativas`, `tarefa.respostas_429`, `tarefa.tempo_espera_ms`) e spans `volta`. Chamadas por minuto: tentativas do nível ÷ tempo do início da primeira tarefa ao fim da última.

Com o modelo pago, o limite de chamadas do provedor é alto e não foi atingido: nenhuma resposta 429, e a espera foi 0% do tempo. Um modelo gratuito da OpenRouter aceita 20 chamadas por minuto; com as 24 do nível mais alto, ele passaria do limite e a espera pesaria no tempo. No custo, não: uma chamada recusada com 429 não é cobrada. Não testamos com um modelo gratuito porque o uso real é com modelo pago.

Cuidado: os níveis rodam um depois do outro (nível 1: 19:31 a 19:33 UTC), então uma diferença entre eles pode ser o provedor mudando no tempo (H6). A tabela da H3 por nível mostra a velocidade por token de cada um.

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
| `539c677084802190e329d1eb6bdd6822` | 1 | encadeada_longa | 10.96 s | 10.75 s | 208 ms | 4 | 3 | 2942 | US$ 0.00062 |
| `8047e71ed62d47bcba9cafe30b27c744` | 1 | encadeada_longa | 9.83 s | 9.59 s | 240 ms | 4 | 3 | 4368 | US$ 0.00094 |
| `9ad19f77b0e0f3d31f6790a81b3f1236` | 1 | encadeada_longa | 9.81 s | 9.67 s | 136 ms | 4 | 3 | 2995 | US$ 0.00073 |
| `77ea65dda879757c3ef723d5775e75cc` | 1 | ampla | 8.19 s | 7.98 s | 215 ms | 2 | 1 | 2899 | US$ 0.00051 |
| `188c5b25da50e966aaf0c1b473e93d2c` | 1 | direta | 8.18 s | 8.06 s | 116 ms | 2 | 1 | 1485 | US$ 0.00048 |

**Mais caras**

| trace_id | Nível | Categoria | Duração | Modelo | Busca | Voltas | Buscas | Tokens entrada | Custo |
|---|---|---|---|---|---|---|---|---|---|
| `8047e71ed62d47bcba9cafe30b27c744` | 1 | encadeada_longa | 9.83 s | 9.59 s | 240 ms | 4 | 3 | 4368 | US$ 0.00094 |
| `9ad19f77b0e0f3d31f6790a81b3f1236` | 1 | encadeada_longa | 9.81 s | 9.67 s | 136 ms | 4 | 3 | 2995 | US$ 0.00073 |
| `1232168f7cfd09e671a71383ee371756` | 1 | comparativa | 4.91 s | 4.64 s | 269 ms | 2 | 3 | 3349 | US$ 0.00062 |
| `539c677084802190e329d1eb6bdd6822` | 1 | encadeada_longa | 10.96 s | 10.75 s | 208 ms | 4 | 3 | 2942 | US$ 0.00062 |
| `77ea65dda879757c3ef723d5775e75cc` | 1 | ampla | 8.19 s | 7.98 s | 215 ms | 2 | 1 | 2899 | US$ 0.00051 |

## 7. Custo da própria telemetria

Quanto cada tarefa gera de traces. Os spans do OpenFGA são internos dele (uns 30 por checagem) e não entram em nenhuma tabela desta análise: o nosso span `checagem` já guarda a decisão e o tempo de cada uma.

| Serviço | Spans por tarefa (média) | % dos spans |
|---|---|---|
| agente | 7 | 1% |
| busca | 56 | 5% |
| openfga | 974 | 94% |
| **Total** | 1037 | 100% |

Tamanho do trace comprimido (gzip): 40 KB por tarefa, em média (máximo 97 KB).

Fonte: os traces de `resultados/so-teto-traces.json.gz`, contando os spans pelo `service.name` do recurso e comprimindo cada trace sozinho.

