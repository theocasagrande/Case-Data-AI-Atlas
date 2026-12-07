//! O agente: recebe uma pergunta e o usuário, e repete "chamar o modelo → executar as buscas que ele pediu" até o
//! modelo responder em texto ou até o limite de voltas.
//!
//! Um trace por tarefa. A árvore de spans:
//!   tarefa                  a pergunta inteira, do pedido à resposta (span raiz)
//!   ├─ volta                uma chamada ao modelo
//!   │  └─ tentativa         um pedido HTTP à OpenRouter (mais de um se houver 429, 5xx ou timeout)
//!   └─ ferramenta           uma busca pedida pelo modelo
//!      └─ busca             (no serviço de busca) → consulta_banco + checagem → spans do OpenFGA
//!
//! Privacidade (o que a telemetria guarda e o que não guarda):
//! - a pergunta e a resposta: só o tamanho (caracteres) e a categoria, nunca o texto;
//! - o usuário: o time e um pseudônimo (hash com sal), nunca o id;
//! - os argumentos da busca: só os nomes dos filtros (no serviço de busca), nunca os valores.

mod ferramenta;
mod metricas;
mod modelo;

use std::collections::{HashMap, HashSet};
use std::env;
use std::sync::Arc;
use std::time::Instant;

use axum::extract::State;
use axum::http::StatusCode;
use axum::routing::{get, post};
use axum::{Json, Router};
use opentelemetry::KeyValue;
use opentelemetry::trace::TraceContextExt;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use sqlx::Row;
use tracing::field::Empty;
use tracing::{Instrument, info, info_span, warn};
use tracing_opentelemetry::OpenTelemetrySpanExt;

use crate::metricas::metricas;

const INSTRUCOES: &str = "Você é um assistente de vendas que responde perguntas sobre o CRM da empresa. \
Use a ferramenta buscar_registros para consultar os dados e nunca invente registros. \
Valores estão em reais. Responda em português, de forma objetiva.";

/// A melhoria do case: pedir respostas curtas. Os dados do "antes" mostraram que escrever a resposta é o que domina o
/// tempo (98% da tarefa é o modelo, e cada token de saída custa uns 15 ms). Ligada por RESPOSTAS_ENXUTAS=1.
const INSTRUCOES_ENXUTAS: &str = " Seja breve: responda em no máximo 120 palavras, só com o que foi perguntado. Em listas, mostre no máximo 5 itens (os mais relevantes) e diga quantos existem no total. Mesmo que peçam um relatório detalhado, entregue um resumo curto com os pontos principais.";

/// O pedido de uma tarefa. `categoria`, `rodada` e `nivel` vêm do script de carga, para separar os números depois.
#[derive(Deserialize)]
struct PedidoTarefa {
    usuario: String,
    pergunta: String,
    categoria: Option<String>,
    rodada: Option<String>,
    nivel: Option<i64>,
}

/// A resposta. Os números aqui são um resumo para conferência; a fonte da análise são os traces.
#[derive(Serialize)]
struct RespostaTarefa {
    trace_id: String,
    resultado: &'static str,
    tipo_falha: Option<&'static str>,
    resposta: Option<String>,
    voltas: u32,
    buscas: u32,
    tokens_entrada: u64,
    tokens_saida: u64,
    custo: f64,
    respostas_429: u64,
}

struct App {
    modelo: modelo::Cliente,
    busca: ferramenta::Busca,
    ferramentas: Value,
    /// usuário → time, lido do banco ao subir.
    times: HashMap<String, String>,
    sal: String,
    max_voltas: u32,
    /// As instruções do modelo: as normais, ou as normais + as enxutas (a melhoria).
    instrucoes: String,
    respostas_enxutas: bool,
}

