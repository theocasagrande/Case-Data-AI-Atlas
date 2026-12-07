# Falhas provocadas (2026-12-07)

As rodadas de carga não tiveram nenhuma falha (528 tarefas). Para mostrar falhas com trace, elas foram provocadas.
Os traces completos estão em `resultados/falhas-traces.json.gz` (chave = trace_id, com o nome do experimento).

| Experimento | Como foi provocado | trace_id | O que o trace mostra | Resultado da tarefa |
|---|---|---|---|---|
| Autorização fora, **sem** disjuntor | `docker compose stop openfga` | `b7ed51e910996550def84191f856f4ed` | `ferramenta` 30,0 s com erro (o agente desistiu); `busca` cortada; 15 `checagem` de 2,0 s cada, todas `autorizacao.decisao = erro` | `ok`, em 32,3 s, resposta de 148 caracteres |
| Idem, o modelo tentou de novo | idem | `7b77a4ad9104d402a6be7f0ebfe7046b` | Duas ferramentas de 30 s: a mensagem de erro dizia "tente de novo" | `ok`, em 63,4 s |
| Autorização fora, **com** disjuntor | idem, depois da correção | `d833fc7d9dab3c43a4cddc9f09dd490e` | 3 `checagem` com erro; `busca` 6,0 s com `busca.interrompida = true` e status de erro; `ferramenta.erro = true`; log de aviso `autorizacao_indisponivel` com o trace_id | `ok`, em 7,7 s, resposta de 76 caracteres ("não foi possível consultar") |
| Chave da OpenRouter inválida | agente separado com `OPENROUTER_API_KEY` falsa (porta 8093) | `a4cae02cd4e42c90e711594fb34b2687` | 1 `tentativa` com `http.response.status_code = 401`; sem retry (4xx que não é 408/429 não adianta repetir) | `falha`, `modelo_recusou`, em 0,1 s |
| Limite de voltas | agente separado com `MAX_VOLTAS=2` (porta 8094), pergunta encadeada longa | `5568871f71dab0b09f236aa0a3f82d4d` | 2 `volta`, as duas com `finish_reasons = tool_calls` (o modelo ainda queria buscar) | `falha`, `limite_voltas`, em 2,1 s |

## O alerta A3 na falha com disjuntor (medido)

| Momento | Estado do A3 |
|---|---|
| 0 s | OpenFGA parado; 3 tarefas começam |
| 25 s | As 3 tarefas terminam (8 s cada); 9 checagens com erro |
| 30 s | Pendente |
| 91 s | Disparando |

## A correção que a falha provocou

O primeiro experimento mostrou que, com o OpenFGA fora, cada candidato esperava o timeout de 2 s, e a busca só
parava quando o agente desistia (30 s). Correção (`busca/src/main.rs`, `ERROS_SEGUIDOS_MAX = 3`): depois de 3 erros
seguidos, a busca desiste, devolve 503 "autorização indisponível" e não devolve nenhum registro (continua fail closed).
O agente repassa ao modelo uma mensagem para **não** tentar de novo. Efeito: tarefa de 32 a 63 s para cerca de 8 s.
