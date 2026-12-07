//! API de busca: recebe filtros e o usuário, busca os registros no Postgres e devolve só os que o usuário pode ver.
//!
//! Caminho de um pedido (cada passo é um span):
//!   busca            o pedido inteiro
//!   ├─ consulta_banco    o SQL que acha os candidatos
//!   └─ checagem          uma por candidato: "este usuário pode ver este registro?" (OpenFGA)

use std::env;
use std::time::{Duration, Instant};

use axum::extract::State;
use axum::http::{HeaderMap, StatusCode};
use axum::routing::{get, post};
use axum::{Json, Router};
use opentelemetry::metrics::{Counter, Histogram};
use opentelemetry::{KeyValue, global};
use serde::{Deserialize, Serialize};
use sqlx::postgres::{PgPool, PgPoolOptions, PgRow};
use sqlx::{QueryBuilder, Row};
use telemetria::{HeaderExtractor, HeaderInjector};
use tracing::field::Empty;
use tracing::{Instrument, info, info_span, warn};
use tracing_opentelemetry::OpenTelemetrySpanExt;

/// O que a busca recebe. Todos os filtros são opcionais; o usuário é obrigatório.
#[derive(Deserialize)]
struct Pedido {
    usuario: String,
    texto: Option<String>,
    tipo: Option<String>,
    etapa: Option<String>,
    cidade: Option<String>,
    limite: Option<i64>,
}

/// Um registro como ele é devolvido (e, no Dia 2, como o modelo vai lê-lo).
#[derive(Serialize)]
struct Registro {
    id: i32,
    tipo: String,
    titulo: String,
    empresa: String,
    etapa: Option<String>,
    valor: Option<i64>,
    cidade: String,
}

#[derive(Serialize)]
struct Resposta {
    registros: Vec<Registro>,
}

/// O que todo pedido compartilha: o banco, o cliente HTTP e onde fica o OpenFGA.
#[derive(Clone)]
struct App {
    banco: PgPool,
    http: reqwest::Client,
    openfga_url: String,
    store_id: String,
    max_candidatos: i64,
    metricas: Metricas,
}

/// As métricas da busca. Poucos rótulos de propósito: cada combinação de rótulos vira uma série no Prometheus.
#[derive(Clone)]
struct Metricas {
    /// Quanto tempo cada busca levou, em segundos.
    duracao: Histogram<f64>,
    /// Quantas checagens de permissão, por decisão (permitido, negado, erro).
    checagens: Counter<u64>,
}

impl Metricas {
    fn new() -> Self {
        let medidor = global::meter("busca");
        Metricas {
            duracao: medidor
                .f64_histogram("busca.duracao")
                .with_unit("s")
                .with_description("Duração de uma busca, do pedido à resposta")
                .with_boundaries(telemetria::BALDES_SEGUNDOS.to_vec())
                .build(),
            checagens: medidor
                .u64_counter("busca.checagens")
                .with_description("Checagens de permissão no OpenFGA, por decisão")
                .build(),
        }
    }
}

const LIMITE_PADRAO: i64 = 20;
const LIMITE_MAXIMO: i64 = 50;
/// Erros de autorização seguidos que fazem a busca desistir (o "disjuntor").
const ERROS_SEGUIDOS_MAX: u32 = 3;

#[tokio::main]
async fn main() {
    let _telemetria = telemetria::iniciar("busca");

    let banco = PgPoolOptions::new()
        .max_connections(10)
        .connect(&env::var("DATABASE_URL").expect("DATABASE_URL"))
        .await
        .expect("conectar ao Postgres");
    let http = reqwest::Client::builder().timeout(Duration::from_secs(2)).build().unwrap();
    let openfga_url = env::var("OPENFGA_URL").expect("OPENFGA_URL");
    let store_id = achar_store(&http, &openfga_url).await;
    let max_candidatos = env::var("MAX_CANDIDATOS").ok().and_then(|v| v.parse().ok()).unwrap_or(300);

    let app = App { banco, http, openfga_url, store_id, max_candidatos, metricas: Metricas::new() };
    let rotas = Router::new()
        .route("/buscar", post(buscar))
        .route("/saude", get(|| async { "ok" }))
        .with_state(app);

    let porta = env::var("PORTA").unwrap_or_else(|_| "8081".into());
    let ouvinte = tokio::net::TcpListener::bind(format!("0.0.0.0:{porta}")).await.unwrap();
    info!(porta, "busca pronta");
    axum::serve(ouvinte, rotas).await.unwrap();
}

