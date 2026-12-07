//! As métricas do agente: números agregados, baratos de guardar, para painel e alerta.
//!
//! Regra dos rótulos: só valores de um conjunto pequeno e fixo (resultado, tipo de falha, código HTTP, modelo).
//! Nunca usuário, pergunta ou trace_id: cada valor diferente de rótulo vira uma série nova no Prometheus.
//! O detalhe de cada tarefa fica nos traces; aqui fica o "quanto, no total, e com que frequência".

use std::sync::OnceLock;

use opentelemetry::global;
use opentelemetry::metrics::{Counter, Histogram};

pub struct Metricas {
    /// Tarefas terminadas, por `resultado` (ok, falha) e `tipo_falha`.
    pub tarefas: Counter<u64>,
    /// Duração da tarefa inteira, em segundos, por `resultado`.
    pub duracao_tarefa: Histogram<f64>,
    /// Duração de cada chamada ao modelo (volta), em segundos, incluindo esperas de retry.
    pub duracao_volta: Histogram<f64>,
    /// Custo em dólares, como a OpenRouter informa, por `modelo`.
    pub custo: Counter<f64>,
    /// Tokens, por `tipo` (entrada, saida, raciocinio) e `modelo`.
    pub tokens: Counter<u64>,
    /// Tentativas de chamada ao modelo, por `codigo` (200, 429, 502, timeout...).
    pub tentativas: Counter<u64>,
}

/// As métricas são criadas uma vez, na primeira vez em que alguém as pede (depois de a telemetria estar ligada).
pub fn metricas() -> &'static Metricas {
    static METRICAS: OnceLock<Metricas> = OnceLock::new();
    METRICAS.get_or_init(|| {
        let medidor = global::meter("agente");
        let baldes = telemetria::BALDES_SEGUNDOS.to_vec();
        Metricas {
            tarefas: medidor.u64_counter("agente.tarefas").with_description("Tarefas terminadas").build(),
            duracao_tarefa: medidor
                .f64_histogram("agente.tarefa.duracao")
                .with_unit("s")
                .with_description("Duração de uma tarefa, da pergunta à resposta")
                .with_boundaries(baldes.clone())
                .build(),
            duracao_volta: medidor
                .f64_histogram("agente.volta.duracao")
                .with_unit("s")
                .with_description("Duração de uma chamada ao modelo, com as esperas de retry")
                .with_boundaries(baldes)
                .build(),
            custo: medidor
                .f64_counter("agente.custo")
                .with_unit("USD")
                .with_description("Custo informado pela OpenRouter")
                .build(),
            tokens: medidor.u64_counter("agente.tokens").with_description("Tokens por tipo").build(),
            tentativas: medidor
                .u64_counter("agente.tentativas")
                .with_description("Tentativas de chamada ao modelo, por código de resposta")
                .build(),
        }
    })
}
