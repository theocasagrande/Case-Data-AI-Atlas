# A melhoria: respostas curtas

Gerado por `scripts/melhoria.py` a partir dos traces das rodadas `antes`, `depois`, `antes2`, `so-instrucao` e `so-teto` (cópias em `resultados/<rodada>-traces.json.gz`). As rodadas usam as mesmas 80 perguntas, os mesmos usuários e os mesmos níveis; só muda o que está ligado no agente.

## 1. Por que esta melhoria

Na rodada `antes` (160 tarefas, os dois níveis):

| O que o `antes` mostrou | Número | Fonte |
|---|---|---|
| Parte do tempo da tarefa que é o modelo (todas as voltas) | 98.3% | soma dos spans `volta` ÷ soma dos spans `tarefa` |
| Parte do tempo que é a busca (com banco e autorização) | 1.7% | soma dos spans `busca` ÷ soma dos spans `tarefa` |
| Regra de uma volta (H3) | 0.95 s + 14.3 ms por token de saída (R² 0.98) | reta sobre os spans `volta` |
| Parte do tempo que é o modelo escrevendo | 71% | tokens de saída × ms por token ÷ tempo total |
| Parte do tempo que é a parte fixa das voltas | 28% | voltas × parte fixa ÷ tempo total |
| Saída, em % dos tokens e em % do custo | 18% dos tokens, 49% do custo | `gen_ai.usage.*` × preço do modelo |

O tempo está no modelo, e dentro dele o que mais pesa é escrever. A busca não valia otimizar. Encurtar as respostas ataca o tempo (cada token a menos são uns 14 ms) e o custo ao mesmo tempo (o token de saída custa 4 vezes o de entrada). Menos voltas também ajudaria, mas mudaria o comportamento do agente; encurtar a resposta não muda o que ele busca.

## 2. O que mudou

Duas mudanças no agente, ligadas por variáveis de ambiente no `docker-compose.yml`:

- **A instrução** (`RESPOSTAS_ENXUTAS=1`): um trecho a mais nas instruções do modelo, em `agente/src/main.rs` (`INSTRUCOES_ENXUTAS`): responder em no máximo 120 palavras, só com o que foi perguntado; em listas, no máximo 5 itens e o total que existe; um relatório vira um resumo curto.
- **O teto** (`MAX_TOKENS_RESPOSTA=400`): o pedido ao modelo leva `max_tokens = 400`, em `agente/src/modelo.rs`. É uma rede de segurança: se o modelo passar disso, a resposta é cortada (`resposta.cortada = true` no span `tarefa`).

O resto (modelo, perguntas, dados, busca, autorização) é igual nas cinco rodadas.

## 3. O efeito, em A-B-A

`antes` sem a melhoria, `depois` com ela, `antes2` sem ela de novo. Se o `antes2` voltar perto do `antes`, a diferença do `depois` é da melhoria, não do provedor mudando no tempo (H6).

| Nível | Medida | antes | depois | depois × antes | antes2 | antes2 × antes |
|---|---|---|---|---|---|---|
| 1 | Duração p50 | 6.34 s | 3.37 s | -47% | 6.24 s | -2% |
| 1 | Duração p90 | 14.88 s | 5.73 s | -61% | 15.87 s | +7% |
| 1 | Duração p95 | 18.32 s | 6.38 s | -65% | 18.14 s | -1% |
| 1 | Duração média | 7.63 s | 3.61 s | -53% | 8.11 s | +6% |
| 1 | Custo médio | US$ 0.00049 | US$ 0.00034 | -30% | US$ 0.00054 | +10% |
| 1 | Tokens de saída por tarefa | 390 | 167 | -57% | 439 | +12% |
| 1 | Voltas por tarefa | 2.39 | 2.38 | -1% | 2.40 | +1% |
| 1 | Tarefas com sucesso | 100% | 100% |  | 100% |  |
| 5 | Duração p50 | 6.38 s | 3.16 s | -50% | 5.49 s | -14% |
| 5 | Duração p90 | 16.35 s | 5.90 s | -64% | 14.81 s | -9% |
| 5 | Duração p95 | 19.56 s | 6.96 s | -64% | 18.51 s | -5% |
| 5 | Duração média | 8.73 s | 3.61 s | -59% | 7.84 s | -10% |
| 5 | Custo médio | US$ 0.00050 | US$ 0.00034 | -33% | US$ 0.00051 | +1% |
| 5 | Tokens de saída por tarefa | 420 | 169 | -60% | 416 | -1% |
| 5 | Voltas por tarefa | 2.39 | 2.38 | -1% | 2.39 | +0% |
| 5 | Tarefas com sucesso | 100% | 100% |  | 100% |  |

