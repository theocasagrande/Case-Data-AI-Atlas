"""Gera os dados sintéticos do CRM e grava no Postgres (os registros) e no OpenFGA (as permissões).

5 times de tamanhos diferentes, 50 usuários e 5.000 registros, dos quais 750 são públicos.
A semente aleatória é fixa: toda execução gera exatamente os mesmos dados. Isso é o que permite comparar uma
medição de "antes" com uma de "depois" nas mesmas condições.
"""

import json
import os
import random
import time
from datetime import datetime, timedelta, timezone

import httpx
import psycopg

SEMENTE = 42
TOTAL_PUBLICOS = 750

# (id, nome, número de usuários, número de registros privados). Tamanhos diferentes de propósito:
# um usuário de um time pequeno vê uma fração menor do CRM, e isso deve aparecer na telemetria.
TIMES = [
    ("vendas_sp", "Vendas SP", 16, 1400),
    ("vendas_rj", "Vendas RJ", 12, 1100),
    ("enterprise", "Enterprise", 10, 900),
    ("parcerias", "Parcerias", 7, 550),
    ("inbound", "Inbound", 5, 300),
]

ETAPAS = ["prospeccao", "qualificacao", "proposta", "negociacao", "fechado_ganho", "fechado_perdido"]
CIDADES = ["São Paulo", "Rio de Janeiro", "Belo Horizonte", "Curitiba", "Porto Alegre", "Recife", "Salvador", "Brasília"]
PRODUTOS = ["Licença anual", "Implantação", "Suporte premium", "Consultoria", "Treinamento", "Integração"]
CARGOS = ["Diretora de compras", "Gerente de TI", "CFO", "Analista de operações", "Head de vendas", "COO"]
PREFIXOS = ["Acme", "Boreal", "Cobalto", "Delta", "Estrela", "Fênix", "Granito", "Horizonte", "Ipê", "Jacarandá",
            "Kappa", "Lumen", "Maré", "Norte", "Órbita", "Prisma", "Quartzo", "Rio Claro", "Safira", "Trilha"]
SETORES = ["Tecnologia", "Logística", "Alimentos", "Engenharia", "Saúde", "Varejo", "Energia", "Educação"]
NOMES = ["Ana", "Bruno", "Carla", "Diego", "Elisa", "Fábio", "Gabriela", "Henrique", "Isabela", "João", "Larissa",
         "Marcos", "Natália", "Otávio", "Paula", "Rafael", "Sofia", "Tiago", "Vanessa", "Wagner"]
SOBRENOMES = ["Almeida", "Barbosa", "Costa", "Dias", "Esteves", "Ferreira", "Gomes", "Lima", "Moraes", "Nunes",
              "Oliveira", "Pereira", "Rocha", "Santos", "Teixeira", "Vieira"]


def gerar():
    """Monta times, usuários e registros na memória. Mesma semente, mesmos dados."""
    rnd = random.Random(SEMENTE)
    empresas = [f"{p} {s}" for p in PREFIXOS for s in SETORES]
    agora = datetime(2026, 12, 1, tzinfo=timezone.utc)

    usuarios = []  # (id, nome, time)
    for time_id, _, n_usuarios, _ in TIMES:
        for _ in range(n_usuarios):
            usuarios.append((f"u{len(usuarios) + 1:02d}", f"{rnd.choice(NOMES)} {rnd.choice(SOBRENOMES)}", time_id))

    donos = [t[0] for t in TIMES for _ in range(t[3])] + [None] * TOTAL_PUBLICOS  # None = público
    rnd.shuffle(donos)

    registros = []
    for numero, dono in enumerate(donos, start=1):
        empresa = rnd.choice(empresas)
        tipo = rnd.choices(["empresa", "contato", "negocio"], weights=[25, 35, 40])[0]
        etapa = valor = None
        if tipo == "empresa":
            titulo = f"Empresa {empresa}"
        elif tipo == "contato":
            titulo = f"{rnd.choice(NOMES)} {rnd.choice(SOBRENOMES)}, {rnd.choice(CARGOS)}"
        else:
            titulo = f"{rnd.choice(PRODUTOS)} para {empresa}"
            etapa = rnd.choice(ETAPAS)
            valor = rnd.randrange(5_000, 900_000, 500)
        do_time = [u for u in usuarios if u[2] == dono] if dono else usuarios
        registros.append({
            "id": numero, "tipo": tipo, "titulo": titulo, "empresa": empresa, "etapa": etapa, "valor": valor,
            "cidade": rnd.choice(CIDADES), "responsavel": rnd.choice(do_time)[0],
            "time_dono": dono, "publico": dono is None,
            "atualizado_em": agora - timedelta(minutes=rnd.randrange(0, 365 * 24 * 60)),
        })
    return usuarios, registros


