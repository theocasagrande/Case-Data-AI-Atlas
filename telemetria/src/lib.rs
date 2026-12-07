//! Configuração do OpenTelemetry, compartilhada pelo agente e pela busca.
//!
//! O código dos serviços usa a biblioteca `tracing` para abrir spans e escrever logs. Esta biblioteca liga o
//! `tracing` ao OpenTelemetry:
//! - todo span do `tracing` vira um span do OpenTelemetry, exportado para o Tempo (traces);
//! - todo log vira um log do OpenTelemetry, exportado para o Loki, com o trace_id e o span_id de quem o escreveu;
//! - os logs também saem no terminal, com o trace_id no começo da linha;
//! - as métricas (contadores e histogramas) são enviadas a cada 5 s para o Prometheus.
//! O destino é lido da variável de ambiente OTEL_EXPORTER_OTLP_ENDPOINT (no compose, http://lgtm:4318).

use std::fmt;
use std::time::Duration;

use opentelemetry::trace::{TraceContextExt, TracerProvider as _};
use opentelemetry::{Context, global};
use opentelemetry_appender_tracing::layer::OpenTelemetryTracingBridge;
use opentelemetry_otlp::{LogExporter, MetricExporter, SpanExporter};
use opentelemetry_sdk::Resource;
use opentelemetry_sdk::logs::SdkLoggerProvider;
use opentelemetry_sdk::metrics::{PeriodicReader, SdkMeterProvider};
use opentelemetry_sdk::propagation::TraceContextPropagator;
use opentelemetry_sdk::trace::SdkTracerProvider;
use tracing::{Event, Subscriber};
use tracing_subscriber::fmt::format::{Format, Full, Writer};
use tracing_subscriber::fmt::{FmtContext, FormatEvent, FormatFields};
use tracing_subscriber::prelude::*;
use tracing_subscriber::registry::LookupSpan;
use tracing_subscriber::EnvFilter;

pub use opentelemetry_http::{HeaderExtractor, HeaderInjector};

/// Limites dos baldes dos histogramas de duração, em segundos: de 5 ms a 2 min.
/// O padrão do OpenTelemetry é pensado para milissegundos e não serve para durações em segundos.
pub const BALDES_SEGUNDOS: [f64; 15] =
    [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 30.0, 60.0, 120.0];

/// Guarda os exportadores. Quando o serviço termina, ela é descartada e envia o que ainda estava na fila.
pub struct Telemetria {
    traces: SdkTracerProvider,
    logs: SdkLoggerProvider,
    metricas: SdkMeterProvider,
}

impl Drop for Telemetria {
    fn drop(&mut self) {
        let _ = self.traces.shutdown();
        let _ = self.logs.shutdown();
        let _ = self.metricas.shutdown();
    }
}

/// Liga traces, métricas e logs para o serviço `servico` (o nome que aparece no Grafana).
pub fn iniciar(servico: &'static str) -> Telemetria {
    // Formato do cabeçalho `traceparent`, que leva o trace de um serviço para o outro.
    global::set_text_map_propagator(TraceContextPropagator::new());

    let recurso = Resource::builder().with_service_name(servico).build();

    // Traces: os spans são juntados em lotes e enviados por HTTP (protobuf) para o coletor.
    let exportador_spans = SpanExporter::builder().with_http().build().expect("exportador de spans");
    let traces = SdkTracerProvider::builder()
        .with_resource(recurso.clone())
        .with_batch_exporter(exportador_spans)
        .build();
    global::set_tracer_provider(traces.clone());

    // Logs: mesmo caminho, outro sinal.
    let exportador_logs = LogExporter::builder().with_http().build().expect("exportador de logs");
    let logs = SdkLoggerProvider::builder()
        .with_resource(recurso.clone())
        .with_batch_exporter(exportador_logs)
        .build();

    // Métricas: lidas a cada 5 s e enviadas. Os valores são acumulados desde o início do serviço.
    let exportador_metricas = MetricExporter::builder().with_http().build().expect("exportador de métricas");
    let leitor = PeriodicReader::builder(exportador_metricas).with_interval(Duration::from_secs(5)).build();
    let metricas = SdkMeterProvider::builder().with_resource(recurso).with_reader(leitor).build();
    global::set_meter_provider(metricas.clone());

    // O que entra: nível info para cima, sem o barulho interno das bibliotecas de rede e do próprio OpenTelemetry.
    let filtro = || {
        EnvFilter::try_from_default_env().unwrap_or_else(|_| {
            EnvFilter::new("info,hyper=warn,h2=warn,reqwest=warn,sqlx=warn,opentelemetry=warn")
        })
    };

    tracing_subscriber::registry()
        .with(tracing_opentelemetry::layer().with_tracer(traces.tracer(servico)).with_filter(filtro()))
        .with(OpenTelemetryTracingBridge::new(&logs).with_filter(filtro()))
        // Sem cores: no Docker os códigos de cor viram lixo no meio do texto.
        .with(
            tracing_subscriber::fmt::layer()
                .with_ansi(false)
                .event_format(ComTraceId(Format::default()))
                .with_filter(filtro()),
        )
        .init();

    Telemetria { traces, logs, metricas }
}

/// Formato do log no terminal: o trace_id na frente de cada linha, para achar o trace a partir do log.
struct ComTraceId(Format<Full>);

impl<S, N> FormatEvent<S, N> for ComTraceId
where
    S: Subscriber + for<'a> LookupSpan<'a>,
    N: for<'a> FormatFields<'a> + 'static,
{
    fn format_event(&self, ctx: &FmtContext<'_, S, N>, mut escrita: Writer<'_>, evento: &Event<'_>) -> fmt::Result {
        // Ao entrar num span, o tracing-opentelemetry o torna o "contexto atual" do OpenTelemetry.
        let contexto = Context::current();
        let span = contexto.span();
        let span_context = span.span_context();
        if span_context.is_valid() {
            write!(escrita, "trace_id={} ", span_context.trace_id())?;
        } else {
            write!(escrita, "trace_id=- ")?;
        }
        self.0.format_event(ctx, escrita, evento)
    }
}