Fonte: span `tarefa` (duração, `tarefa.custo_total`, `tarefa.tokens_saida_total`, `tarefa.voltas`, `tarefa.resultado`). Percentis pelo posto mais próximo, 80 tarefas por nível.

## 4. Onde o tempo caiu

Por tarefa, os dois níveis juntos (médias):

| Etapa | antes | depois | Variação |
|---|---|---|---|
| Tarefa inteira | 8.18 s | 3.61 s | -56% |
| Modelo (todas as voltas) | 8.04 s | 3.50 s | -56% |
| Busca (com banco e autorização) | 135 ms | 106 ms | -21% |
| Voltas | 2.39 | 2.38 | -1% |
| Tokens de saída | 405 | 168 | -59% |

**Conferência com a regra da H3** (medida no `antes`: 0.95 s por volta + 14.3 ms por token). A saída caiu 237 tokens por tarefa e as voltas mudaram -0.01: a regra prevê 3.39 s a menos. A tarefa média caiu 4.57 s. Escrever menos explica 74% do ganho; sobram 1.18 s.

| Voltas curtas (até 50 tokens de saída, quase todas pedidos de busca) | antes | depois | antes2 |
|---|---|---|---|
| Duração p50 | 1.31 s | 910 ms | 1.24 s |

De onde vêm os 1.18 s que sobram: no `depois`, **toda** volta ficou mais rápida, até as curtas, que a melhoria não muda (escrevem o mesmo e ainda recebem mais entrada, por causa da instrução). O provedor foi o mesmo nas três rodadas (`volta.provedor`). O mais provável é o provedor num momento mais rápido (H6): o A-B-A mostra que antes e depois do `depois` ele estava igual, mas não descarta uma janela mais rápida bem durante o `depois`.

**Estimativa conservadora do efeito da melhoria:** só a parte que a regra explica, 3.39 s em 8.18 s, ou 41% na duração média. O valor medido (-56%) inclui o provedor mais rápido.

## 5. Onde o custo caiu

| Por tarefa | antes | depois | Variação |
|---|---|---|---|
| Tokens de entrada | 1803 | 1676 | -7% |
| Tokens de saída | 405 | 168 | -59% |
| Custo da entrada | US$ 0.00025 | US$ 0.00024 | -6% |
| Custo da saída | US$ 0.00024 | US$ 0.00010 | -59% |
| Custo total | US$ 0.00050 | US$ 0.00034 | -32% |

