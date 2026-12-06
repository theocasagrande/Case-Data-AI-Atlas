# Imagem dos serviços em Rust (agente e busca). Compila uma vez e leva os dois programas.

# Etapa 1: compilar. Os caches guardam as dependências entre um build e outro.
FROM rust:1-bookworm AS compilacao
WORKDIR /app
COPY Cargo.toml Cargo.lock ./
COPY agente agente
COPY busca busca
COPY telemetria telemetria
RUN --mount=type=cache,target=/usr/local/cargo/registry \
    --mount=type=cache,target=/app/target \
    cargo build --release --bin agente --bin busca \
    && cp target/release/agente target/release/busca /usr/local/bin/

# Etapa 2: só os programas prontos, numa imagem pequena.
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=compilacao /usr/local/bin/agente /usr/local/bin/busca /usr/local/bin/