/// O OpenFGA guarda os dados numa "store". O script de dados cria uma chamada "crm"; aqui achamos o id dela.
async fn achar_store(http: &reqwest::Client, openfga_url: &str) -> String {
    loop {
        let resposta = http.get(format!("{openfga_url}/stores")).send().await;
        if let Ok(resposta) = resposta {
            if let Ok(corpo) = resposta.json::<serde_json::Value>().await {
                let stores = corpo["stores"].as_array().cloned().unwrap_or_default();
                if let Some(store) = stores.iter().find(|s| s["name"] == "crm") {
                    return store["id"].as_str().unwrap().to_string();
                }
            }
        }
        warn!("store crm ainda não existe no OpenFGA; tentando de novo em 2 s");
        tokio::time::sleep(Duration::from_secs(2)).await;
    }
}

/// POST /buscar
async fn buscar(
    State(app): State<App>,
    cabecalhos: HeaderMap,
    Json(pedido): Json<Pedido>,
) -> Result<Json<Resposta>, (StatusCode, String)> {
    // Continua o trace de quem chamou (o agente), se o pedido trouxe o cabeçalho `traceparent`.
    let pai = global::get_text_map_propagator(|p| p.extract(&HeaderExtractor(&cabecalhos)));

    // Os campos `Empty` são atributos que só sabemos no fim; eles são preenchidos com `record`.
    let span = info_span!(
        "busca",
        otel.kind = "server",
        otel.status_code = Empty,
        busca.filtros_usados = filtros_usados(&pedido),
        busca.limite = Empty,
        busca.candidatos = Empty,
        busca.checados = Empty,
        busca.permitidos = Empty,
        busca.negados = Empty,
        busca.erros_autorizacao = Empty,
        busca.registros_devolvidos = Empty,
        busca.tamanho_resultado = Empty,
        busca.resultado_vazio = Empty,
        busca.interrompida = Empty,
    );
    let _ = span.set_parent(pai);

    let inicio = Instant::now();
    async move {
        let limite = pedido.limite.unwrap_or(LIMITE_PADRAO).clamp(1, LIMITE_MAXIMO);
        let span = tracing::Span::current();
        span.record("busca.limite", limite);

        let candidatos = consultar_banco(&app, &pedido).await.map_err(|erro| {
            warn!(erro = %erro, "falha na consulta ao banco");
            (StatusCode::INTERNAL_SERVER_ERROR, "falha na consulta".to_string())
        })?;
        // `as u64`: o tracing grava `usize` como texto; convertido, o atributo vira número no trace.
        span.record("busca.candidatos", candidatos.len() as u64);

        // A versão simples, de propósito: uma checagem por candidato, uma depois da outra.
        // Para quando já tem `limite` registros permitidos.
        let (mut checados, mut negados, mut erros, mut erros_seguidos) = (0, 0, 0, 0);
        let mut permitidos = Vec::new();
        for registro in candidatos {
            if permitidos.len() as i64 >= limite {
                break;
            }
            checados += 1;
            match checar(&app, &pedido.usuario, registro.id).await {
                Decisao::Permitido => { permitidos.push(registro); erros_seguidos = 0; }
                Decisao::Negado => { negados += 1; erros_seguidos = 0; }
                Decisao::Erro => { erros += 1; erros_seguidos += 1; } // Fail closed: o registro não é devolvido.
            }
            // Disjuntor: 3 erros seguidos = a autorização está fora. Sem ele, cada candidato esperaria o timeout de
            // 2 s (medido na falha provocada: 15 checagens, 30 s, até o agente desistir). Com ele, a busca desiste
            // em uns 6 s e diz por quê. Continua fail closed: nada é devolvido.
            if erros_seguidos >= ERROS_SEGUIDOS_MAX {
                span.record("busca.checados", checados);
                span.record("busca.erros_autorizacao", erros);
                span.record("busca.interrompida", true);
                span.record("otel.status_code", "ERROR");
                warn!(erros, checados, "autorização indisponível: busca interrompida, nada foi devolvido");
                app.metricas.duracao.record(inicio.elapsed().as_secs_f64(), &[]);
                return Err((StatusCode::SERVICE_UNAVAILABLE, "autorização indisponível".to_string()));
            }
        }
        span.record("busca.interrompida", false);

        let resposta = Resposta { registros: permitidos };
        let tamanho = serde_json::to_vec(&resposta).map(|b| b.len()).unwrap_or(0);
        span.record("busca.checados", checados);
        span.record("busca.permitidos", resposta.registros.len() as u64);
        span.record("busca.negados", negados);
        span.record("busca.erros_autorizacao", erros);
        span.record("busca.registros_devolvidos", resposta.registros.len() as u64);
        span.record("busca.tamanho_resultado", tamanho as u64);
        span.record("busca.resultado_vazio", resposta.registros.is_empty());
        if erros > 0 {
            warn!(erros, "a autorização falhou em algumas checagens; esses registros foram negados");
        }
        info!(devolvidos = resposta.registros.len(), checados, "busca concluída");
        app.metricas.duracao.record(inicio.elapsed().as_secs_f64(), &[]);
        Ok(Json(resposta))
    }
    .instrument(span)
    .await
}