Fonte: spans `volta` (`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `volta.tokens_cache`) × preço do modelo, que bate com `volta.custo`. O custo caiu quase todo pela saída: o token de saída custa 4 vezes o de entrada, e a entrada mal mudou.

## 6. Por categoria de pergunta

| Categoria | Média antes | Média depois | Variação | Custo antes | Custo depois | Variação | Tokens de saída |
|---|---|---|---|---|---|---|---|
| direta | 7.28 s | 3.24 s | -55% | US$ 0.00041 | US$ 0.00027 | -35% | 372 → 147 |
| ampla | 8.69 s | 2.72 s | -69% | US$ 0.00052 | US$ 0.00029 | -45% | 471 → 122 |
| comparativa | 6.01 s | 3.74 s | -38% | US$ 0.00061 | US$ 0.00056 | -9% | 267 → 193 |
| relatorio | 17.84 s | 4.83 s | -73% | US$ 0.00087 | US$ 0.00034 | -61% | 1113 → 294 |
| texto | 5.32 s | 2.48 s | -53% | US$ 0.00033 | US$ 0.00021 | -38% | 225 → 101 |
| sem_resultado | 2.54 s | 1.72 s | -32% | US$ 0.00012 | US$ 0.00013 | +14% | 42 → 40 |
| encadeada | 5.15 s | 3.66 s | -29% | US$ 0.00028 | US$ 0.00030 | +8% | 152 → 141 |
| encadeada_longa | 12.60 s | 6.48 s | -49% | US$ 0.00084 | US$ 0.00062 | -26% | 598 → 304 |

Quem escrevia muito ganhou muito (`relatorio`, `ampla`). Quem já escrevia pouco (`sem_resultado`, `encadeada`) quase não ganhou tempo e ficou mais caro: veja a seção 8.

## 7. Qual parte fez o quê (ablação)

As rodadas `so-instrucao` e `so-teto` ligam uma parte de cada vez, com 24 das perguntas do nível 1 (3 por categoria). As linhas `antes` e `depois` usam só essas mesmas perguntas.

| Configuração | Tarefas | p50 | Média | Tokens de saída por tarefa | Custo médio | Respostas cortadas |
|---|---|---|---|---|---|---|
| Nenhuma (antes) | 24 | 6.03 s | 7.42 s | 382 | US$ 0.00048 | 0% |
| Só a instrução (so-instrucao) | 24 | 3.33 s | 3.72 s | 171 | US$ 0.00035 | 0% |
| Só o teto de 400 (so-teto) | 24 | 4.91 s | 5.83 s | 283 | US$ 0.00041 | 38% |
| As duas (depois) | 24 | 3.17 s | 3.51 s | 169 | US$ 0.00034 | 0% |

Fonte: span `tarefa` (duração, `tarefa.tokens_saida_total`, `tarefa.custo_total`, `resposta.cortada`). Com 24 tarefas por linha, a tabela mostra a direção, não números precisos.

A instrução faz o trabalho: o modelo escreve menos e termina a resposta. O teto sozinho também encurta, mas cortando respostas no meio. Com a instrução ligada, o teto quase nunca é atingido: fica como rede de segurança.

## 8. O que piorou

| O que | antes | depois | Fonte |
|---|---|---|---|
| Tamanho da resposta (caracteres) | 1305 | 415 | `resposta.caracteres` no span `tarefa` |
| Registros pedidos por busca (`limite`) | 20.3 | 14.1 | `busca.limite` no span `busca` |
| Registros devolvidos por busca | 12.3 | 8.6 | `busca.registros_devolvidos` |
| Tokens de entrada da 1ª volta (as instruções + a pergunta) | 297 | 358 | `gen_ai.usage.input_tokens` da 1ª `volta` |
| Respostas cortadas pelo teto | 0% | 0% | `resposta.cortada` |

- **Respostas 68% mais curtas.** É o objetivo, mas listas longas agora mostram só 5 itens e o total.
- **O modelo passou a pedir menos registros** (20.3 para 14.1 por busca): a instrução de ser breve também muda o que ele busca.
- **A instrução encarece toda volta:** ela vai junto em cada chamada (+61 tokens na 1ª volta). Nas perguntas que já tinham resposta curta, isso pesa mais que o ganho: `sem_resultado`, `encadeada` ficaram mais caras (seção 6).
- **A qualidade da resposta não foi medida.** A telemetria não guarda o texto (privacidade), então não dá para dizer, com dados, se as respostas curtas continuam boas. É uma suposição, não uma medida.

