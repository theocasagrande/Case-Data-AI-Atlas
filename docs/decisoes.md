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

- **Decisão:** um container só, o Grafana LGTM (`grafana/otel-lgtm`), com o coletor OTLP, o Tempo (traces), o
  Prometheus (métricas), o Loki (logs) e o Grafana. Os serviços mandam tudo por OTLP; o painel e os alertas são
  arquivos no repositório, carregados quando o container sobe.
- **Por quê:** quem avalia sobe tudo com um comando, sem conta em nenhum serviço. Os três sinais ficam na mesma tela:
  do log se pula para o trace pelo `trace_id`. E como o envio é OTLP padrão, trocar o destino é mudar um endereço,
  não o código.
- **Considerado:** cada peça num container separado (Collector, Jaeger, Prometheus, Loki), que é mais perto de
  produção mas tem cinco configurações; e um serviço pago (Grafana Cloud, Datadog, Honeycomb), que exige conta e chave.
- **O que se perde:** não é para produção. Os dados ficam dentro do container (recriar apaga traces e métricas), não
  há retenção configurada nem alta disponibilidade. Por isso a análise salva uma cópia dos traces em
  `resultados/<rodada>-traces.json.gz`.

## D3. Checar a permissão registro a registro

- **Decisão:** a busca pega até 300 candidatos no Postgres (os filtros da pergunta, os mais recentes primeiro) e pergunta
  ao OpenFGA, um por um, "este usuário pode ler este registro?" (`Check`), até juntar o limite pedido. Se a autorização
  falha, o registro não é devolvido (fail closed); 3 erros seguidos e a busca desiste.
- **Por quê:** é a versão mais simples e a mais fácil de medir. Cada checagem vira um span, então dá para ver quanto o
  custo cresce com os candidatos (H4) antes de otimizar. O resultado: 2 ms por checagem, 1,6% do tempo da tarefa. Não
  compensava otimizar antes de mexer no modelo.
- **Considerado:** `BatchCheck` (várias checagens num pedido só: menos idas e voltas); `ListObjects` (o OpenFGA devolve
  os ids que o usuário pode ver, e o SQL filtra por eles: bom com poucos registros por usuário, ruim com muitos); e
  pôr a regra no SQL (uma coluna de time), que é o mais rápido mas espalha a regra de permissão pelo banco e deixa de
  usar o serviço de autorização que o case pede.
- **O que se perde:** a busca fica mais lenta quanto mais candidatos negados aparecem antes dos permitidos (o time
  inbound, com 19% de permitidos, faz 41 checagens por busca), e um registro permitido que esteja depois dos 300
  candidatos não aparece.

## D4. O que a telemetria guarda (privacidade)

- **Decisão:** a pergunta e a resposta: só o tamanho em caracteres e a categoria, nunca o texto. O usuário: só o time e
  um pseudônimo (SHA-256 do id com um sal), nunca o id. Os filtros da busca: só os nomes (`cidade`, `etapa`), nunca
  os valores.
- **Por quê:** o texto de um CRM tem nomes de clientes, valores de negócios e dados pessoais, e telemetria é vista por
  muito mais gente (e guardada por mais tempo) que o banco. Para explicar tempo e custo bastam tamanhos, tokens e
  categorias. O pseudônimo ainda deixa ver que as tarefas lentas são do mesmo usuário, sem saber quem é; o time
  explica as diferenças de permissão (H4).
- **Considerado:** guardar o texto inteiro (ajuda a depurar uma resposta ruim); guardar com mascaramento (frágil: um
  nome escapa); não guardar nem o usuário (perde a ligação entre tarefas do mesmo usuário).
- **O que se perde:** não dá para ler o que o modelo respondeu, então a qualidade da resposta não foi medida (o que
  piorou na melhoria fica como suposição). Com o sal, quem tem acesso ao ambiente consegue refazer o pseudônimo; em
  produção, o sal seria um segredo.
