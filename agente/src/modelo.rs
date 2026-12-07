//! A chamada ao modelo (uma "volta"), pela OpenRouter, com retry.
//!
//! Spans:
//!   volta        uma chamada ao modelo do ponto de vista do agente: da primeira tentativa até a resposta usada
//!   └─ tentativa um pedido HTTP; há mais de uma quando a OpenRouter responde 429 (limite) ou 5xx, ou demora demais
//!
//! O tempo de uma volta = soma das tentativas + as esperas entre elas. A espera fica no atributo
//! `tentativa.espera_antes_ms` da tentativa seguinte, e o total no `volta.tempo_espera_ms`.

use std::env;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use opentelemetry::KeyValue;
use serde_json::{Value, json};
use tracing::field::Empty;
use tracing::{Instrument, info_span, warn};

use crate::metricas::metricas;

const URL_PADRAO: &str = "https://openrouter.ai/api/v1/chat/completions";
/// Teto para uma tentativa: acima disso, desistimos dela e tentamos de novo.
const TIMEOUT_TENTATIVA: Duration = Duration::from_secs(60);
/// Teto para a espera entre tentativas, mesmo que a OpenRouter peça mais (cabeçalho Retry-After).
const ESPERA_MAXIMA: Duration = Duration::from_secs(20);

pub struct Cliente {
    http: reqwest::Client,
    chave: String,
    pub nome: String,
    url: String,
    max_tentativas: u32,
    /// Teto de tokens de saída por volta (a melhoria do case). `None` = sem teto, como no "antes".
    pub max_tokens: Option<u64>,
}

/// Uma chamada de ferramenta que o modelo pediu.
pub struct Chamada {
    pub id: String,
    pub nome: String,
    pub argumentos: String,
}

/// O que deu certo numa volta: a mensagem do modelo e, se houver, as ferramentas que ele pediu.
pub struct Saida {
    /// A mensagem do modelo, como ela volta para a conversa na próxima volta.
    pub mensagem: Value,
    pub chamadas: Vec<Chamada>,
    pub texto: Option<String>,
    /// Por que o modelo parou: "tool_calls", "stop" ou "length" (bateu no teto de tokens: resposta cortada).
    pub motivo_parada: String,
}

/// Por que uma volta falhou, depois de esgotar as tentativas.
pub enum Falha {
    /// 429, 5xx ou timeout em todas as tentativas.
    Indisponivel,
    /// Um erro que não adianta repetir (ex.: 400, 401, 402 sem crédito).
    Recusado,
}

impl Falha {
    pub fn tipo(&self) -> &'static str {
        match self {
            Falha::Indisponivel => "modelo_indisponivel",
            Falha::Recusado => "modelo_recusou",
        }
    }
}

/// Números de uma volta, somados na tarefa.
#[derive(Default)]
pub struct Contas {
    pub tentativas: u64,
    pub respostas_429: u64,
    pub espera: Duration,
    pub tokens_entrada: u64,
    pub tokens_saida: u64,
    pub tokens_raciocinio: u64,
    pub custo: f64,
}

/// O resultado de uma tentativa.
enum Tentativa {
    Sucesso(Value),
    /// Vale tentar de novo. `retry_after` é quanto a OpenRouter pediu para esperar, se pediu.
    Repetir { retry_after: Option<Duration> },
    Desistir,
}

impl Cliente {
    pub fn novo() -> Self {
        let chave = env::var("OPENROUTER_API_KEY").unwrap_or_default();
        assert!(!chave.trim().is_empty(), "defina OPENROUTER_API_KEY no arquivo .env");
        Cliente {
            http: reqwest::Client::builder().timeout(TIMEOUT_TENTATIVA).build().unwrap(),
            chave,
            nome: env::var("MODELO").ok().filter(|m| !m.is_empty()).unwrap_or("openai/gpt-4o-mini".into()),
            url: env::var("OPENROUTER_URL").unwrap_or(URL_PADRAO.into()),
            max_tentativas: env::var("MAX_TENTATIVAS").ok().and_then(|v| v.parse().ok()).unwrap_or(4),
            max_tokens: env::var("MAX_TOKENS_RESPOSTA").ok().and_then(|v| v.parse().ok()).filter(|&n| n > 0),
        }
    }

