"""Análise de uma rodada de carga: lê os traces de cada tarefa no Tempo e monta as tabelas do relatório.

Uso:
    docker compose run --rm scripts analisar.py --rodada antes
    docker compose run --rm scripts analisar.py --rodada depois --comparar antes

Fonte de todos os números: os spans de cada trace (nome do span e atributo indicados em cada tabela).
Os traces baixados ficam em resultados/<rodada>-traces.json.gz, para a análise poder ser refeita sem o Tempo.
A saída vai para resultados/<rodada>-analise.md.
"""

import argparse
import gzip
import json
import os
import statistics
import time
from collections import Counter, defaultdict

import httpx

TEMPO = os.environ.get("TEMPO_URL", "http://localhost:3200")
PASTA = "/resultados" if os.path.isdir("/resultados") else "resultados"
LIMITE_GRATUITO = 20  # chamadas por minuto de um modelo gratuito na OpenRouter (H5)
REPETICAO = ("antes", "antes2")  # a mesma carga, rodada duas vezes sem mudar nada (H6)

# Preço do openai/gpt-4o-mini na OpenRouter, em US$ por token. Serve só para separar o custo de uma volta em
# "entrada" e "saída" (a OpenRouter devolve o total, em `volta.custo`); a análise confere que a soma bate com ele.
PRECO_ENTRADA, PRECO_ENTRADA_CACHE, PRECO_SAIDA = 0.15e-6, 0.075e-6, 0.60e-6


# ---------------------------------------------------------------- leitura dos traces

def tem_tarefa(trace):
    """O trace está completo quando já tem o span raiz `tarefa` (ele é o último a terminar e a chegar)."""
    if not trace:
        return False
    for lote in trace.get("batches") or trace.get("resourceSpans") or []:
        for escopo in lote.get("scopeSpans", []):
            if any(s.get("name") == "tarefa" for s in escopo.get("spans", [])):
                return True
    return False


def baixar_traces(registros, rodada):
    """Baixa cada trace do Tempo (ou lê do arquivo salvo numa análise anterior)."""
    arquivo = f"{PASTA}/{rodada}-traces.json.gz"
    salvos = {}
    if os.path.exists(arquivo):
        with gzip.open(arquivo, "rt", encoding="utf-8") as f:
            salvos = json.load(f)
    # Um trace salvo sem o span `tarefa` estava incompleto (baixado antes de todos os spans chegarem): baixa de novo.
    faltam = [r["trace_id"] for r in registros
              if r.get("trace_id") and not tem_tarefa(salvos.get(r["trace_id"]))]
    with httpx.Client(timeout=30) as http:
        for n, trace_id in enumerate(faltam, 1):
            for _ in range(10):  # o trace pode levar alguns segundos para chegar ao Tempo
                r = http.get(f"{TEMPO}/api/traces/{trace_id}")
                if r.status_code == 200 and tem_tarefa(r.json()):
                    salvos[trace_id] = r.json()
                    break
                time.sleep(3)
            print(f"\r  traces baixados: {n}/{len(faltam)}", end="", flush=True)
    if faltam:
        print()
        with gzip.open(arquivo, "wt", encoding="utf-8") as f:
            json.dump(salvos, f)
    return salvos


def valor(v):
    # Números gravados como texto (traces antigos, de antes da conversão para u64) voltam a ser números.
    texto = v.get("stringValue")
    if isinstance(texto, str) and texto.isdigit():
        return int(texto)
    for chave in ("stringValue", "boolValue", "doubleValue"):
        if chave in v:
            return v[chave]
    if "intValue" in v:
        return int(v["intValue"])
    return None


def spans_do_trace(trace):
    """Lista plana de spans: nome, serviço, duração em ms, atributos, id e pai."""
    lotes = trace.get("batches") or trace.get("resourceSpans") or []
    spans = []
    for lote in lotes:
        servico = next((valor(a["value"]) for a in lote["resource"]["attributes"] if a["key"] == "service.name"), "")
        for escopo in lote.get("scopeSpans", []):
            for s in escopo["spans"]:
                spans.append({
                    "nome": s["name"], "servico": servico,
                    "inicio": int(s["startTimeUnixNano"]),
                    "ms": (int(s["endTimeUnixNano"]) - int(s["startTimeUnixNano"])) / 1e6,
                    "attr": {a["key"]: valor(a["value"]) for a in s.get("attributes", [])},
                })
    return sorted(spans, key=lambda s: s["inicio"])


