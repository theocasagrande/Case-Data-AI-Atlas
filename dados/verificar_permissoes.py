"""Teste de permissão: nenhum usuário pode receber um registro privado de outro time.

Para cada um dos 50 usuários, faz buscas amplas na API de busca e confere cada registro devolvido contra a verdade
gravada no Postgres (time_dono e publico). Também confere que cada usuário vê registros privados do próprio time:
um sistema que negasse tudo passaria no primeiro teste, mas não neste.

Uso: docker compose run --rm dados python verificar_permissoes.py
"""

import os
import sys

import httpx
import psycopg

BUSCAS = [{}, {"tipo": "negocio"}, {"etapa": "negociacao"}, {"cidade": "São Paulo"}, {"texto": "Acme"}]

with psycopg.connect(os.environ["DATABASE_URL"]) as conexao:
    usuarios = conexao.execute("SELECT id, time_id FROM usuarios ORDER BY id").fetchall()
    verdade = {i: (dono, publico) for i, dono, publico in conexao.execute("SELECT id, time_dono, publico FROM registros")}

http = httpx.Client(base_url=os.environ["BUSCA_URL"], timeout=60)
violacoes, buscas, devolvidos, usuarios_sem_privados = 0, 0, 0, []

for usuario, time_do_usuario in usuarios:
    viu_privado_do_time = False
    for filtros in BUSCAS:
        resposta = http.post("/buscar", json={"usuario": usuario, "limite": 50, **filtros})
        resposta.raise_for_status()
        buscas += 1
        for registro in resposta.json()["registros"]:
            devolvidos += 1
            dono, publico = verdade[registro["id"]]
            if not publico and dono != time_do_usuario:
                violacoes += 1
                print(f"VIOLAÇÃO: {usuario} ({time_do_usuario}) recebeu o registro {registro['id']} do time {dono}")
            if not publico and dono == time_do_usuario:
                viu_privado_do_time = True
    if not viu_privado_do_time:
        usuarios_sem_privados.append(usuario)

print(f"{len(usuarios)} usuários, {buscas} buscas, {devolvidos} registros devolvidos conferidos")
print(f"Violações (registro privado de outro time): {violacoes}")
print(f"Usuários que não viram nenhum registro privado do próprio time: {len(usuarios_sem_privados)}")
sys.exit(1 if violacoes or usuarios_sem_privados else 0)