    /// Uma volta: manda a conversa inteira e as ferramentas, e devolve a resposta do modelo.
    pub async fn volta(&self, numero: u32, conversa: &[Value], ferramentas: &Value) -> (Contas, Result<Saida, Falha>) {
        let span = info_span!(
            "volta",
            otel.kind = "client",
            otel.status_code = Empty,
            volta.numero = numero,
            volta.mensagens = conversa.len() as u64,
            volta.tamanho_pedido = Empty,
            volta.tentativas = Empty,
            volta.tempo_espera_ms = Empty,
            volta.provedor = Empty,
            volta.ferramentas_pedidas = Empty,
            volta.tokens_raciocinio = Empty,
            volta.tokens_cache = Empty,
            volta.custo = Empty,
            gen_ai.operation.name = "chat",
            gen_ai.provider.name = "openrouter",
            gen_ai.request.model = %self.nome,
            gen_ai.response.model = Empty,
            gen_ai.response.finish_reasons = Empty,
            gen_ai.usage.input_tokens = Empty,
            gen_ai.usage.output_tokens = Empty,
        );
        let inicio = Instant::now();
        let resultado = self.volta_com_retry(conversa, ferramentas).instrument(span.clone()).await;
        metricas().duracao_volta.record(inicio.elapsed().as_secs_f64(), &[KeyValue::new("modelo", self.nome.clone())]);
        resultado
    }

    async fn volta_com_retry(&self, conversa: &[Value], ferramentas: &Value) -> (Contas, Result<Saida, Falha>) {
        let span = tracing::Span::current();
        let mut corpo = json!({
            "model": self.nome,
            "messages": conversa,
            "tools": ferramentas,
            // Pede para a OpenRouter devolver o custo da chamada junto com os tokens.
            "usage": { "include": true },
        });
        // A melhoria: um teto para a saída. É uma rede de segurança; quem encurta de verdade é a instrução.
        if let Some(teto) = self.max_tokens {
            corpo["max_tokens"] = json!(teto);
        }
        let corpo = serde_json::to_vec(&corpo).unwrap();
        span.record("volta.tamanho_pedido", corpo.len() as u64);

        let mut contas = Contas::default();
        let mut espera = Duration::ZERO;
        let mut resultado = Err(Falha::Indisponivel);
        for numero in 1..=self.max_tentativas {
            if numero > 1 {
                tokio::time::sleep(espera).await;
                contas.espera += espera;
            }
            contas.tentativas += 1;
            match self.tentativa(numero, espera, &corpo, &mut contas).await {
                Tentativa::Sucesso(resposta) => {
                    resultado = Ok(self.ler_resposta(&resposta, &mut contas));
                    break;
                }
                Tentativa::Desistir => {
                    resultado = Err(Falha::Recusado);
                    break;
                }
                Tentativa::Repetir { retry_after } => {
                    // Espera exponencial (1 s, 2 s, 4 s...) com um pouco de aleatório, para as tarefas paralelas
                    // não voltarem todas no mesmo instante. Se a OpenRouter disse quanto esperar, vale o que ela disse.
                    let base = Duration::from_secs(1 << (numero - 1));
                    espera = retry_after.unwrap_or(base).min(ESPERA_MAXIMA) + jitter();
                }
            }
        }

        span.record("volta.tentativas", contas.tentativas);
        span.record("volta.tempo_espera_ms", contas.espera.as_millis() as u64);
        if resultado.is_err() {
            span.record("otel.status_code", "ERROR");
            warn!(tentativas = contas.tentativas, "a chamada ao modelo falhou");
        }
        (contas, resultado)
    }

    async fn tentativa(&self, numero: u32, espera_antes: Duration, corpo: &[u8], contas: &mut Contas) -> Tentativa {
        let span = info_span!(
            "tentativa",
            otel.kind = "client",
            otel.status_code = Empty,
            tentativa.numero = numero,
            tentativa.espera_antes_ms = espera_antes.as_millis() as u64,
            tentativa.codigo = Empty,
            http.response.status_code = Empty,
            error.type = Empty,
        );
        async {
            let span = tracing::Span::current();
            let pedido = self
                .http
                .post(&self.url)
                .bearer_auth(&self.chave)
                .header("content-type", "application/json")
                .header("X-Title", "case-atlas-telemetria")
                .body(corpo.to_vec())
                .send()
                .await;

            let (codigo, resultado) = match pedido {
                Err(erro) => {
                    let codigo = if erro.is_timeout() { "timeout" } else { "erro_rede" };
                    (codigo.to_string(), Tentativa::Repetir { retry_after: None })
                }
                Ok(resposta) => {
                    let status = resposta.status().as_u16();
                    span.record("http.response.status_code", status);
                    let retry_after = resposta
                        .headers()
                        .get("retry-after")
                        .and_then(|v| v.to_str().ok())
                        .and_then(|v| v.parse::<u64>().ok())
                        .map(Duration::from_secs);
                    let corpo: Value = resposta.json().await.unwrap_or(Value::Null);
                    // A OpenRouter às vezes responde 200 com um erro do provedor dentro do corpo.
                    let codigo_erro = corpo["error"]["code"].as_u64().map(|c| c as u16);
                    let codigo = match codigo_erro {
                        Some(c) if status == 200 => c,
                        _ => status,
                    };
                    let resultado = match codigo {
                        200 if corpo["choices"].is_array() => Tentativa::Sucesso(corpo),
                        200 => Tentativa::Repetir { retry_after: None }, // 200 sem resposta: trata como falha passageira
                        408 | 429 | 500..=599 => Tentativa::Repetir { retry_after },
                        _ => Tentativa::Desistir,
                    };
                    (codigo.to_string(), resultado)
                }
            };

            if codigo == "429" {
                contas.respostas_429 += 1;
            }
            span.record("tentativa.codigo", codigo.as_str());
            metricas().tentativas.add(1, &[KeyValue::new("codigo", codigo.clone())]);
            if !matches!(resultado, Tentativa::Sucesso(_)) {
                span.record("otel.status_code", "ERROR");
                span.record("error.type", codigo.as_str());
            }
            resultado
        }
        .instrument(span)
        .await
    }

