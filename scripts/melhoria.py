"""A melhoria, do começo ao fim: por que foi escolhida, o que mudou, o efeito em A-B-A, onde o tempo e o custo caíram,
qual parte fez o quê e o que piorou.

Lê as rodadas antes, depois, antes2, so-instrucao e so-teto (os mesmos traces da análise, salvos em
resultados/<rodada>-traces.json.gz) e escreve resultados/melhoria.md.

Uso: docker compose run --rm scripts melhoria.py
"""

from collections import defaultdict

from analisar import PASTA, carregar, custo_partes, media, ms, pct, reta, tabela, usd

NIVEIS = (1, 5)


def var(a, d):
    return f"{(d - a) / a:+.0%}" if a else "-"


def resumo(ts):
    """Os números de uma rodada (ou de um pedaço dela) que a melhoria pode ter mudado."""
    ce, cs, te, tsai = custo_partes(ts)
    bs = [b for t in ts for b in t["buscas_info"]]
    return {
        "n": len(ts),
        "ok": sum(t["resultado"] == "ok" for t in ts) / len(ts),
        "p50": pct([t["total_ms"] for t in ts], 50),
        "p90": pct([t["total_ms"] for t in ts], 90),
        "p95": pct([t["total_ms"] for t in ts], 95),
        "media": media([t["total_ms"] for t in ts]),
        "modelo": media([t["modelo_ms"] for t in ts]),
        "busca": media([t["busca_ms"] for t in ts]),
        "voltas": media([t["voltas"] for t in ts]),
        "buscas": media([t["buscas"] for t in ts]),
        "saida": tsai / len(ts),
        "entrada": te / len(ts),
        "custo": media([t["custo"] for t in ts]),
        "custo_entrada": ce / len(ts),
        "custo_saida": cs / len(ts),
        "caracteres": media([t["resposta_caracteres"] for t in ts]),
        "cortadas": sum(t["resposta_cortada"] for t in ts) / len(ts),
        "limite": media([b["limite"] for b in bs]),
        "devolvidos": media([b["devolvidos"] for b in bs]),
    }