def resumir(registro, trace):
    """Uma tarefa → os números por etapa, tirados dos spans."""
    spans = spans_do_trace(trace)
    de = lambda nome: [s for s in spans if s["nome"] == nome and s["servico"] in ("agente", "busca")]
    tarefa = de("tarefa")[0]
    a = tarefa["attr"]
    voltas, ferramentas, buscas = de("volta"), de("ferramenta"), de("busca")
    modelo_ms = sum(v["ms"] for v in voltas)
    ferramenta_ms = sum(f["ms"] for f in ferramentas)

    # Para H2: em cada volta a partir da 2ª, quantos bytes de resultado de busca a conversa já carregava.
    voltas_info, bytes_acumulados = [], 0
    for s in spans:
        if s["nome"] == "ferramenta" and s["servico"] == "agente":
            bytes_acumulados += s["attr"].get("ferramenta.tamanho_resultado") or 0
        if s["nome"] == "volta" and s["servico"] == "agente":
            va = s["attr"]
            voltas_info.append({
                "numero": va.get("volta.numero"), "ms": s["ms"], "provedor": va.get("volta.provedor") or "?",
                "entrada": va.get("gen_ai.usage.input_tokens") or 0, "saida": va.get("gen_ai.usage.output_tokens") or 0,
                "custo": va.get("volta.custo") or 0.0, "espera_ms": va.get("volta.tempo_espera_ms") or 0,
                "cache": va.get("volta.tokens_cache") or 0,
                "bytes_de_busca_na_conversa": bytes_acumulados,
            })

    return {
        **registro,
        "inicio": tarefa["inicio"] / 1e9,
        "total_ms": tarefa["ms"],
        "modelo_ms": modelo_ms,
        "espera_ms": a.get("tarefa.tempo_espera_ms") or 0,
        "ferramenta_ms": ferramenta_ms,
        "busca_ms": sum(b["ms"] for b in buscas),
        "banco_ms": sum(s["ms"] for s in de("consulta_banco")),
        "checagens_ms": sum(s["ms"] for s in de("checagem")),
        "agente_ms": max(tarefa["ms"] - modelo_ms - ferramenta_ms, 0),
        "voltas": a.get("tarefa.voltas") or 0,
        "buscas": a.get("tarefa.buscas") or 0,
        "buscas_repetidas": a.get("tarefa.buscas_repetidas") or 0,
        "tentativas": a.get("tarefa.tentativas") or 0,
        "respostas_429": a.get("tarefa.respostas_429") or 0,
        "tokens_entrada": a.get("tarefa.tokens_entrada_total") or 0,
        "tokens_saida": a.get("tarefa.tokens_saida_total") or 0,
        "custo": a.get("tarefa.custo_total") or 0.0,
        "resultado": a.get("tarefa.resultado"),
        "tipo_falha": a.get("tarefa.tipo_falha"),
        "time": a.get("usuario.time"),
        "resposta_caracteres": a.get("resposta.caracteres") or 0,
        "resposta_cortada": bool(a.get("resposta.cortada")),
        "voltas_info": voltas_info,
        # Custo da própria telemetria: quantos spans cada serviço gerou e o tamanho do trace comprimido.
        "spans_por_servico": dict(Counter(s["servico"] for s in spans)),
        "trace_kb": len(gzip.compress(json.dumps(trace).encode("utf-8"))) / 1024,
        "buscas_info": [{"ms": b["ms"], "checados": b["attr"].get("busca.checados") or 0,
                         "candidatos": b["attr"].get("busca.candidatos") or 0,
                         "erros": b["attr"].get("busca.erros_autorizacao") or 0,
                         "limite": b["attr"].get("busca.limite") or 0,
                         "devolvidos": b["attr"].get("busca.registros_devolvidos") or 0} for b in buscas],
    }


# ---------------------------------------------------------------- estatística e formatação

def pct(valores, p):
    """Percentil pelo método do posto mais próximo: um valor que de fato aconteceu."""
    if not valores:
        return float("nan")
    v = sorted(valores)
    return v[max(0, min(len(v) - 1, round(p / 100 * len(v) + 0.5) - 1))]


def media(valores):
    return statistics.fmean(valores) if valores else float("nan")


def ms(x):
    return "-" if x != x else (f"{x / 1000:.2f} s" if x >= 1000 else f"{x:.0f} ms")


def usd(x):
    return f"US$ {x:.5f}"


def tabela(cabecalho, linhas):
    out = ["| " + " | ".join(cabecalho) + " |", "|" + "---|" * len(cabecalho)]
    out += ["| " + " | ".join(str(c) for c in linha) + " |" for linha in linhas]
    return "\n".join(out)


def reta(colunas, y):
    """Mínimos quadrados: y ≈ c0 + c1·x1 + c2·x2 ... Devolve (coeficientes, margens de 95% (≈ 2 erros-padrão), R²).

    Com mais de uma coluna, cada coeficiente é o efeito daquela variável com as outras mantidas iguais: é assim que
    se separa o efeito das voltas do efeito do tamanho da resposta, que mudam juntos entre as perguntas.
    """
    n, k = len(y), len(colunas) + 1
    X = [[1.0] + [float(c[i]) for c in colunas] for i in range(n)]
    A = [[sum(X[r][i] * X[r][j] for r in range(n)) for j in range(k)] for i in range(k)]
    b = [sum(X[r][i] * y[r] for r in range(n)) for i in range(k)]
    inv = [[float(i == j) for j in range(k)] for i in range(k)]
    for c in range(k):  # Gauss-Jordan: inverte A
        piv = max(range(c, k), key=lambda r: abs(A[r][c]))
        A[c], A[piv], inv[c], inv[piv] = A[piv], A[c], inv[piv], inv[c]
        d = A[c][c]
        A[c] = [v / d for v in A[c]]
        inv[c] = [v / d for v in inv[c]]
        for r in range(k):
            if r != c and A[r][c]:
                f = A[r][c]
                A[r] = [a - f * bb for a, bb in zip(A[r], A[c])]
                inv[r] = [a - f * bb for a, bb in zip(inv[r], inv[c])]
    coef = [sum(inv[i][j] * b[j] for j in range(k)) for i in range(k)]
    prev = [sum(c * x for c, x in zip(coef, linha)) for linha in X]
    sq_res = sum((a - p) ** 2 for a, p in zip(y, prev))
    my = sum(y) / n
    r2 = 1 - sq_res / (sum((a - my) ** 2 for a in y) or 1)
    s2 = sq_res / max(n - k, 1)
    margem = [2 * (s2 * inv[i][i]) ** 0.5 for i in range(k)]
    return coef, margem, r2


def custo_partes(tarefas):
    """Custo da entrada e da saída, somando as voltas: tokens × preço do modelo (a mesma conta do `volta.custo`)."""
    vs = [v for t in tarefas for v in t["voltas_info"]]
    entrada = sum((v["entrada"] - v["cache"]) * PRECO_ENTRADA + v["cache"] * PRECO_ENTRADA_CACHE for v in vs)
    saida = sum(v["saida"] * PRECO_SAIDA for v in vs)
    return entrada, saida, sum(v["entrada"] for v in vs), sum(v["saida"] for v in vs)