#[tokio::main]
async fn main() {
    let _telemetria = telemetria::iniciar("agente");

    let banco = sqlx::postgres::PgPoolOptions::new()
        .max_connections(1)
        .connect(&env::var("DATABASE_URL").expect("DATABASE_URL"))
        .await
        .expect("conectar ao Postgres");
    let times: HashMap<String, String> = sqlx::query("SELECT id, time_id FROM usuarios")
        .fetch_all(&banco)
        .await
        .expect("ler usuários")
        .iter()
        .map(|l| (l.get("id"), l.get("time_id")))
        .collect();
    banco.close().await;

    let enxutas = env::var("RESPOSTAS_ENXUTAS").is_ok_and(|v| v == "1");
    let app = Arc::new(App {
        modelo: modelo::Cliente::novo(),
        busca: ferramenta::Busca::nova(),
        ferramentas: ferramenta::definicoes(),
        times,
        sal: env::var("SAL_PSEUDONIMO").unwrap_or_else(|_| "troque-este-sal".into()),
        max_voltas: env::var("MAX_VOLTAS").ok().and_then(|v| v.parse().ok()).unwrap_or(6),
        instrucoes: if enxutas { format!("{INSTRUCOES}{INSTRUCOES_ENXUTAS}") } else { INSTRUCOES.to_string() },
        respostas_enxutas: enxutas,
    });
    info!(
        modelo = %app.modelo.nome,
        usuarios = app.times.len(),
        max_voltas = app.max_voltas,
        respostas_enxutas = app.respostas_enxutas,
        max_tokens_resposta = app.modelo.max_tokens.unwrap_or(0),
        "agente pronto"
    );

    let rotas = Router::new()
        .route("/tarefa", post(tarefa))
        .route("/saude", get(|| async { "ok" }))
        .with_state(app);
    let porta = env::var("PORTA").unwrap_or_else(|_| "8082".into());
    let ouvinte = tokio::net::TcpListener::bind(format!("0.0.0.0:{porta}")).await.unwrap();
    axum::serve(ouvinte, rotas).await.unwrap();
}

/// POST /tarefa
async fn tarefa(
    State(app): State<Arc<App>>,
    Json(pedido): Json<PedidoTarefa>,
) -> Result<Json<RespostaTarefa>, (StatusCode, String)> {
    // O usuário tem que existir. É ele, e não o modelo, quem define o que a busca pode devolver.
    let Some(time) = app.times.get(&pedido.usuario).cloned() else {
        return Err((StatusCode::BAD_REQUEST, "usuário desconhecido".into()));
    };

    let span = info_span!(
        "tarefa",
        otel.kind = "server",
        otel.status_code = Empty,
        usuario.time = %time,
        usuario.pseudonimo = %pseudonimo(&app.sal, &pedido.usuario),
        pergunta.categoria = pedido.categoria.as_deref().unwrap_or("sem_categoria"),
        pergunta.caracteres = pedido.pergunta.chars().count() as u64,
        carga.rodada = pedido.rodada.as_deref(),
        carga.nivel = pedido.nivel,
        gen_ai.request.model = %app.modelo.nome,
        // A configuração da melhoria fica no trace: dá para saber, de cada tarefa, se ela rodou com ou sem.
        agente.respostas_enxutas = app.respostas_enxutas,
        agente.max_tokens_resposta = app.modelo.max_tokens.unwrap_or(0),
        tarefa.resultado = Empty,
        tarefa.tipo_falha = Empty,
        tarefa.voltas = Empty,
        tarefa.buscas = Empty,
        tarefa.buscas_repetidas = Empty,
        tarefa.buscas_com_erro = Empty,
        tarefa.tentativas = Empty,
        tarefa.respostas_429 = Empty,
        tarefa.tempo_espera_ms = Empty,
        tarefa.tokens_entrada_total = Empty,
        tarefa.tokens_saida_total = Empty,
        tarefa.tokens_raciocinio_total = Empty,
        tarefa.tokens_entrada_primeira_volta = Empty,
        tarefa.custo_total = Empty,
        resposta.caracteres = Empty,
        resposta.cortada = Empty,
    );
    let trace_id = span.context().span().span_context().trace_id().to_string();
    let inicio = Instant::now();
    let resposta = executar(&app, &pedido, trace_id).instrument(span).await;

    let rotulo_resultado = KeyValue::new("resultado", resposta.resultado);
    metricas().tarefas.add(
        1,
        &[rotulo_resultado.clone(), KeyValue::new("tipo_falha", resposta.tipo_falha.unwrap_or("nenhuma"))],
    );
    metricas().duracao_tarefa.record(inicio.elapsed().as_secs_f64(), &[rotulo_resultado]);
    Ok(Json(resposta))
}

