# Relatório: telemetria de um agente de IA

Todo número foi **medido** e diz de onde saiu (`resultados/`); o que é **suposição** está marcado.

## O que construí

Um agente em Rust que responde perguntas sobre um CRM com tool calling (gpt-4o-mini pela OpenRouter), uma API de busca
em Rust sobre Postgres e o OpenFGA, que confere registro a registro o que cada usuário pode ver. O OpenTelemetry liga as
três: um trace por tarefa, do pedido à checagem de permissão, métricas e logs com `trace_id`, num Grafana com SLOs e
alertas.

## O que decidi medir e por quê

Para responder "por que demora?" e "por que custa caro?", escrevi seis hipóteses antes de medir, e cada medida existe
para testar uma delas. Medi, por tarefa: a duração, o número de voltas e de buscas, os tokens de entrada e de saída, o
custo, as tentativas de chamada ao modelo, as respostas 429 e o tempo de espera de retry. Por volta (cada chamada ao
modelo): a duração, os tokens de entrada, de saída e em cache, e o custo. Por busca: a duração, o tamanho do resultado,
os candidatos checados, os permitidos e a duração da consulta ao banco. Por checagem de permissão: a duração e a decisão
(permitido, negado ou erro). Em cada comparação, mantive igual o que mais mudava junto, para não confundir uma causa com
outra; os parágrafos abaixo ligam cada hipótese às medidas que a testaram.

A H1 dizia que tarefas com mais voltas demoram mais e custam mais. Para testá-la, o span `tarefa` guarda as voltas, as buscas, a duração, o custo e os tokens de saída. Comparei duas categorias com as mesmas 3 buscas, uma feita em 2 voltas (comparativa) e outra em 4 a 5(encadeada_longa), e tracei uma reta com a saída mantida igual. Deu certo para o tempo, mas não para o custo. A tarefa com 4 voltas levou 6,48 s, e a com 2 voltas, 3,74 s. Mesmo quando o modelo escreve a mesma quantidade, cada volta a mais custa de 0,7 a 1,0 s, porque toda chamada tem um tempo fixo: o pedido vai até o modelo, ele lê a conversa toda e só então começa a responder. Já o custo quase não mudou (US$ 0,62 contra 0,56 por mil tarefas). O que se paga são os tokens, e não importa em quantas voltas eles passaram.

A H2 dizia que resultados de buscas grandes encarecem as voltas seguintes, porque a conversa inteira é reenviada ao
modelo a cada volta. O span `volta` guarda os tokens de entrada, os que vieram do cache e o custo, e o span `ferramenta`
guarda o tamanho de cada resultado. Agrupando as voltas pelo total de busca já na conversa, cada 1 KB soma uns 340
tokens de entrada, e acima de 8 KB a entrada da volta custa 9 vezes a de uma volta sem busca. Confirmada.

A H3 dizia que respostas longas deixam a chamada lenta. Com a duração de cada `volta` (sem a espera de retry) e os
tokens de saída, cada volta virou um ponto: 0,95 s + 14,3 ms por token, com R² de 0,98, e a regra se mantém com a
entrada mantida igual e nos dois níveis de carga. Foi a hipótese mais forte.

A H4 dizia que muitos candidatos deixam a busca lenta, porque cada um é checado no OpenFGA. O span `busca` guarda os
checados e os permitidos, e cada `checagem` tem duração e decisão. A busca cresce 2 ms por checagem, com o mesmo custo
em todos os times, mas é só 1,6% do tempo da tarefa: confirmada no formato, pequena no total.

A H5 dizia que cinco tarefas juntas esbarram no limite do provedor (429) e esperam. O span `tarefa` conta tentativas,
respostas 429 e o tempo de espera. Do nível 1 para o 5 não houve nenhum 429: não confirmada. A H6 dizia que o provedor
varia mesmo sem nada mudar. Rodei a mesma carga duas vezes (`antes` e `antes2`, 25 minutos depois) e o p50 mudou até
15%: é a margem de erro de qualquer comparação deste relatório.

A telemetria não guarda o texto da pergunta nem da resposta (só tamanho e categoria), nem o id do usuário (só o time e
um pseudônimo com sal), nem os valores dos filtros. Para explicar tempo e custo, tamanhos e tokens bastam (D4).

## O que medi