/// Guarda só os NOMES dos filtros usados, nunca os valores de texto livre (podem ter nome de cliente).
fn filtros_usados(pedido: &Pedido) -> String {
    let mut nomes = Vec::new();
    if pedido.texto.is_some() { nomes.push("texto"); }
    if pedido.tipo.is_some() { nomes.push("tipo"); }
    if pedido.etapa.is_some() { nomes.push("etapa"); }
    if pedido.cidade.is_some() { nomes.push("cidade"); }
    nomes.join(",")
}

/// Acha os candidatos: os registros que combinam com os filtros, de TODOS os times. O banco não sabe de permissão.
async fn consultar_banco(app: &App, pedido: &Pedido) -> Result<Vec<Registro>, sqlx::Error> {
    let span = info_span!("consulta_banco", db.system.name = "postgresql", db.linhas = Empty);
    async {
        let mut sql = QueryBuilder::new(
            "SELECT id, tipo, titulo, empresa, etapa, valor, cidade FROM registros WHERE TRUE",
        );
        if let Some(texto) = &pedido.texto {
            let padrao = format!("%{texto}%");
            sql.push(" AND (titulo ILIKE ").push_bind(padrao.clone());
            sql.push(" OR empresa ILIKE ").push_bind(padrao).push(")");
        }
        if let Some(tipo) = &pedido.tipo {
            sql.push(" AND tipo = ").push_bind(tipo.clone());
        }
        if let Some(etapa) = &pedido.etapa {
            sql.push(" AND etapa = ").push_bind(etapa.clone());
        }
        if let Some(cidade) = &pedido.cidade {
            sql.push(" AND cidade = ").push_bind(cidade.clone());
        }
        sql.push(" ORDER BY atualizado_em DESC LIMIT ").push_bind(app.max_candidatos);

        let linhas: Vec<PgRow> = sql.build().fetch_all(&app.banco).await?;
        tracing::Span::current().record("db.linhas", linhas.len() as u64);
        Ok(linhas
            .iter()
            .map(|l| Registro {
                id: l.get("id"),
                tipo: l.get("tipo"),
                titulo: l.get("titulo"),
                empresa: l.get("empresa"),
                etapa: l.get("etapa"),
                valor: l.get("valor"),
                cidade: l.get("cidade"),
            })
            .collect())
    }
    .instrument(span)
    .await
}

enum Decisao {
    Permitido,
    Negado,
    Erro,
}

/// Pergunta ao OpenFGA: o `usuario` tem a relação `leitor` com o `registro`?
async fn checar(app: &App, usuario: &str, registro: i32) -> Decisao {
    let span = info_span!("checagem", otel.kind = "client", autorizacao.decisao = Empty);
    async {
        // Leva o trace junto, para os spans do próprio OpenFGA entrarem no mesmo trace.
        let mut cabecalhos = HeaderMap::new();
        global::get_text_map_propagator(|p| {
            p.inject_context(&tracing::Span::current().context(), &mut HeaderInjector(&mut cabecalhos))
        });
        let corpo = serde_json::json!({
            "tuple_key": {
                "user": format!("usuario:{usuario}"),
                "relation": "leitor",
                "object": format!("registro:{registro}"),
            }
        });
        let url = format!("{}/stores/{}/check", app.openfga_url, app.store_id);
        let resultado = app.http.post(url).headers(cabecalhos).json(&corpo).send().await;

        let decisao = match resultado {
            Ok(r) if r.status().is_success() => match r.json::<serde_json::Value>().await {
                Ok(v) if v["allowed"] == true => Decisao::Permitido,
                Ok(_) => Decisao::Negado,
                Err(_) => Decisao::Erro,
            },
            _ => Decisao::Erro,
        };
        let nome = match decisao {
            Decisao::Permitido => "permitido",
            Decisao::Negado => "negado",
            Decisao::Erro => "erro",
        };
        tracing::Span::current().record("autorizacao.decisao", nome);
        app.metricas.checagens.add(1, &[KeyValue::new("decisao", nome)]);
        decisao
    }
    .instrument(span)
    .await
}