    /// Lê tokens, custo e o que o modelo pediu. Anota tudo no span da volta e nas métricas.
    fn ler_resposta(&self, resposta: &Value, contas: &mut Contas) -> Saida {
        let span = tracing::Span::current();
        let uso = &resposta["usage"];
        contas.tokens_entrada = uso["prompt_tokens"].as_u64().unwrap_or(0);
        contas.tokens_saida = uso["completion_tokens"].as_u64().unwrap_or(0);
        contas.tokens_raciocinio = uso["completion_tokens_details"]["reasoning_tokens"].as_u64().unwrap_or(0);
        contas.custo = uso["cost"].as_f64().unwrap_or(0.0);

        let escolha = &resposta["choices"][0];
        let mensagem = &escolha["message"];
        let chamadas: Vec<Chamada> = mensagem["tool_calls"]
            .as_array()
            .map(|lista| {
                lista
                    .iter()
                    .map(|c| Chamada {
                        id: c["id"].as_str().unwrap_or_default().to_string(),
                        nome: c["function"]["name"].as_str().unwrap_or_default().to_string(),
                        argumentos: c["function"]["arguments"].as_str().unwrap_or("{}").to_string(),
                    })
                    .collect()
            })
            .unwrap_or_default();

        span.record("gen_ai.response.model", resposta["model"].as_str().unwrap_or_default());
        span.record("volta.provedor", resposta["provider"].as_str().unwrap_or_default());
        span.record("gen_ai.response.finish_reasons", escolha["finish_reason"].as_str().unwrap_or_default());
        span.record("gen_ai.usage.input_tokens", contas.tokens_entrada);
        span.record("gen_ai.usage.output_tokens", contas.tokens_saida);
        span.record("volta.tokens_raciocinio", contas.tokens_raciocinio);
        span.record("volta.tokens_cache", uso["prompt_tokens_details"]["cached_tokens"].as_u64().unwrap_or(0));
        span.record("volta.custo", contas.custo);
        span.record("volta.ferramentas_pedidas", chamadas.len() as u64);

        let modelo = KeyValue::new("modelo", self.nome.clone());
        let m = metricas();
        m.custo.add(contas.custo, &[modelo.clone()]);
        m.tokens.add(contas.tokens_entrada, &[KeyValue::new("tipo", "entrada"), modelo.clone()]);
        m.tokens.add(contas.tokens_saida, &[KeyValue::new("tipo", "saida"), modelo.clone()]);
        m.tokens.add(contas.tokens_raciocinio, &[KeyValue::new("tipo", "raciocinio"), modelo]);

        // A mensagem volta para a conversa só com o que o modelo precisa ver de novo.
        let mut de_volta = json!({ "role": "assistant", "content": mensagem["content"].clone() });
        if !chamadas.is_empty() {
            de_volta["tool_calls"] = mensagem["tool_calls"].clone();
        }
        Saida {
            mensagem: de_volta,
            chamadas,
            texto: mensagem["content"].as_str().map(str::to_string),
            motivo_parada: escolha["finish_reason"].as_str().unwrap_or_default().to_string(),
        }
    }
}

/// Até 250 ms de "aleatório", tirado do relógio (não precisa ser um bom aleatório).
fn jitter() -> Duration {
    let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().subsec_nanos();
    Duration::from_millis((nanos % 250) as u64)
}