def faixa(x, limites, nomes):
    for limite, nome in zip(limites, nomes):
        if x <= limite:
            return nome
    return nomes[-1]


# ---------------------------------------------------------------- as tabelas

ETAPAS = [
    ("Tarefa inteira", "total_ms", "span `tarefa` (duração)"),
    ("Modelo (todas as voltas)", "modelo_ms", "soma dos spans `volta`"),
    ("  das quais: espera de retry", "espera_ms", "`tarefa.tempo_espera_ms`"),
    ("Ferramenta (busca, visto do agente)", "ferramenta_ms", "soma dos spans `ferramenta`"),
    ("  Busca (no serviço)", "busca_ms", "soma dos spans `busca`"),
    ("    Consulta ao banco", "banco_ms", "soma dos spans `consulta_banco`"),
    ("    Checagens no OpenFGA", "checagens_ms", "soma dos spans `checagem`"),
    ("Agente (o resto)", "agente_ms", "`tarefa` − voltas − ferramentas"),
]


def relatorio(tarefas, rodada, base=None, repeticao=None):
    niveis = sorted({t["nivel"] for t in tarefas})
    por_nivel = {n: [t for t in tarefas if t["nivel"] == n] for n in niveis}
    L = [f"# Análise da rodada `{rodada}`", "",
         f"{len(tarefas)} tarefas com trace. Gerado por `scripts/analisar.py` a partir dos traces no Tempo "
         f"(cópia em `resultados/{rodada}-traces.json.gz`). Percentis pelo posto mais próximo.", ""]

    # 1. Resumo por nível
    L += ["## 1. Resumo por nível de concorrência", ""]
    linhas = []
    for n, ts in por_nivel.items():
        ok = [t for t in ts if t["resultado"] == "ok"]
        tot = [t["total_ms"] for t in ts]
        linhas.append([n, len(ts), f"{len(ok)} ({len(ok) / len(ts):.0%})", ms(pct(tot, 50)), ms(pct(tot, 90)),
                       ms(pct(tot, 95)), ms(max(tot)), usd(media([t["custo"] for t in ts])),
                       usd(sum(t["custo"] for t in ts)), f"{media([t['voltas'] for t in ts]):.2f}",
                       sum(t["respostas_429"] for t in ts)])
    L += [tabela(["Nível", "Tarefas", "Ok", "p50", "p90", "p95", "Máx", "Custo médio", "Custo total",
                  "Voltas médias", "Respostas 429"], linhas), "",
          "Fonte: span `tarefa` (duração e atributos `tarefa.resultado`, `tarefa.custo_total`, `tarefa.voltas`, "
          "`tarefa.respostas_429`).", ""]
    falhas = [t for t in tarefas if t["resultado"] != "ok"]
    if falhas:
        tipos = defaultdict(int)
        for t in falhas:
            tipos[(t["nivel"], t["tipo_falha"])] += 1
        L += ["Falhas por tipo: " + "; ".join(f"nível {n}, `{tipo}`: {q}" for (n, tipo), q in sorted(tipos.items())),
              ""]

    # 2. Por etapa
    L += ["## 2. Tempo por etapa e por nível", "",
          "Por tarefa. \"% do total\" = soma da etapa em todas as tarefas ÷ soma das durações das tarefas.", ""]
    cab = ["Etapa"] + [f"N{n} {c}" for n in niveis for c in ("p50", "p90", "máx", "% do total")] + ["Fonte"]
    linhas = []
    for nome, chave, fonte in ETAPAS:
        linha = [nome]
        for n in niveis:
            v = [t[chave] for t in por_nivel[n]]
            soma_total = sum(t["total_ms"] for t in por_nivel[n]) or 1
            linha += [ms(pct(v, 50)), ms(pct(v, 90)), ms(max(v)), f"{sum(v) / soma_total:.1%}"]
        linhas.append(linha + [fonte])
    L += [tabela(cab, linhas), ""]

    # 3. Por categoria
    L += ["## 3. Por categoria de pergunta", ""]
    linhas = []
    for cat in dict.fromkeys(t["categoria"] for t in tarefas):
        ts = [t for t in tarefas if t["categoria"] == cat]
        linhas.append([cat, ts[0].get("hipotese", ""), len(ts), f"{media([t['voltas'] for t in ts]):.1f}",
                       f"{media([t['buscas'] for t in ts]):.1f}", f"{media([t['tokens_entrada'] for t in ts]):.0f}",
                       f"{media([t['tokens_saida'] for t in ts]):.0f}", usd(media([t['custo'] for t in ts])),
                       ms(pct([t["total_ms"] for t in ts], 50)), ms(max(t["total_ms"] for t in ts))])
    L += [tabela(["Categoria", "Provoca", "Tarefas", "Voltas", "Buscas", "Tokens entrada", "Tokens saída",
                  "Custo médio", "p50", "Máx"], linhas), "",
          "Fonte: span `tarefa` (atributos `pergunta.categoria`, `tarefa.*`).", ""]

    # 4. Hipóteses
    L += ["## 4. As hipóteses, com os dados", ""]

    L += ["### H1: mais voltas, mais tempo e muito mais custo", ""]
    grupos = defaultdict(list)
    for t in tarefas:
        grupos[t["voltas"]].append(t)
    L += [tabela(["Voltas", "Tarefas", "Duração média", "Custo médio", "Tokens de entrada médios"],
                 [[v, len(g), ms(media([t["total_ms"] for t in g])), usd(media([t["custo"] for t in g])),
                   f"{media([t['tokens_entrada'] for t in g]):.0f}"] for v, g in sorted(grupos.items())]),
          "", "Fonte: span `tarefa` (`tarefa.voltas`, duração, `tarefa.custo_total`, `tarefa.tokens_entrada_total`).", "",
          "Cuidado: cada linha acima é um grupo diferente de perguntas, que muda também no tamanho das buscas e da "
          "resposta. As duas tabelas abaixo separam o efeito das voltas.", ""]
    mesmas = defaultdict(list)
    for t in tarefas:
        mesmas[t["buscas"]].append(t)
    linhas = []
    for nb, ts in sorted(mesmas.items()):
        por_v = defaultdict(list)
        for t in ts:
            por_v[t["voltas"]].append(t)
        if len(por_v) < 2:
            continue
        for v, g in sorted(por_v.items()):
            linhas.append([nb, v, len(g), ", ".join(sorted({t["categoria"] for t in g})),
                           f"{media([t['tokens_entrada'] for t in g]):.0f}", f"{media([t['tokens_saida'] for t in g]):.0f}",
                           ms(media([t["total_ms"] for t in g])), usd(media([t["custo"] for t in g]))])
    if linhas:
        L += ["**Mesmo número de buscas, voltas diferentes** (buscas pedidas de uma vez ou uma depois da outra)", "",
              tabela(["Buscas", "Voltas", "Tarefas", "Categorias", "Tokens de entrada", "Tokens de saída",
                      "Duração média", "Custo médio"], linhas), ""]
    ok = [t for t in tarefas if t["resultado"] == "ok"]
    if len({t["voltas"] for t in ok}) > 1:
        c, m, r2 = reta([[t["voltas"] for t in ok], [t["tokens_saida"] for t in ok]], [t["total_ms"] / 1000 for t in ok])
        L += ["**Efeito de uma volta a mais com a mesma saída** (reta: duração ≈ a + b·voltas + c·tokens de saída)", "",
              tabela(["Tarefas", "Cada volta a mais", "Cada token de saída a mais", "R²"],
                     [[len(ok), f"+{c[1]:.2f} s (± {m[1]:.2f})", f"+{c[2] * 1000:.1f} ms (± {m[2] * 1000:.1f})",
                       f"{r2:.2f}"]]), "",
              "O custo não depende das voltas em si: é o preço dos tokens. Uma volta a mais só encarece pelo que ela "
              "reenvia (a conversa inteira, com os resultados de busca) e pelo que escreve.", ""]

    L += ["### H2: resultado de busca grande encarece as voltas seguintes", ""]
    nomes = ["1ª volta (nenhuma busca ainda)", "até 2 KB", "2 a 8 KB", "mais de 8 KB"]
    grupos = defaultdict(list)
    for t in tarefas:
        for v in t["voltas_info"]:
            grupos[faixa(v["bytes_de_busca_na_conversa"], [0, 2048, 8192], nomes)].append(v)
    todas = [v for t in tarefas for v in t["voltas_info"]]
    dur = lambda v: (v["ms"] - v["espera_ms"]) / 1000
    c_ent = lambda v: (v["entrada"] - v["cache"]) * PRECO_ENTRADA + v["cache"] * PRECO_ENTRADA_CACHE
    c_sai = lambda v: v["saida"] * PRECO_SAIDA
    L += ["Cada linha é um grupo de **voltas** (não de tarefas), pelo total de resultados de busca que já estavam na "
          f"conversa quando a volta começou. Toda tarefa tem uma 1ª volta, antes de qualquer busca: por isso a 1ª linha "
          f"tem uma volta por tarefa. As {len(todas)} voltas de {len(tarefas)} tarefas somam as linhas.", "",
          tabela(["Resultados de busca já na conversa", "Voltas", "Tokens de entrada médios", "dos quais em cache",
                  "Custo da entrada", "Custo da saída", "Custo médio da volta"],
                 [[nome, len(g), f"{media([v['entrada'] for v in g]):.0f}", f"{media([v['cache'] for v in g]):.0f}",
                   usd(media([c_ent(v) for v in g])), usd(media([c_sai(v) for v in g])),
                   usd(media([v["custo"] for v in g]))]
                  for nome in nomes if (g := grupos[nome])]),
          "", "Fonte: spans `volta` (`gen_ai.usage.input_tokens`, `volta.tokens_cache`, `gen_ai.usage.output_tokens`, "
          "`volta.custo`) e soma de `ferramenta.tamanho_resultado` dos spans `ferramenta` anteriores no mesmo trace. "
          "Custo da entrada e da saída: tokens × preço do modelo; a diferença máxima entre essa soma e `volta.custo` foi "
          f"US$ {max(abs(c_ent(v) + c_sai(v) - v['custo']) for v in todas):.8f}.", ""]
    if todas:
        c, m, r2 = reta([[v["bytes_de_busca_na_conversa"] / 1024 for v in todas]], [v["entrada"] for v in todas])
        L += [f"Reta: tokens de entrada da volta ≈ {c[0]:.0f} + {c[1]:.0f} (± {m[1]:.0f}) por KB de busca na conversa "
              f"(R² = {r2:.2f}). Cada KB de resultado custa uns US$ {c[1] * PRECO_ENTRADA * 1000:.3f} a mais por mil "
              "voltas, em **cada** volta seguinte da tarefa.", "",
              "O custo médio da volta também inclui a saída, que é a H3: nas faixas do meio estão as respostas finais "
              "longas. Para a H2, a coluna que importa é o custo da entrada. O efeito da entrada no **tempo** está na "
              "tabela \"a regra\" da H3 (linha \"com a entrada mantida igual\").", ""]

    L += ["### H3: respostas longas deixam a chamada lenta", ""]
    nomes = ["até 50 tokens", "51 a 200", "201 a 500", "mais de 500"]
    grupos = defaultdict(list)
    for t in tarefas:
        for v in t["voltas_info"]:
            grupos[faixa(v["saida"], [50, 200, 500], nomes)].append(v)
    # A parte fixa vem da reta com todas as voltas (a tabela "a regra" abaixo). Dividir a duração inteira pelos tokens
    # inflaria as voltas curtas: numa volta de 20 tokens, quase todo o tempo é a parte fixa.
    fixa_ms = reta([[v["saida"] for v in todas]], [dur(v) for v in todas])[0][0] * 1000
    L += [tabela(["Tokens de saída da volta", "Voltas", "Saída média", "Duração p50", "Duração p90",
                  "ms por token, sem a parte fixa (p50)"],
                 [[nome, len(g), f"{media([v['saida'] for v in g]):.0f}",
                   ms(pct([v["ms"] - v["espera_ms"] for v in g], 50)),
                   ms(pct([v["ms"] - v["espera_ms"] for v in g], 90)),
                   f"{pct([(v['ms'] - v['espera_ms'] - fixa_ms) / max(v['saida'], 1) for v in g], 50):.1f}"]
                  for nome in nomes if (g := grupos[nome])]),
          "", "Fonte: spans `volta` (duração menos `volta.tempo_espera_ms`, `gen_ai.usage.output_tokens`).", "",
          f"\"Sem a parte fixa\" = (duração − {fixa_ms / 1000:.2f} s) ÷ tokens de saída. Os {fixa_ms / 1000:.2f} s são o "
          "tempo de uma chamada que não escreve nada (rede, fila, leitura da conversa), a parte fixa da reta abaixo. "
          "Sem descontá-los, as voltas curtas parecem muito mais lentas por token. Nas voltas curtas este valor oscila "
          "mais, porque a parte fixa varia uns décimos de segundo de uma volta para outra.", ""]
    linhas = []
    for nome, filtro in [("Todas", lambda t: True)] + [(f"Nível {n}", lambda t, n=n: t["nivel"] == n) for n in niveis]:
        vs = [v for t in tarefas if filtro(t) for v in t["voltas_info"]]
        c, m, r2 = reta([[v["saida"] for v in vs]], [dur(v) for v in vs])
        linhas.append([nome, len(vs), f"{c[0]:.2f} s (± {m[0]:.2f})", f"{c[1] * 1000:.1f} ms (± {m[1] * 1000:.1f})",
                       "—", f"{r2:.2f}"])
    c, m, r2 = reta([[v["saida"] for v in todas], [v["entrada"] for v in todas]], [dur(v) for v in todas])
    linhas.append(["Todas, com a entrada mantida igual", len(todas), f"{c[0]:.2f} s (± {m[0]:.2f})",
                   f"{c[1] * 1000:.1f} ms (± {m[1] * 1000:.1f})", f"{c[2] * 1000:+.2f} s (± {m[2] * 1000:.2f})",
                   f"{r2:.2f}"])
    s10, s90 = pct([v["saida"] for v in todas], 10), pct([v["saida"] for v in todas], 90)
    e10, e90 = pct([v["entrada"] for v in todas], 10), pct([v["entrada"] for v in todas], 90)
    L += ["**A regra** (reta: duração da volta ≈ parte fixa + ms por token × tokens de saída)", "",
          tabela(["Voltas usadas", "Voltas", "Parte fixa", "ms por token de saída", "Efeito de mil tokens de entrada",
                  "R²"], linhas), "",
          "A última linha põe a entrada na mesma reta: o valor por token de saída quase não muda, e a coluna \"efeito de "
          "mil tokens de entrada\" mostra quanto a entrada soma ao tempo com a saída mantida igual. Para comparar o "
          f"peso das duas: a saída das voltas vai de {s10:.0f} a {s90:.0f} tokens (p10 a p90), o que dá "
          f"{(s90 - s10) * c[1]:.1f} s de diferença; a entrada vai de {e10:.0f} a {e90:.0f} tokens, o que dá "
          f"{(e90 - e10) * c[2]:+.2f} s. O tempo da volta é decidido pela saída.", ""]

    linhas = []
    for nome, ts in [(f"Nível {n}", [t for t in tarefas if t["nivel"] == n]) for n in niveis] + [("Todas", tarefas)]:
        if not ts:
            continue
        ce, cs, te, tsai = custo_partes(ts)
        linhas.append([nome, len(ts), f"{te / len(ts):.0f}", f"{tsai / len(ts):.0f}", f"{tsai / max(te + tsai, 1):.0%}",
                       f"US$ {ce / len(ts) * 1000:.3f}", f"US$ {cs / len(ts) * 1000:.3f}",
                       f"{cs / max(ce + cs, 1e-12):.0%}"])
    L += ["**De onde vem o custo** (entrada × US$ 0,15 por milhão de tokens, metade no cache; saída × US$ 0,60)", "",
          tabela(["Tarefas", "Quantas", "Tokens de entrada por tarefa", "Tokens de saída por tarefa",
                  "Saída, em % dos tokens", "Custo da entrada (por mil tarefas)", "Custo da saída (por mil tarefas)",
                  "Saída, em % do custo"], linhas), "",
          "O token de saída custa 4 vezes o de entrada: por isso a saída pesa no custo muito mais do que no número de "
          "tokens. A entrada (H2) ganha no volume, a saída (H3) no preço.", ""]

    L += ["### H4: muitos candidatos deixam a busca lenta (checagens uma a uma)", ""]
    nomes = ["até 10 checagens", "11 a 50", "51 a 150", "mais de 150"]
    grupos = defaultdict(list)
    for t in tarefas:
        for b in t["buscas_info"]:
            grupos[faixa(b["checados"], [10, 50, 150], nomes)].append(b)
    L += [tabela(["Checagens na busca", "Buscas", "Duração p50", "Duração p90", "Máx"],
                 [[nome, len(g), ms(pct([b["ms"] for b in g], 50)), ms(pct([b["ms"] for b in g], 90)),
                   ms(max(b["ms"] for b in g))] for nome in nomes if (g := grupos[nome])]), ""]
    bs = [b for t in tarefas for b in t["buscas_info"]]
    if bs:
        c, m, r2 = reta([[b["checados"] for b in bs]], [b["ms"] for b in bs])
        L += [f"Reta: duração da busca ≈ {c[0]:.1f} ms + {c[1]:.2f} ms (± {m[1]:.2f}) por checagem (R² = {r2:.2f}, "
              f"{len(bs)} buscas).", "",
              "Fonte: spans `busca` (duração, `busca.checados`). O peso da busca no tempo da tarefa está na seção 2 "
              "(linha \"Busca (no serviço)\", coluna \"% do total\").", ""]

    L += ["### H5: 5 tarefas ao mesmo tempo esbarram no limite (429) e esperam", ""]
    def por_minuto(ts):
        duracao_min = (max(t["inicio"] + t["total_ms"] / 1000 for t in ts) - min(t["inicio"] for t in ts)) / 60
        return sum(t["tentativas"] for t in ts) / duracao_min

    L += [tabela(["Nível", "Tentativas", "Chamadas por minuto", "Respostas 429", "Tarefas que esperaram",
                  "Espera total", "Duração p50 de uma volta"],
                 [[n, sum(t["tentativas"] for t in ts), f"{por_minuto(ts):.0f}", sum(t["respostas_429"] for t in ts),
                   sum(1 for t in ts if t["espera_ms"] > 0), ms(sum(t["espera_ms"] for t in ts)),
                   ms(pct([v["ms"] for t in ts for v in t["voltas_info"]], 50))] for n, ts in por_nivel.items()]),
          "", "Fonte: span `tarefa` (`tarefa.tentativas`, `tarefa.respostas_429`, `tarefa.tempo_espera_ms`) e spans "
          "`volta`. Chamadas por minuto: tentativas do nível ÷ tempo do início da primeira tarefa ao fim da última.",
          ""]
    total_429 = sum(t["respostas_429"] for t in tarefas)
    maior = max(por_minuto(ts) for ts in por_nivel.values())
    if total_429 == 0:
        L += [f"Com o modelo pago, o limite de chamadas do provedor é alto e não foi atingido: nenhuma resposta 429, e "
              f"a espera foi 0% do tempo. Um modelo gratuito da OpenRouter aceita {LIMITE_GRATUITO} chamadas por "
              f"minuto; com as {maior:.0f} do nível mais alto, ele passaria do limite e a espera pesaria no tempo. No "
              "custo, não: uma chamada recusada com 429 não é cobrada. Não testamos com um modelo gratuito porque o uso "
              "real é com modelo pago.", ""]
    else:
        L += [f"{total_429} respostas 429: a espera está na coluna \"Espera total\" e no span `tarefa` "
              "(`tarefa.tempo_espera_ms`). Uma chamada recusada não é cobrada: o 429 pesa no tempo, não no custo.", ""]
    L += [
          "Cuidado: os níveis rodam um depois do outro (" + "; ".join(
              f"nível {n}: {time.strftime('%H:%M', time.gmtime(min(t['inicio'] for t in ts)))} a "
              f"{time.strftime('%H:%M', time.gmtime(max(t['inicio'] for t in ts)))} UTC" for n, ts in por_nivel.items())
          + "), então uma diferença entre eles pode ser o provedor mudando no tempo (H6). A tabela da H3 por nível "
          "mostra a velocidade por token de cada um.", ""]

    L += ["### H6: a velocidade do provedor muda com o tempo, e a mesma carga leva tempos diferentes", ""]
    if repeticao:
        r1, r2 = repeticao
        nomes_r = (r1["rodada"], r2["rodada"])

        def hora(ts):
            return time.strftime("%H:%M", time.gmtime(min(t["inicio"] for t in ts)))

        def regra(ts):
            vs = [v for t in ts for v in t["voltas_info"]]
            c, _, _ = reta([[v["saida"] for v in vs]], [v["ms"] for v in vs])
            return c

        linhas = []
        for n in sorted({t["nivel"] for t in r1["tarefas"]} & {t["nivel"] for t in r2["tarefas"]}):
            a = [t for t in r1["tarefas"] if t["nivel"] == n]
            b = [t for t in r2["tarefas"] if t["nivel"] == n]
            ra, rb = regra(a), regra(b)
            curtas = [[v["ms"] for t in ts for v in t["voltas_info"] if v["saida"] <= 50] for ts in (a, b)]
            medidas = [
                ("Começou às (UTC)", hora(a), hora(b), None, None),
                ("Tarefa, p50", ms(pct([t["total_ms"] for t in a], 50)), ms(pct([t["total_ms"] for t in b], 50)),
                 pct([t["total_ms"] for t in a], 50), pct([t["total_ms"] for t in b], 50)),
                ("Tarefa, p90", ms(pct([t["total_ms"] for t in a], 90)), ms(pct([t["total_ms"] for t in b], 90)),
                 pct([t["total_ms"] for t in a], 90), pct([t["total_ms"] for t in b], 90)),
                ("Tarefa, média", ms(media([t["total_ms"] for t in a])), ms(media([t["total_ms"] for t in b])),
                 media([t["total_ms"] for t in a]), media([t["total_ms"] for t in b])),
                ("Tokens de saída por tarefa", f"{media([t['tokens_saida'] for t in a]):.0f}",
                 f"{media([t['tokens_saida'] for t in b]):.0f}", media([t["tokens_saida"] for t in a]),
                 media([t["tokens_saida"] for t in b])),
                ("Volta curta (até 50 tokens), p50", ms(pct(curtas[0], 50)), ms(pct(curtas[1], 50)),
                 pct(curtas[0], 50), pct(curtas[1], 50)),
                ("Parte fixa de cada volta (regra da H3)", ms(ra[0]), ms(rb[0]), ra[0], rb[0]),
                ("ms por token de saída (regra da H3)", f"{ra[1]:.1f}", f"{rb[1]:.1f}", ra[1], rb[1]),
            ]
            for nome, ta, tb, va, vb in medidas:
                linhas.append([n, nome, ta, tb, f"{(vb - va) / va:+.0%}" if va else ""])
        provedores = sorted({v["provedor"] for r in repeticao for t in r["tarefas"] for v in t["voltas_info"]})
        L += [f"A mesma carga rodou duas vezes, sem mudar nada: `{nomes_r[0]}` e `{nomes_r[1]}` (mesmas perguntas, "
              "mesmos usuários, mesmo código e mesmo modelo). A diferença entre as duas vem do que não controlamos: a "
              "velocidade do provedor e o modelo escrever um pouco mais ou menos (a mesma pergunta não gera a mesma "
              "resposta duas vezes). Ela é a margem de erro de qualquer comparação entre rodadas.", "",
              tabela(["Nível", "Medida", nomes_r[0], nomes_r[1], "Variação"], linhas), "",
              f"Fonte: spans `tarefa` e `volta` de `{nomes_r[0]}` e `{nomes_r[1]}`. Quem atendeu as voltas "
              f"(`volta.provedor`): {', '.join(provedores)}. Onde a saída quase não mudou (nível 5), a diferença de "
              "tempo é a velocidade do provedor naquele momento: o ms por token caiu. Volta curta: a chamada em que o modelo quase "
              "não escreve, então o tempo dela é quase só a parte fixa (rede, fila e leitura).", ""]
    else:
        L += ["Para testar, rode a mesma carga duas vezes sem mudar nada, com os nomes `antes` e `antes2`, e "
              "gere esta análise de novo: a diferença entre as duas é a variação do provedor.", ""]

    # 5. Piores casos
    L += ["## 5. Piores casos (abra o trace_id no Grafana: Explore → Tempo → TraceQL/busca por ID)", ""]
    for titulo, chave in (("Mais lentas", "total_ms"), ("Mais caras", "custo")):
        piores = sorted(tarefas, key=lambda t: t[chave], reverse=True)[:5]
        L += [f"**{titulo}**", "",
              tabela(["trace_id", "Nível", "Categoria", "Duração", "Modelo", "Busca", "Voltas", "Buscas",
                      "Tokens entrada", "Custo"],
                     [[f"`{t['trace_id']}`", t["nivel"], t["categoria"], ms(t["total_ms"]), ms(t["modelo_ms"]),
                       ms(t["ferramenta_ms"]), t["voltas"], t["buscas"], t["tokens_entrada"], usd(t["custo"])]
                      for t in piores]), ""]
    if falhas:
        L += ["**Falhas**", "",
              tabela(["trace_id", "Nível", "Categoria", "Tipo", "Duração", "Voltas"],
                     [[f"`{t['trace_id']}`", t["nivel"], t["categoria"], t["tipo_falha"], ms(t["total_ms"]),
                       t["voltas"]] for t in falhas]), ""]

    # 6. Comparação antes/depois
    if base:
        L += [f"## 6. Comparação com `{base['rodada']}` (mesmas perguntas, mesmos usuários, mesmos níveis)", ""]
        linhas = []
        for n in niveis:
            a = [t for t in base["tarefas"] if t["nivel"] == n]
            d = por_nivel[n]
            if not a:
                continue
            for nome, f in (("Duração p50", lambda ts: pct([t["total_ms"] for t in ts], 50)),
                            ("Duração p90", lambda ts: pct([t["total_ms"] for t in ts], 90)),
                            ("Busca p50", lambda ts: pct([b["ms"] for t in ts for b in t["buscas_info"]], 50)),
                            ("Busca p90", lambda ts: pct([b["ms"] for t in ts for b in t["buscas_info"]], 90)),
                            ("Modelo p50", lambda ts: pct([t["modelo_ms"] for t in ts], 50))):
                va, vd = f(a), f(d)
                linhas.append([n, nome, ms(va), ms(vd), f"{(vd - va) / va:+.0%}" if va else "-"])
            ca, cd = media([t["custo"] for t in a]), media([t["custo"] for t in d])
            linhas.append([n, "Custo médio", usd(ca), usd(cd), f"{(cd - ca) / ca:+.0%}" if ca else "-"])
            pa, pd = custo_partes(a), custo_partes(d)
            for nome, i in (("Custo da entrada (por tarefa)", 0), ("Custo da saída (por tarefa)", 1)):
                va, vd = pa[i] / len(a), pd[i] / len(d)
                linhas.append([n, nome, usd(va), usd(vd), f"{(vd - va) / va:+.0%}" if va else "-"])
            for nome, chave in (("Tokens de saída médios", "tokens_saida"),
                                ("Tamanho médio da resposta (caracteres)", "resposta_caracteres")):
                va, vd = media([t[chave] for t in a]), media([t[chave] for t in d])
                linhas.append([n, nome, f"{va:.0f}", f"{vd:.0f}", f"{(vd - va) / va:+.0%}" if va else "-"])
            cta = sum(t["resposta_cortada"] for t in a) / len(a)
            ctd = sum(t["resposta_cortada"] for t in d) / len(d)
            linhas.append([n, "Respostas cortadas pelo teto", f"{cta:.0%}", f"{ctd:.0%}", f"{(ctd - cta) * 100:+.0f} p.p."])
            oka = sum(t["resultado"] == "ok" for t in a) / len(a)
            okd = sum(t["resultado"] == "ok" for t in d) / len(d)
            linhas.append([n, "Taxa de sucesso", f"{oka:.0%}", f"{okd:.0%}", f"{(okd - oka) * 100:+.0f} p.p."])
        L += [tabela(["Nível", "Medida", base["rodada"], rodada, "Variação"], linhas), "",
              "Fonte: span `tarefa` de cada rodada (duração, `tarefa.custo_total`, `tarefa.tokens_saida_total`, "
              "`resposta.caracteres`, `resposta.cortada`) e spans `volta` e `busca`.", ""]
        linhas = []
        for cat in dict.fromkeys(t["categoria"] for t in tarefas):
            a = [t for t in base["tarefas"] if t["categoria"] == cat]
            d = [t for t in tarefas if t["categoria"] == cat]
            if not a or not d:
                continue
            pa, pd = pct([t["total_ms"] for t in a], 50), pct([t["total_ms"] for t in d], 50)
            ma, md = media([t["total_ms"] for t in a]), media([t["total_ms"] for t in d])
            ca, cd = media([t["custo"] for t in a]), media([t["custo"] for t in d])
            sa, sd = media([t["tokens_saida"] for t in a]), media([t["tokens_saida"] for t in d])
            linhas.append([cat, ms(pa), ms(pd), f"{(pd - pa) / pa:+.0%}", ms(ma), ms(md), f"{(md - ma) / ma:+.0%}",
                           usd(ca), usd(cd), f"{(cd - ca) / ca:+.0%}", f"{sa:.0f} → {sd:.0f} ({(sd - sa) / sa:+.0%})",
                           f"{sum(t['resposta_cortada'] for t in d)}/{len(d)}"])
        L += ["**Por categoria (os dois níveis juntos)**", "",
              tabela(["Categoria", f"p50 {base['rodada']}", f"p50 {rodada}", "Variação", f"Média {base['rodada']}",
                      f"Média {rodada}", "Variação", f"Custo {base['rodada']}", f"Custo {rodada}", "Variação",
                      "Tokens de saída", "Cortadas"], linhas), "",
              "Com 20 tarefas por categoria, o p50 de uma categoria é instável; a média e os tokens de saída mostram "
              "melhor o que mudou.", ""]
    # 7. Custo da própria telemetria
    L += ["## 7. Custo da própria telemetria", "",
          "Quanto cada tarefa gera de traces. Os spans do OpenFGA são internos dele (uns 30 por checagem) e não entram "
          "em nenhuma tabela desta análise: o nosso span `checagem` já guarda a decisão e o tempo de cada uma.", ""]
    servicos = sorted({sv for t in tarefas for sv in t["spans_por_servico"]})
    total = sum(sum(t["spans_por_servico"].values()) for t in tarefas) or 1
    linhas = [[sv, f"{media([t['spans_por_servico'].get(sv, 0) for t in tarefas]):.0f}",
               f"{sum(t['spans_por_servico'].get(sv, 0) for t in tarefas) / total:.0%}"] for sv in servicos]
    linhas.append(["**Total**", f"{media([sum(t['spans_por_servico'].values()) for t in tarefas]):.0f}", "100%"])
    L += [tabela(["Serviço", "Spans por tarefa (média)", "% dos spans"], linhas), "",
          f"Tamanho do trace comprimido (gzip): {media([t['trace_kb'] for t in tarefas]):.0f} KB por tarefa, em média "
          f"(máximo {max(t['trace_kb'] for t in tarefas):.0f} KB).", "",
          "Fonte: os traces de `resultados/" + rodada + "-traces.json.gz`, contando os spans pelo `service.name` do "
          "recurso e comprimindo cada trace sozinho.", ""]
    return "\n".join(L)