A carga tem 80 perguntas em 8 categorias, cada uma pensada para provocar uma hipótese, e roda nos níveis 1 (uma tarefa
por vez) e 5 (cinco juntas): 160 tarefas por rodada, todas concluídas. No nível 1 da rodada `antes`
(`antes-analise.md`, seção 2), a tarefa inteira teve p50 de 6,34 s e p90 de 14,88 s. O modelo, somando todas as voltas,
ocupou 98,2% desse tempo (p50 de 6,12 s). As checagens no OpenFGA ficaram com 1,7% (p50 de 116 ms) e a consulta ao
banco com 0,1% (p50 de 5 ms). No nível 5, o p50 foi de 6,38 s e o p95 de 19,6 s.

Ou seja, o tempo é o modelo, e dentro dele o que pesa é escrever (H3); o custo segue os tokens (H1 e H2). O pior caso
foi a categoria `relatorio`, com 1.113 tokens de saída e 18,3 s de p50. As rodadas não tiveram falhas, então provoquei
algumas (`falhas.md`): com o OpenFGA fora, a tarefa levava de 32 a 63 s; um disjuntor (com 3 erros seguidos, a busca
desiste) baixou para 8 s.

## A melhoria, antes e depois

Como o tempo é o modelo escrevendo, pedi respostas curtas no prompt e pus um teto de 400 tokens de saída. Em A-B-A,
nas mesmas 80 perguntas do nível 1, o p50 caiu de 6,34 para 3,37 s (−47%), o p95 de 18,3 para 6,4 s, e o custo de
US$ 0,49 para 0,34 por mil tarefas (−30%). Sem a melhoria de novo (`antes2`), voltou a 6,2 s: o ganho é da mudança,
não do provedor. O custo caiu porque o token de saída custa 4 vezes o de entrada: no `antes`, a saída era só 18% dos
tokens, mas 49% do custo. Com a melhoria, o custo da saída caiu 57% e o da entrada só 5% (`depois-analise.md`,
seções 4 e 6).

A ablação mostrou que a instrução fez o trabalho; o teto sozinho cortou 38% das respostas no meio. O que piorou: as
respostas ficaram 68% mais curtas, o modelo passou a pedir menos registros (de 20 para 14) e as perguntas curtas
ficaram até 14% mais caras, porque a instrução vai em toda volta. **Suposição:** a qualidade não caiu, mas não medi.

## SLOs e alertas

Defini três SLOs. O primeiro é de sucesso: 99% das tarefas sem falha, em 7 dias. O segundo é de tempo: 95% das tarefas
em até 10 s, em 7 dias; hoje o p95 é 6,4 s, e a folga cobre os 15% de variação do provedor. O terceiro é de custo: até
US$ 0,002 por tarefa, em 1 dia, contra US$ 0,00033 hoje.

Os alertas têm roteiro em `grafana/alertas.yaml`. O A1 acorda o time do agente quando mais de 5% das tarefas falham em
10 minutos (com no mínimo 20 tarefas) e protege o SLO de sucesso. O A2 avisa o mesmo time quando mais de 10% das
chamadas ao modelo falham em 5 minutos, enquanto o retry ainda esconde o problema do usuário. O A3 acorda a plataforma
quando há mais de 5 checagens de permissão com erro em 2 minutos: nesse caso, a busca nega tudo e a tarefa "dá certo"
com uma resposta vazia, uma falha que nenhum outro sinal mostraria. No teste, ele disparou em 91 s.

## O que faria com mais tempo

Mediria a qualidade das respostas antes e depois da melhoria, testaria BatchCheck ou ListObjects no lugar do Check por
registro e amostraria os traces, já que 94% dos spans são internos do OpenFGA (44 KB por tarefa).

## Partes em outra linguagem

Os dados sintéticos, a carga e a análise são em Python, porque não fazem parte do sistema medido: os números saem dos
spans dos serviços, não dos scripts (`decisoes.md`, D1).

## Como usei IA e quantas horas gastei

Gastei _ horas no total (`estudo/horas.md`). O Claude (Claude Code) escreveu a maior parte do código, explicando cada
parte. Eu decidi o que medir, as hipóteses, o que a telemetria guarda e a leitura dos resultados, e conferi rodando,
lendo os traces e questionando a análise. Assim achei dois erros nela, que foram refeitos: a H1 misturava o tamanho das
buscas com o número de voltas, e a H2 olhava o tempo quando a hipótese era sobre custo.
