"""O banco de perguntas da carga: 8 categorias, cada uma pensada para provocar uma hipótese.

As perguntas são montadas a partir de modelos com cidades, etapas e setores diferentes, para o modelo não receber
sempre o mesmo texto. A lista é sempre a mesma, na mesma ordem (sem aleatório): o "antes" e o "depois" de uma
melhoria rodam exatamente as mesmas perguntas, com os mesmos usuários.
"""

CIDADES = ["São Paulo", "Rio de Janeiro", "Belo Horizonte", "Curitiba", "Porto Alegre", "Recife", "Salvador", "Brasília"]
ETAPAS = ["prospecção", "qualificação", "proposta", "negociação"]
SETORES = ["Tecnologia", "Logística", "Alimentos", "Engenharia", "Saúde", "Varejo", "Energia", "Educação"]
EMPRESAS_INEXISTENTES = ["Zeta Mineração", "Ômega Têxtil", "Vértice Naval", "Aurora Seguros", "Atlas Agro",
                         "Brisa Cosméticos", "Cume Papel", "Duna Química", "Eixo Ferroviário", "Farol Mídia"]

# categoria: (hipótese que ela provoca, função que gera a pergunta número i)
CATEGORIAS = {
    # Linha de base: uma busca estreita, resultado pequeno, resposta curta.
    "direta": ("base", lambda i: f"Quais negócios em {ETAPAS[i % 4]} temos em {CIDADES[i % 8]}?"),
    # H2: o modelo tende a pedir muitos registros; o resultado grande volta inteiro na volta seguinte.
    "ampla": ("H2", lambda i: f"Liste todos os negócios em {ETAPAS[i % 4]}, com a empresa e o valor de cada um."
              if i % 2 == 0 else f"Me mostre todos os contatos que temos em {CIDADES[i % 8]}, com o cargo de cada um."),
    # H1: exige várias buscas (uma por cidade), logo mais voltas.
    "comparativa": ("H1", lambda i: f"Compare o valor total dos negócios em {ETAPAS[i % 4]} entre "
                    f"{CIDADES[i % 8]}, {CIDADES[(i + 3) % 8]} e {CIDADES[(i + 5) % 8]}. Qual cidade está na frente?"),
    # H3: pede uma resposta longa, logo muitos tokens de saída.
    "relatorio": ("H3", lambda i: f"Escreva um relatório detalhado sobre os negócios em {ETAPAS[i % 4]} em "
                  f"{CIDADES[i % 8]}: para cada negócio, uma análise e uma recomendação de próximo passo, "
                  "e no fim um resumo com riscos e prioridades."),
    # H4: busca por texto num setor inteiro: muitos candidatos de todos os times, muitas checagens.
    "texto": ("H4", lambda i: f"O que temos no CRM sobre empresas do setor de {SETORES[i % 8]}?"),
    # Falha "suave": a busca volta vazia; o modelo pode tentar de novo com outros filtros (buscas repetidas).
    "sem_resultado": ("H1", lambda i: f"Qual é a situação dos negócios com a empresa {EMPRESAS_INEXISTENTES[i % 10]}?"),
    # H1, de verdade: a 2ª busca depende do resultado da 1ª (o nome da empresa), então o modelo não consegue pedir
    # as duas de uma vez. Esperado: 3 voltas.
    "encadeada": ("H1", lambda i: f"Qual empresa tem o negócio de maior valor em {ETAPAS[i % 4]} em {CIDADES[i % 8]}? "
                  "Depois, liste os contatos que temos dessa empresa."),
    # H1, mais longa: cada passo depende do anterior. Esperado: 4 voltas.
    "encadeada_longa": ("H1", lambda i: f"Ache o negócio de maior valor em {ETAPAS[i % 4]} em {CIDADES[i % 8]}. "
                        "Depois, veja que outros negócios temos com a mesma empresa. Por fim, pegue a cidade do mais "
                        "recente desses outros negócios e liste os contatos que temos nessa cidade."),
}


def montar(por_categoria: int) -> list[dict]:
    """A lista de tarefas, intercalando as categorias. O usuário roda pelos 50, cobrindo os 5 times."""
    tarefas = []
    for i in range(por_categoria):
        for categoria, (hipotese, gerar) in CATEGORIAS.items():
            n = len(tarefas)
            tarefas.append({
                "ordem": n,
                "categoria": categoria,
                "hipotese": hipotese,
                "pergunta_id": f"{categoria}-{i}",
                "pergunta": gerar(i),
                # Passo 7 é primo com 50: os 50 usuários aparecem antes de qualquer um repetir.
                "usuario": f"u{(n * 7) % 50 + 1:02d}",
            })
    return tarefas