def gravar_postgres(usuarios, registros):
    """Recria as tabelas do zero e grava tudo. Rodar duas vezes dá o mesmo resultado."""
    for tentativa in range(30):
        try:
            conexao = psycopg.connect(os.environ["DATABASE_URL"])
            break
        except psycopg.OperationalError:
            print("Postgres ainda não aceita conexões; tentando de novo em 2 s")
            time.sleep(2)
    else:
        raise SystemExit("Postgres não respondeu")

    with conexao, conexao.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS registros, usuarios, times")
        cur.execute("CREATE TABLE times (id TEXT PRIMARY KEY, nome TEXT NOT NULL)")
        cur.execute("CREATE TABLE usuarios (id TEXT PRIMARY KEY, nome TEXT NOT NULL, time_id TEXT NOT NULL REFERENCES times)")
        # time_dono e publico ficam no banco só como referência para os testes. A busca NÃO usa essas colunas para
        # decidir permissão: quem decide é o OpenFGA.
        cur.execute("""
            CREATE TABLE registros (
                id INTEGER PRIMARY KEY, tipo TEXT NOT NULL, titulo TEXT NOT NULL, empresa TEXT NOT NULL,
                etapa TEXT, valor BIGINT, cidade TEXT NOT NULL, responsavel TEXT NOT NULL REFERENCES usuarios,
                time_dono TEXT REFERENCES times, publico BOOLEAN NOT NULL, atualizado_em TIMESTAMPTZ NOT NULL)""")
        cur.executemany("INSERT INTO times VALUES (%s, %s)", [(t[0], t[1]) for t in TIMES])
        cur.executemany("INSERT INTO usuarios VALUES (%s, %s, %s)", usuarios)
        cur.executemany(
            "INSERT INTO registros VALUES (%(id)s, %(tipo)s, %(titulo)s, %(empresa)s, %(etapa)s, %(valor)s, "
            "%(cidade)s, %(responsavel)s, %(time_dono)s, %(publico)s, %(atualizado_em)s)", registros)
    print(f"Postgres: {len(TIMES)} times, {len(usuarios)} usuários, {len(registros)} registros")


def gravar_openfga(usuarios, registros):
    """Cria a store "crm", carrega o modelo de autorização e grava as tuplas (os fatos de permissão)."""
    url = os.environ["OPENFGA_URL"]
    http = httpx.Client(base_url=url, timeout=10)
    for tentativa in range(30):
        try:
            if http.get("/healthz").status_code == 200:
                break
        except httpx.HTTPError:
            pass
        print("OpenFGA ainda não respondeu; tentando de novo em 2 s")
        time.sleep(2)
    else:
        raise SystemExit("OpenFGA não respondeu")

    # Apaga stores "crm" antigas, para rodar de novo sem duplicar.
    for store in http.get("/stores").json().get("stores", []):
        if store["name"] == "crm":
            http.delete(f"/stores/{store['id']}").raise_for_status()

    store_id = http.post("/stores", json={"name": "crm"}).json()["id"]
    with open("/autorizacao/modelo.json", encoding="utf-8") as arquivo:
        modelo = json.load(arquivo)
    modelo_id = http.post(f"/stores/{store_id}/authorization-models", json=modelo).json()["authorization_model_id"]

    tuplas = [{"user": f"usuario:{u[0]}", "relation": "membro", "object": f"time:{u[2]}"} for u in usuarios]
    for r in registros:
        if r["publico"]:
            tuplas.append({"user": "usuario:*", "relation": "leitor", "object": f"registro:{r['id']}"})
        else:
            tuplas.append({"user": f"time:{r['time_dono']}", "relation": "time_dono", "object": f"registro:{r['id']}"})

    # O OpenFGA aceita até 100 tuplas por escrita.
    for inicio in range(0, len(tuplas), 100):
        lote = {"writes": {"tuple_keys": tuplas[inicio:inicio + 100]}, "authorization_model_id": modelo_id}
        http.post(f"/stores/{store_id}/write", json=lote).raise_for_status()
    print(f"OpenFGA: store {store_id}, modelo {modelo_id}, {len(tuplas)} tuplas")


if __name__ == "__main__":
    usuarios, registros = gerar()
    gravar_postgres(usuarios, registros)
    gravar_openfga(usuarios, registros)
    print("Dados prontos.")
