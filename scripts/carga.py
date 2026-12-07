"""Script de carga: roda a mesma lista de tarefas em cada nível de concorrência e anota o trace_id de cada uma.

Nível N = N tarefas em andamento ao mesmo tempo (quando uma termina, a próxima começa). Nível 1 = uma por vez.

Uso (de dentro da pasta do repositório):
    docker compose run --rm scripts carga.py --rodada antes --niveis 1,5 --por-categoria 10

Saída: resultados/<rodada>.jsonl, uma linha por tarefa. A análise (analisar.py) lê esse arquivo e busca os traces.
O texto da pergunta e o da resposta NÃO são gravados: só a categoria e os tamanhos (mesma regra da telemetria).
"""

import argparse
import asyncio
import json
import os
import time
from datetime import datetime, timezone

import httpx

from perguntas import montar

AGENTE = os.environ.get("AGENTE_URL", "http://localhost:8082")
AQUECIMENTO = 3  # tarefas antes de medir: as primeiras pagam conexões novas e não representam o regime normal


async def uma_tarefa(http, tarefa, rodada, nivel):
    corpo = {"usuario": tarefa["usuario"], "pergunta": tarefa["pergunta"], "categoria": tarefa["categoria"],
             "rodada": rodada, "nivel": nivel}
    inicio = time.perf_counter()
    registro = {"rodada": rodada, "nivel": nivel, **{k: tarefa[k] for k in ("ordem", "categoria", "hipotese",
                                                                            "pergunta_id", "usuario")},
                "inicio": datetime.now(timezone.utc).isoformat()}
    try:
        r = await http.post(f"{AGENTE}/tarefa", json=corpo)
        registro["http_status"] = r.status_code
        if r.status_code == 200:
            d = r.json()
            registro.update({k: d[k] for k in ("trace_id", "resultado", "tipo_falha", "voltas", "buscas",
                                               "tokens_entrada", "tokens_saida", "custo", "respostas_429")})
            registro["resposta_caracteres"] = len(d["resposta"] or "")
        else:
            registro.update({"resultado": "falha", "tipo_falha": f"http_{r.status_code}"})
    except httpx.HTTPError as erro:
        registro.update({"http_status": None, "resultado": "falha", "tipo_falha": type(erro).__name__})
    registro["duracao_cliente_s"] = round(time.perf_counter() - inicio, 3)
    return registro


async def rodar_nivel(http, tarefas, rodada, nivel, saida):
    fila = asyncio.Queue()
    for t in tarefas:
        fila.put_nowait(t)
    feitos = 0

    async def trabalhador():
        nonlocal feitos
        while not fila.empty():
            tarefa = fila.get_nowait()
            registro = await uma_tarefa(http, tarefa, rodada, nivel)
            saida.write(json.dumps(registro, ensure_ascii=False) + "\n")
            saida.flush()
            feitos += 1
            print(f"  nível {nivel}: {feitos}/{len(tarefas)}  {registro['categoria']:<13} {registro['resultado']:<5} "
                  f"{registro['duracao_cliente_s']:>6.1f} s  {registro.get('trace_id', '-')}", flush=True)

    inicio = time.perf_counter()
    await asyncio.gather(*(trabalhador() for _ in range(nivel)))
    return time.perf_counter() - inicio


async def principal(args):
    tarefas = montar(args.por_categoria)
    niveis = [int(n) for n in args.niveis.split(",")]
    caminho = f"/resultados/{args.rodada}.jsonl" if os.path.isdir("/resultados") else f"resultados/{args.rodada}.jsonl"
    print(f"{len(tarefas)} tarefas por nível, níveis {niveis}, saída {caminho}")

    async with httpx.AsyncClient(timeout=300) as http:
        print(f"Aquecimento: {AQUECIMENTO} tarefas (não entram no arquivo)")
        for t in tarefas[:AQUECIMENTO]:
            await uma_tarefa(http, t, f"{args.rodada}-aquecimento", 1)
        with open(caminho, "w", encoding="utf-8") as saida:
            for nivel in niveis:
                print(f"Nível {nivel}:")
                segundos = await rodar_nivel(http, tarefas, args.rodada, nivel, saida)
                print(f"Nível {nivel} terminou em {segundos:.0f} s ({len(tarefas) / segundos * 60:.1f} tarefas/min)")
                if nivel != niveis[-1]:
                    await asyncio.sleep(args.pausa)  # deixa o limite por minuto da OpenRouter "esvaziar"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--rodada", required=True, help="nome da rodada, ex.: antes, depois")
    p.add_argument("--niveis", default="1,5", help="níveis de concorrência separados por vírgula (padrão 1,5)")
    p.add_argument("--por-categoria", type=int, default=10, help="tarefas por categoria (padrão 10, total 80)")
    p.add_argument("--pausa", type=int, default=60, help="segundos de pausa entre níveis (padrão 60)")
    asyncio.run(principal(p.parse_args()))
