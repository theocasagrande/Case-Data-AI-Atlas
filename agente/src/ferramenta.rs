//! A ferramenta `buscar_registros`: o que o modelo vê (a definição) e o que o agente faz quando ele a pede.
//!
//! Regra de segurança: o usuário da busca vem do pedido da tarefa, nunca dos argumentos que o modelo escreveu.
//! Se o modelo mandar um argumento "usuario", ele é ignorado (e isso fica registrado no span).

use std::collections::HashSet;
use std::env;
use std::time::Duration;

use axum::http::HeaderMap;
use opentelemetry::global;
use serde_json::{Map, Value, json};
use telemetria::HeaderInjector;
use tracing::field::Empty;
use tracing::{Instrument, info_span, warn};
use tracing_opentelemetry::OpenTelemetrySpanExt;

use crate::modelo::Chamada;

pub const NOME: &str = "buscar_registros";
/// Os únicos argumentos que passam do modelo para a busca.
const ARGUMENTOS_ACEITOS: [&str; 5] = ["texto", "tipo", "etapa", "cidade", "limite"];

/// A definição da ferramenta, no formato que a OpenRouter (padrão OpenAI) espera. Vai em toda volta.
pub fn definicoes() -> Value {
    json!([{
        "type": "function",
        "function": {
            "name": NOME,
            "description": "Busca registros do CRM (empresas, contatos e negócios) que o usuário pode ver. \
                Os filtros são opcionais e se combinam. Devolve no máximo `limite` registros, os mais recentes primeiro.",
            "parameters": {
                "type": "object",
                "properties": {
                    "texto": { "type": "string", "description": "Trecho do título ou do nome da empresa" },
                    "tipo": { "type": "string", "enum": ["empresa", "contato", "negocio"] },
                    "etapa": {
                        "type": "string",
                        "description": "Etapa do negócio (só para tipo negocio)",
                        "enum": ["prospeccao", "qualificacao", "proposta", "negociacao", "fechado_ganho", "fechado_perdido"]
                    },
                    "cidade": {
                        "type": "string",
                        "enum": ["São Paulo", "Rio de Janeiro", "Belo Horizonte", "Curitiba", "Porto Alegre",
                                 "Recife", "Salvador", "Brasília"]
                    },
                    "limite": { "type": "integer", "minimum": 1, "maximum": 50, "description": "Padrão 20" }
                },
                "additionalProperties": false
            }
        }
    }])
}

pub struct Busca {
    http: reqwest::Client,
    url: String,
}

/// O que volta para o modelo, e o que a tarefa soma.
pub struct Resultado {
    pub conteudo: String,
    pub repetida: bool,
    pub erro: bool,
}

impl Busca {
    pub fn nova() -> Self {
        Busca {
            // Teto para uma busca. Sem ele, uma busca com a autorização fora do ar pode levar minutos.
            http: reqwest::Client::builder().timeout(Duration::from_secs(30)).build().unwrap(),
            url: env::var("BUSCA_URL").expect("BUSCA_URL"),
        }
    }

    /// Executa uma chamada de ferramenta. `vistas` guarda os argumentos já usados nesta tarefa, para marcar repetições.
    pub async fn executar(&self, usuario: &str, chamada: &Chamada, vistas: &mut HashSet<String>) -> Resultado {
        let span = info_span!(
            "ferramenta",
            otel.kind = "client",
            otel.status_code = Empty,
            gen_ai.operation.name = "execute_tool",
            gen_ai.tool.name = %chamada.nome,
            ferramenta.filtros_usados = Empty,
            ferramenta.argumento_usuario_ignorado = false,
            ferramenta.repetida = Empty,
            ferramenta.registros = Empty,
            ferramenta.tamanho_resultado = Empty,
            ferramenta.erro = Empty,
        );
        async {
            let span = tracing::Span::current();
            if chamada.nome != NOME {
                return falhou(&span, "ferramenta_desconhecida", "Essa ferramenta não existe. Use buscar_registros.");
            }
            let Ok(Value::Object(argumentos)) = serde_json::from_str::<Value>(&chamada.argumentos) else {
                return falhou(&span, "argumentos_invalidos", "Os argumentos não são um JSON válido.");
            };
            if argumentos.contains_key("usuario") {
                span.record("ferramenta.argumento_usuario_ignorado", true);
            }

            // Só os argumentos aceitos passam. O usuário é sempre o da tarefa.
            let mut filtros: Map<String, Value> =
                argumentos.into_iter().filter(|(k, _)| ARGUMENTOS_ACEITOS.contains(&k.as_str())).collect();
            let nomes: Vec<&str> =
                ARGUMENTOS_ACEITOS.iter().copied().filter(|k| *k != "limite" && filtros.contains_key(*k)).collect();
            span.record("ferramenta.filtros_usados", nomes.join(","));
            // O Map do serde_json é ordenado pelas chaves: a mesma busca vira sempre o mesmo texto.
            let repetida = !vistas.insert(Value::Object(filtros.clone()).to_string());
            span.record("ferramenta.repetida", repetida);
            filtros.insert("usuario".into(), Value::String(usuario.into()));

            // Leva o trace junto: o span `busca` do outro serviço fica como filho deste.
            let mut cabecalhos = HeaderMap::new();
            global::get_text_map_propagator(|p| p.inject_context(&span.context(), &mut HeaderInjector(&mut cabecalhos)));
            let resposta = self
                .http
                .post(format!("{}/buscar", self.url))
                .headers(cabecalhos)
                .json(&Value::Object(filtros))
                .send()
                .await;

            let corpo = match resposta {
                Ok(r) if r.status().is_success() => r.text().await.ok(),
                // A busca desistiu porque a autorização está fora (o disjuntor). Tentar de novo não adianta.
                Ok(r) if r.status() == reqwest::StatusCode::SERVICE_UNAVAILABLE => {
                    let mut r = falhou(&span, "autorizacao_indisponivel",
                        "O controle de acesso aos registros está indisponível agora. Não tente buscar de novo: diga ao                          usuário que não foi possível consultar o CRM neste momento e peça para tentar mais tarde.");
                    r.repetida = repetida;
                    return r;
                }
                _ => None,
            };
            let Some(corpo) = corpo else {
                let mut r = falhou(&span, "busca_falhou", "A busca falhou. Responda com o que já tem ou tente de novo.");
                r.repetida = repetida;
                return r;
            };
            let registros = serde_json::from_str::<Value>(&corpo)
                .ok()
                .and_then(|v| v["registros"].as_array().map(|a| a.len() as u64))
                .unwrap_or(0);
            span.record("ferramenta.registros", registros);
            span.record("ferramenta.tamanho_resultado", corpo.len() as u64);
            span.record("ferramenta.erro", false);
            Resultado { conteudo: corpo, repetida, erro: false }
        }
        .instrument(span)
        .await
    }
}

fn falhou(span: &tracing::Span, motivo: &str, mensagem: &str) -> Resultado {
    span.record("ferramenta.erro", true);
    span.record("otel.status_code", "ERROR");
    warn!(motivo, "chamada de ferramenta falhou");
    Resultado { conteudo: json!({ "erro": mensagem }).to_string(), repetida: false, erro: true }
}
