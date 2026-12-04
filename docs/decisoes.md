# Registro de decisões

Cada decisão em quatro linhas: o que foi decidido, por quê, o que mais foi considerado e o que se perde com ela.
É daqui que saem as respostas para "por que você fez assim?".

## D1. Linguagens (4/12)

- **Decisão:** o agente e a API de busca em Rust, como o case pede. Os scripts de dados sintéticos, de carga e de
  análise em Python.
- **Por quê:** os scripts não fazem parte do sistema medido. Eles só preparam os dados, geram a carga e leem a
  telemetria, e em Python ficam menores e mais rápidos de escrever e conferir.
- **Considerado:** tudo em Rust, com uma linguagem só.
- **O que se perde:** o repositório passa a ter duas linguagens. O script de carga mede o tempo também do lado do
  cliente, mas os números da análise saem dos spans dos serviços, então a linguagem do script não afeta a medição.

## D2. Onde a telemetria é guardada e vista

<!-- Escreva com as suas palavras: Grafana LGTM (um container com Tempo, Prometheus, Loki e Grafana). Por quê?
     O que mais existe? O que se perde (ex.: não é para produção)? -->

## D3. Checar a permissão registro a registro

<!-- Escreva com as suas palavras: Check do OpenFGA por candidato, na primeira versão. Por quê? Quais alternativas
     (BatchCheck, ListObjects, filtro no SQL)? O que se perde? -->
