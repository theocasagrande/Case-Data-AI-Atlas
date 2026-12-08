# Relatório: telemetria de um agente de IA

## O que construí e o que medi

Um agente em Rust que responde perguntas sobre um CRM com tool calling (gpt-4o-mini pela OpenRouter), uma busca em Rust
sobre Postgres e o OpenFGA, que confere registro a registro o que cada usuário pode ver. O OpenTelemetry liga os três
num trace por tarefa, com métricas e logs, num Grafana com SLOs e alertas. Escrevi seis hipóteses antes de medir (todas elas estão nas análises em resultados/), e
cada medida testa uma delas: por tarefa, duração, voltas, buscas, tokens, custo e retries; por chamada ao modelo,
duração, tokens e custo; por busca, duração, tamanho do resultado e candidatos checados; por checagem, duração e
decisão. Não guardo o texto das perguntas e respostas nem o id do usuário (D4). A carga tem 80 perguntas, rodadas com
1 e com 5 tarefas ao mesmo tempo.

## O que encontrei

O modelo ocupa 98% do tempo da tarefa; a busca, menos de 2%. A H3 foi a mais forte: cada chamada leva 0,95 s fixos
mais 14,3 ms por token de saída (R² 0,98), ou seja, o que demora é o modelo escrever. A H1 se confirmou no tempo: cada
volta a mais soma de 0,7 a 1,0 s, mesmo com a saída igual, mas o custo só depende dos tokens. A H2 se confirmou: cada
KB de busca na conversa soma uns 340 tokens de entrada em toda volta seguinte. A H4 vale (2 ms por checagem), mas pesa
pouco. A H5 não se confirmou com o modelo pago: o nível 5 fez 75 chamadas por minuto e não houve nenhum 429. Um
modelo gratuito (20 por minuto) bateria no limite e pesaria no tempo, mas não no custo; não testei, porque o uso real é
pago. Pela H6, a mesma carga repetida variou até 14%.

## A melhoria

Pedi respostas curtas e pus um teto de 400 tokens de saída. Em A-B-A, o p50 caiu de 6,34 para 3,37 s (−47%) e voltou
a 6,2 s sem a melhoria. O custo caiu 30%, porque o token de saída custa 4 vezes o de entrada: a saída era 18% dos
tokens, mas 49% do custo. A regra da H3 explica 74% da queda de tempo; o resto parece ser o provedor mais rápido
naquele momento, então a estimativa conservadora é de −41%. As perguntas curtas ficaram até 14% mais caras. Suposição: a
qualidade se manteve (não medi).

## SLOs, alertas e uso de IA

Em 7 dias, 99% das tarefas sem falha e 95% em até 10 s (hoje o p95 é 7 s); em 1 dia, até US$ 0,002 por tarefa (hoje
US$ 0,00034). O A1 acorda o time do agente com mais de 5% de tarefas falhando em 10 minutos; o A2 avisa com mais de
10% das chamadas ao modelo falhando, antes de o usuário sentir; o A3 acorda a plataforma com mais de 5 checagens com
erro em 2 minutos, porque aí a tarefa "dá certo" com uma resposta vazia. Os scripts em Python ficam fora do sistema medido (D1). Gastei cerca de 19 horas no total. O Claude Code escreveu a maior parte do código,
explicando cada parte, e me ajudou com a teoria; eu decidi o que medir, as hipóteses e a leitura dos resultados, e
conferi lendo os traces e questionando a análise.