def main():
    r = {nome: carregar(nome)["tarefas"] for nome in ("antes", "depois", "antes2", "so-instrucao", "so-teto")}
    antes, depois, antes2 = r["antes"], r["depois"], r["antes2"]
    L = ["# A melhoria: respostas curtas", "",
         "Gerado por `scripts/melhoria.py` a partir dos traces das rodadas `antes`, `depois`, `antes2`, `so-instrucao` e "
         "`so-teto` (cópias em `resultados/<rodada>-traces.json.gz`). As rodadas usam as mesmas 80 perguntas, os mesmos "
         "usuários e os mesmos níveis; só muda o que está ligado no agente.", ""]

    # 1. Por que esta melhoria
    va = [v for t in antes for v in t["voltas_info"]]
    dur = lambda v: (v["ms"] - v["espera_ms"]) / 1000
    c, _, r2 = reta([[v["saida"] for v in va]], [dur(v) for v in va])
    fixa, por_token = c[0], c[1]
    total = sum(t["total_ms"] for t in antes) / 1000
    modelo = sum(t["modelo_ms"] for t in antes) / 1000
    busca = sum(t["busca_ms"] for t in antes) / 1000
    escrevendo = sum(v["saida"] for v in va) * por_token
    fixas = len(va) * fixa
    ce, cs, te, tsai = custo_partes(antes)
    L += ["## 1. Por que esta melhoria", "",
          "Na rodada `antes` (160 tarefas, os dois níveis):", "",
          tabela(["O que o `antes` mostrou", "Número", "Fonte"], [
              ["Parte do tempo da tarefa que é o modelo (todas as voltas)", f"{modelo / total:.1%}",
               "soma dos spans `volta` ÷ soma dos spans `tarefa`"],
              ["Parte do tempo que é a busca (com banco e autorização)", f"{busca / total:.1%}",
               "soma dos spans `busca` ÷ soma dos spans `tarefa`"],
              ["Regra de uma volta (H3)", f"{fixa:.2f} s + {por_token * 1000:.1f} ms por token de saída (R² {r2:.2f})",
               "reta sobre os spans `volta`"],
              ["Parte do tempo que é o modelo escrevendo", f"{escrevendo / total:.0%}",
               "tokens de saída × ms por token ÷ tempo total"],
              ["Parte do tempo que é a parte fixa das voltas", f"{fixas / total:.0%}",
               "voltas × parte fixa ÷ tempo total"],
              ["Saída, em % dos tokens e em % do custo", f"{tsai / (te + tsai):.0%} dos tokens, {cs / (ce + cs):.0%} do custo",
               "`gen_ai.usage.*` × preço do modelo"],
          ]), "",
          "O tempo está no modelo, e dentro dele o que mais pesa é escrever. A busca não valia otimizar. Encurtar as "
          "respostas ataca o tempo (cada token a menos são uns 14 ms) e o custo ao mesmo tempo (o token de saída custa "
          "4 vezes o de entrada). Menos voltas também ajudaria, mas mudaria o comportamento do agente; encurtar a "
          "resposta não muda o que ele busca.", ""]

    # 2. O que mudou
    L += ["## 2. O que mudou", "",
          "Duas mudanças no agente, ligadas por variáveis de ambiente no `docker-compose.yml`:", "",
          "- **A instrução** (`RESPOSTAS_ENXUTAS=1`): um trecho a mais nas instruções do modelo, em "
          "`agente/src/main.rs` (`INSTRUCOES_ENXUTAS`): responder em no máximo 120 palavras, só com o que foi "
          "perguntado; em listas, no máximo 5 itens e o total que existe; um relatório vira um resumo curto.",
          "- **O teto** (`MAX_TOKENS_RESPOSTA=400`): o pedido ao modelo leva `max_tokens = 400`, em "
          "`agente/src/modelo.rs`. É uma rede de segurança: se o modelo passar disso, a resposta é cortada "
          "(`resposta.cortada = true` no span `tarefa`).", "",
          "O resto (modelo, perguntas, dados, busca, autorização) é igual nas cinco rodadas.", ""]

    # 3. A-B-A
    L += ["## 3. O efeito, em A-B-A", "",
          "`antes` sem a melhoria, `depois` com ela, `antes2` sem ela de novo. Se o `antes2` voltar perto do `antes`, a "
          "diferença do `depois` é da melhoria, não do provedor mudando no tempo (H6).", ""]
    linhas = []
    for n in NIVEIS:
        ra, rd, r2_ = (resumo([t for t in x if t["nivel"] == n]) for x in (antes, depois, antes2))
        for nome, k, f in (("Duração p50", "p50", ms), ("Duração p90", "p90", ms), ("Duração p95", "p95", ms),
                           ("Duração média", "media", ms), ("Custo médio", "custo", usd),
                           ("Tokens de saída por tarefa", "saida", lambda x: f"{x:.0f}"),
                           ("Voltas por tarefa", "voltas", lambda x: f"{x:.2f}")):
            linhas.append([n, nome, f(ra[k]), f(rd[k]), var(ra[k], rd[k]), f(r2_[k]), var(ra[k], r2_[k])])
        linhas.append([n, "Tarefas com sucesso", f"{ra['ok']:.0%}", f"{rd['ok']:.0%}", "", f"{r2_['ok']:.0%}", ""])
    L += [tabela(["Nível", "Medida", "antes", "depois", "depois × antes", "antes2", "antes2 × antes"], linhas), "",
          "Fonte: span `tarefa` (duração, `tarefa.custo_total`, `tarefa.tokens_saida_total`, `tarefa.voltas`, "
          "`tarefa.resultado`). Percentis pelo posto mais próximo, 80 tarefas por nível.", ""]

    # 4. Onde o tempo caiu
    ra, rd = resumo(antes), resumo(depois)
    previsto = (rd["voltas"] - ra["voltas"]) * fixa + (rd["saida"] - ra["saida"]) * por_token
    queda = (ra["media"] - rd["media"]) / 1000
    curtas = {nome: pct([v["ms"] - v["espera_ms"] for t in r[nome] for v in t["voltas_info"] if v["saida"] <= 50], 50)
              for nome in ("antes", "depois", "antes2")}
    L += ["## 4. Onde o tempo caiu", "",
          "Por tarefa, os dois níveis juntos (médias):", "",
          tabela(["Etapa", "antes", "depois", "Variação"], [
              ["Tarefa inteira", ms(ra["media"]), ms(rd["media"]), var(ra["media"], rd["media"])],
              ["Modelo (todas as voltas)", ms(ra["modelo"]), ms(rd["modelo"]), var(ra["modelo"], rd["modelo"])],
              ["Busca (com banco e autorização)", ms(ra["busca"]), ms(rd["busca"]), var(ra["busca"], rd["busca"])],
              ["Voltas", f"{ra['voltas']:.2f}", f"{rd['voltas']:.2f}", var(ra["voltas"], rd["voltas"])],
              ["Tokens de saída", f"{ra['saida']:.0f}", f"{rd['saida']:.0f}", var(ra["saida"], rd["saida"])],
          ]), "",
          f"**Conferência com a regra da H3** (medida no `antes`: {fixa:.2f} s por volta + {por_token * 1000:.1f} ms por "
          f"token). A saída caiu {ra['saida'] - rd['saida']:.0f} tokens por tarefa e as voltas mudaram "
          f"{rd['voltas'] - ra['voltas']:+.2f}: a regra prevê {-previsto:.2f} s a menos. A tarefa média caiu "
          f"{queda:.2f} s. Escrever menos explica {-previsto / queda:.0%} do ganho; sobram {queda + previsto:.2f} s.", "",
          tabela(["Voltas curtas (até 50 tokens de saída, quase todas pedidos de busca)", "antes", "depois", "antes2"], [
              ["Duração p50", ms(curtas["antes"]), ms(curtas["depois"]), ms(curtas["antes2"])],
          ]), "",
          f"De onde vêm os {queda + previsto:.2f} s que sobram: no `depois`, **toda** volta ficou mais rápida, até as "
          "curtas, que a melhoria não muda (escrevem o mesmo e ainda recebem mais entrada, por causa da instrução). O "
          "provedor foi o mesmo nas três rodadas (`volta.provedor`). O mais provável é o provedor num momento mais "
          "rápido (H6): o A-B-A mostra que antes e depois do `depois` ele estava igual, mas não descarta uma janela "
          "mais rápida bem durante o `depois`.", "",
          f"**Estimativa conservadora do efeito da melhoria:** só a parte que a regra explica, {-previsto:.2f} s em "
          f"{ra['media'] / 1000:.2f} s, ou {-previsto / ra['media'] * 1000:.0%} na duração média. O valor medido "
          f"({(rd['media'] - ra['media']) / ra['media']:+.0%}) inclui o provedor mais rápido.", ""]

    # 5. Onde o custo caiu
    L += ["## 5. Onde o custo caiu", "",
          tabela(["Por tarefa", "antes", "depois", "Variação"], [
              ["Tokens de entrada", f"{ra['entrada']:.0f}", f"{rd['entrada']:.0f}", var(ra["entrada"], rd["entrada"])],
              ["Tokens de saída", f"{ra['saida']:.0f}", f"{rd['saida']:.0f}", var(ra["saida"], rd["saida"])],
              ["Custo da entrada", usd(ra["custo_entrada"]), usd(rd["custo_entrada"]),
               var(ra["custo_entrada"], rd["custo_entrada"])],
              ["Custo da saída", usd(ra["custo_saida"]), usd(rd["custo_saida"]), var(ra["custo_saida"], rd["custo_saida"])],
              ["Custo total", usd(ra["custo"]), usd(rd["custo"]), var(ra["custo"], rd["custo"])],
          ]), "",
          "Fonte: spans `volta` (`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `volta.tokens_cache`) × preço "
          "do modelo, que bate com `volta.custo`. O custo caiu quase todo pela saída: o token de saída custa 4 vezes o "
          "de entrada, e a entrada mal mudou.", ""]

    # 6. Por categoria
    por_cat = defaultdict(lambda: ([], []))
    for t in antes:
        por_cat[t["categoria"]][0].append(t)
    for t in depois:
        por_cat[t["categoria"]][1].append(t)
    linhas = []
    for cat, (a, d) in por_cat.items():
        sa, sd = resumo(a), resumo(d)
        linhas.append([cat, ms(sa["media"]), ms(sd["media"]), var(sa["media"], sd["media"]), usd(sa["custo"]),
                       usd(sd["custo"]), var(sa["custo"], sd["custo"]), f"{sa['saida']:.0f} → {sd['saida']:.0f}"])
    L += ["## 6. Por categoria de pergunta", "",
          tabela(["Categoria", "Média antes", "Média depois", "Variação", "Custo antes", "Custo depois", "Variação",
                  "Tokens de saída"], linhas), "",
          "Quem escrevia muito ganhou muito (`relatorio`, `ampla`). Quem já escrevia pouco (`sem_resultado`, "
          "`encadeada`) quase não ganhou tempo e ficou mais caro: veja a seção 8.", ""]

    # 7. Ablação
    ids = lambda ts: {(t["pergunta_id"], t["nivel"]) for t in ts}
    alvo = ids(r["so-instrucao"]) & ids(r["so-teto"])
    mesmas = lambda ts: [t for t in ts if (t["pergunta_id"], t["nivel"]) in alvo]
    linhas = []
    for nome, ts in (("Nenhuma (antes)", mesmas(antes)), ("Só a instrução (so-instrucao)", r["so-instrucao"]),
                     ("Só o teto de 400 (so-teto)", r["so-teto"]), ("As duas (depois)", mesmas(depois))):
        s = resumo(ts)
        linhas.append([nome, s["n"], ms(s["p50"]), ms(s["media"]), f"{s['saida']:.0f}", usd(s["custo"]),
                       f"{s['cortadas']:.0%}"])
    L += ["## 7. Qual parte fez o quê (ablação)", "",
          f"As rodadas `so-instrucao` e `so-teto` ligam uma parte de cada vez, com {len(alvo)} das perguntas do nível 1 "
          "(3 por categoria). As linhas `antes` e `depois` usam só essas mesmas perguntas.", "",
          tabela(["Configuração", "Tarefas", "p50", "Média", "Tokens de saída por tarefa", "Custo médio",
                  "Respostas cortadas"], linhas), "",
          "Fonte: span `tarefa` (duração, `tarefa.tokens_saida_total`, `tarefa.custo_total`, `resposta.cortada`). Com "
          f"{len(alvo)} tarefas por linha, a tabela mostra a direção, não números precisos.", "",
          "A instrução faz o trabalho: o modelo escreve menos e termina a resposta. O teto sozinho também encurta, mas "
          "cortando respostas no meio. Com a instrução ligada, o teto quase nunca é atingido: fica como rede de "
          "segurança.", ""]

    # 8. O que piorou
    primeira = lambda ts: media([t["voltas_info"][0]["entrada"] for t in ts if t["voltas_info"]])
    pa, pd = primeira(antes), primeira(depois)
    mais_caras = [cat for cat, (a, d) in por_cat.items() if resumo(d)["custo"] > resumo(a)["custo"]]
    L += ["## 8. O que piorou", "",
          tabela(["O que", "antes", "depois", "Fonte"], [
              ["Tamanho da resposta (caracteres)", f"{ra['caracteres']:.0f}", f"{rd['caracteres']:.0f}",
               "`resposta.caracteres` no span `tarefa`"],
              ["Registros pedidos por busca (`limite`)", f"{ra['limite']:.1f}", f"{rd['limite']:.1f}",
               "`busca.limite` no span `busca`"],
              ["Registros devolvidos por busca", f"{ra['devolvidos']:.1f}", f"{rd['devolvidos']:.1f}",
               "`busca.registros_devolvidos`"],
              ["Tokens de entrada da 1ª volta (as instruções + a pergunta)", f"{pa:.0f}", f"{pd:.0f}",
               "`gen_ai.usage.input_tokens` da 1ª `volta`"],
              ["Respostas cortadas pelo teto", f"{ra['cortadas']:.0%}", f"{rd['cortadas']:.0%}",
               "`resposta.cortada`"],
          ]), "",
          f"- **Respostas {1 - rd['caracteres'] / ra['caracteres']:.0%} mais curtas.** É o objetivo, mas listas longas "
          "agora mostram só 5 itens e o total.",
          f"- **O modelo passou a pedir menos registros** ({ra['limite']:.1f} para {rd['limite']:.1f} por busca): a "
          "instrução de ser breve também muda o que ele busca.",
          f"- **A instrução encarece toda volta:** ela vai junto em cada chamada ({pd - pa:+.0f} tokens na 1ª volta). "
          "Nas perguntas que já tinham resposta curta, isso pesa mais que o ganho: "
          + (", ".join(f"`{c}`" for c in mais_caras) or "nenhuma") + " ficaram mais caras (seção 6).",
          "- **A qualidade da resposta não foi medida.** A telemetria não guarda o texto (privacidade), então não dá "
          "para dizer, com dados, se as respostas curtas continuam boas. É uma suposição, não uma medida.", ""]

    with open(f"{PASTA}/melhoria.md", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