/// O loop do agente. Não "pensa": só repassa a conversa ao modelo e executa o que ele pediu.
async fn executar(app: &App, pedido: &PedidoTarefa, trace_id: String) -> RespostaTarefa {
    let span = tracing::Span::current();
    let mut conversa = vec![
        json!({ "role": "system", "content": app.instrucoes }),
        json!({ "role": "user", "content": pedido.pergunta }),
    ];
    let mut total = modelo::Contas::default();
    let (mut voltas, mut buscas, mut repetidas, mut com_erro) = (0u32, 0u32, 0u32, 0u32);
    let mut vistas = HashSet::new();
    let mut texto_final: Option<String> = None;
    let mut falha: Option<&'static str> = None;
    let mut cortada = false;

    for numero in 1..=app.max_voltas {
        voltas = numero;
        let (contas, resultado) = app.modelo.volta(numero, &conversa, &app.ferramentas).await;
        if numero == 1 {
            span.record("tarefa.tokens_entrada_primeira_volta", contas.tokens_entrada);
        }
        somar(&mut total, &contas);

        let saida = match resultado {
            Ok(saida) => saida,
            Err(f) => {
                falha = Some(f.tipo());
                break;
            }
        };
        if saida.chamadas.is_empty() {
            // Resposta final em texto. Uma resposta vazia conta como falha.
            // "length" = bateu no teto de tokens: a resposta chegou, mas cortada no meio. É o custo da melhoria.
            cortada = saida.motivo_parada == "length";
            match saida.texto.filter(|t| !t.trim().is_empty()) {
                Some(t) => texto_final = Some(t),
                None => falha = Some("resposta_vazia"),
            }
            break;
        }
        conversa.push(saida.mensagem);
        for chamada in &saida.chamadas {
            let r = app.busca.executar(&pedido.usuario, chamada, &mut vistas).await;
            buscas += 1;
            repetidas += r.repetida as u32;
            com_erro += r.erro as u32;
            conversa.push(json!({ "role": "tool", "tool_call_id": chamada.id, "content": r.conteudo }));
        }
    }
    if texto_final.is_none() && falha.is_none() {
        falha = Some("limite_voltas");
    }

    let resultado = if falha.is_none() { "ok" } else { "falha" };
    span.record("tarefa.resultado", resultado);
    span.record("tarefa.voltas", voltas);
    span.record("tarefa.buscas", buscas);
    span.record("tarefa.buscas_repetidas", repetidas);
    span.record("tarefa.buscas_com_erro", com_erro);
    span.record("tarefa.tentativas", total.tentativas);
    span.record("tarefa.respostas_429", total.respostas_429);
    span.record("tarefa.tempo_espera_ms", total.espera.as_millis() as u64);
    span.record("tarefa.tokens_entrada_total", total.tokens_entrada);
    span.record("tarefa.tokens_saida_total", total.tokens_saida);
    span.record("tarefa.tokens_raciocinio_total", total.tokens_raciocinio);
    span.record("tarefa.custo_total", total.custo);
    if let Some(t) = &texto_final {
        span.record("resposta.caracteres", t.chars().count() as u64);
        span.record("resposta.cortada", cortada);
    }
    if let Some(tipo) = falha {
        span.record("tarefa.tipo_falha", tipo);
        span.record("otel.status_code", "ERROR");
        warn!(tipo_falha = tipo, voltas, "tarefa falhou");
    } else {
        info!(voltas, buscas, custo = total.custo, "tarefa concluída");
    }

    RespostaTarefa {
        trace_id,
        resultado,
        tipo_falha: falha,
        resposta: texto_final,
        voltas,
        buscas,
        tokens_entrada: total.tokens_entrada,
        tokens_saida: total.tokens_saida,
        custo: total.custo,
        respostas_429: total.respostas_429,
    }
}

fn somar(total: &mut modelo::Contas, c: &modelo::Contas) {
    total.tentativas += c.tentativas;
    total.respostas_429 += c.respostas_429;
    total.espera += c.espera;
    total.tokens_entrada += c.tokens_entrada;
    total.tokens_saida += c.tokens_saida;
    total.tokens_raciocinio += c.tokens_raciocinio;
    total.custo += c.custo;
}

/// Pseudônimo estável: o mesmo usuário vira sempre o mesmo código, mas sem o sal não dá para voltar ao id.
/// Serve para ver "as tarefas desta pessoa" num incidente sem guardar quem ela é.
fn pseudonimo(sal: &str, usuario: &str) -> String {
    let hash = Sha256::digest(format!("{sal}:{usuario}").as_bytes());
    hash.iter().take(6).map(|b| format!("{b:02x}")).collect()
}