def carregar(rodada):
    with open(f"{PASTA}/{rodada}.jsonl", encoding="utf-8") as f:
        registros = [json.loads(linha) for linha in f if linha.strip()]
    traces = baixar_traces(registros, rodada)
    tarefas, sem_trace = [], 0
    for r in registros:
        if r.get("trace_id") in traces:
            tarefas.append(resumir(r, traces[r["trace_id"]]))
        else:
            sem_trace += 1
    if sem_trace:
        print(f"Atenção: {sem_trace} tarefas sem trace (falha antes do agente ou trace não encontrado)")
    return {"rodada": rodada, "tarefas": tarefas}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--rodada", required=True)
    p.add_argument("--comparar", help="rodada de referência (o 'antes')")
    args = p.parse_args()
    atual = carregar(args.rodada)
    base = carregar(args.comparar) if args.comparar else None
    # H6: a mesma carga rodada duas vezes (antes e antes2), se as duas existirem.
    repeticao = None
    if all(os.path.exists(f"{PASTA}/{r}.jsonl") for r in REPETICAO):
        ja = {d["rodada"]: d for d in (atual, base) if d}
        repeticao = tuple(ja.get(r) or carregar(r) for r in REPETICAO)
    texto = relatorio(atual["tarefas"], args.rodada, base, repeticao)
    with open(f"{PASTA}/{args.rodada}-analise.md", "w", encoding="utf-8") as f:
        f.write(texto + "\n")
    print(texto)
