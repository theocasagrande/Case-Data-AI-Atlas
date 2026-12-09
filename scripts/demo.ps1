<#
Roteiro da demonstração ao vivo. Rode da pasta do repositório, um passo por vez:

    .\scripts\demo.ps1 preparar       # antes da reunião: sobe tudo, aquece, confere
    .\scripts\demo.ps1 mini-carga     # abre outra janela com uma carga pequena (32 tarefas, ~1,5 min)
    .\scripts\demo.ps1 pergunta       # uma pergunta encadeada ao vivo; mostra o trace_id e o link do trace
    .\scripts\demo.ps1 dois-usuarios  # a mesma busca para dois times: cada um só vê o que pode
    .\scripts\demo.ps1 derrubar-fga   # para o OpenFGA e manda tarefas: fail closed + alerta A3
    .\scripts\demo.ps1 religar-fga    # religa o OpenFGA, recarrega as permissões e confere

Se o Windows bloquear o script: powershell -ExecutionPolicy Bypass -File .\scripts\demo.ps1 <passo>
#>
param([Parameter(Position = 0)][string]$passo = "ajuda")

# Erros de rede param o passo; a saída do docker em stderr (progresso) não.
$ErrorActionPreference = "Continue"
$AGENTE = "http://localhost:8082"
$BUSCA = "http://localhost:8081"
$GRAFANA = "http://localhost:3000"
$PERGUNTA_ENCADEADA = "Qual empresa tem o negócio de maior valor em negociação em São Paulo? Depois, liste os contatos que temos dessa empresa."

# O PowerShell 5.1 lê respostas JSON sem charset como Latin-1 (acentos quebrados): lemos os bytes como UTF-8.
function Enviar-Json([string]$url, $corpo, [int]$timeout = 120) {
    $bytes = [Text.Encoding]::UTF8.GetBytes(($corpo | ConvertTo-Json -Compress))
    $r = Invoke-WebRequest -Uri $url -Method Post -Body $bytes -ContentType "application/json; charset=utf-8" `
        -UseBasicParsing -TimeoutSec $timeout -ErrorAction Stop
    $ms = New-Object IO.MemoryStream
    $r.RawContentStream.CopyTo($ms)
    return [Text.Encoding]::UTF8.GetString($ms.ToArray()) | ConvertFrom-Json
}

function Link-Trace([string]$traceId) {
    $painel = '{"a":{"datasource":"tempo","queries":[{"refId":"A","datasource":{"type":"tempo","uid":"tempo"},' +
              '"queryType":"traceql","query":"' + $traceId + '"}],"range":{"from":"now-1h","to":"now"}}}'
    return "$GRAFANA/explore?schemaVersion=1&panes=" + [uri]::EscapeDataString($painel)
}

# Os logs da tarefa no Loki (do agente e da busca), pelo trace_id. Janela de 1 hora: o botão "Related logs" do trace
# procura só entre o início e o fim exatos do trace e perde o log "tarefa concluída", escrito no último instante.
function Link-Logs([string]$traceId) {
    $painel = '{"a":{"datasource":"loki","queries":[{"refId":"A","datasource":{"type":"loki","uid":"loki"},' +
              '"expr":"{service_name=~\"agente|busca\"} | trace_id=\"' + $traceId + '\""}],' +
              '"range":{"from":"now-1h","to":"now"}}}'
    return "$GRAFANA/explore?schemaVersion=1&panes=" + [uri]::EscapeDataString($painel)
}

function Tarefa([string]$usuario, [string]$pergunta, [string]$categoria = "demo") {
    $inicio = Get-Date
    $r = Enviar-Json "$AGENTE/tarefa" @{ usuario = $usuario; pergunta = $pergunta; categoria = $categoria }
    $segundos = ((Get-Date) - $inicio).TotalSeconds
    Write-Host ("  {0}: {1} em {2:N1} s | voltas {3} | buscas {4} | tokens {5}/{6} | US$ {7:N6}" -f $usuario,
        $r.resultado, $segundos, $r.voltas, $r.buscas, $r.tokens_entrada, $r.tokens_saida, $r.custo)
    if ($r.tipo_falha) { Write-Host "  tipo de falha: $($r.tipo_falha)" -ForegroundColor Yellow }
    Write-Host "  trace_id: $($r.trace_id)" -ForegroundColor Cyan
    return $r
}

function Esperar([string]$url, [string]$nome) {
    for ($i = 0; $i -lt 60; $i++) {
        try { Invoke-WebRequest "$url/saude" -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop | Out-Null; Write-Host "  $nome ok"; return }
        catch { Start-Sleep 2 }
    }
    throw "$nome não respondeu em 2 minutos"
}

# Conta, no banco, de que time são os registros devolvidos (prova de que a autorização filtrou).
function Donos($ids) {
    if (-not $ids) { Write-Host "    (nenhum registro)"; return }
    $lista = ($ids -join ",")
    $sql = "SELECT coalesce(time_dono, 'público') AS dono, count(*) FROM registros WHERE id IN ($lista) GROUP BY 1 ORDER BY 2 DESC"
    docker compose exec -T postgres psql -U crm -d crm -t -A -F " | " -c $sql | ForEach-Object { Write-Host "    $_" }
}

switch ($passo) {
    "preparar" {
        Write-Host "Subindo os serviços..."
        docker compose up -d
        Esperar $BUSCA "busca"
        Esperar $AGENTE "agente"
        Write-Host "Aquecendo (a primeira tarefa paga conexões novas):"
        Tarefa "u03" "Quais negócios em proposta temos em Curitiba?" "aquecimento" | Out-Null
        Write-Host ""
        Write-Host "Pronto. Abra no navegador, antes de compartilhar a tela:"
        Write-Host "  Painel:  $GRAFANA/d/case-atlas"
        Write-Host "  Alertas: $GRAFANA/alerting/list"
    }
    "mini-carga" {
        # Outra janela, para a carga correr enquanto você fala. 2 perguntas por categoria x 8 categorias x níveis 1 e 5.
        $comando = "docker compose run --rm scripts carga.py --rodada demo --niveis 1,5 --por-categoria 2 --pausa 5; " +
                   "Write-Host 'Mini carga terminou. Pode fechar esta janela.'; Read-Host"
        Start-Process powershell -ArgumentList "-NoExit", "-Command", $comando -WorkingDirectory (Get-Location)
        Write-Host "Mini carga iniciada em outra janela (32 tarefas, cerca de 1,5 min). O painel vai se enchendo."
    }
    "pergunta" {
        Write-Host "Pergunta (u03, time vendas_sp):"
        Write-Host "  $PERGUNTA_ENCADEADA"
        $r = Tarefa "u03" $PERGUNTA_ENCADEADA "encadeada"
        Write-Host ""
        Write-Host "Resposta do agente:"
        Write-Host $r.resposta
        Write-Host ""
        Write-Host "Abra o trace (copie o link):"
        Write-Host (Link-Trace $r.trace_id)
        Write-Host ""
        Write-Host "Os logs desta tarefa, do agente e da busca (copie o link):"
        Write-Host (Link-Logs $r.trace_id)
    }
    "dois-usuarios" {
        $filtros = @{ tipo = "negocio"; etapa = "negociacao"; cidade = "São Paulo"; limite = 50 }
        $sql = "SELECT count(*) FROM registros WHERE tipo = 'negocio' AND etapa = 'negociacao' AND cidade = 'São Paulo'"
        $total = docker compose exec -T postgres psql -U crm -d crm -t -A -c $sql
        Write-Host "No banco existem $total negócios em negociação em São Paulo, de todos os times. A mesma busca:"
        foreach ($u in @(@{ id = "u01"; time = "vendas_sp" }, @{ id = "u46"; time = "inbound" })) {
            $corpo = $filtros.Clone(); $corpo.usuario = $u.id
            $r = Enviar-Json "$BUSCA/buscar" $corpo
            Write-Host ("{0} (time {1}): {2} registros de negócios em negociação em São Paulo. De quem são:" -f $u.id, $u.time,
                @($r.registros).Count)
            Donos (@($r.registros) | ForEach-Object { $_.id })
        }
        Write-Host ""
        Write-Host "Mesma busca, mesmos filtros: cada um vê os registros do próprio time e os públicos."
        Write-Host "O usuário vem da tarefa, nunca do modelo (atributo ferramenta.argumento_usuario_ignorado)."
    }
    "derrubar-fga" {
        Write-Host "Parando o OpenFGA (o serviço de autorização)..."
        docker compose stop openfga
        Write-Host "Mandando 3 tarefas. A busca não consegue checar permissões: depois de 3 erros seguidos, o"
        Write-Host "disjuntor desarma e ela não devolve nada (fail closed):"
        $respostas = foreach ($u in @("u03", "u20", "u33")) {
            Tarefa $u "Quais negócios em negociação temos em São Paulo?" "falha_autorizacao"
        }
        Write-Host ""
        Write-Host "Resposta do agente para u03:"
        Write-Host $respostas[0].resposta
        Write-Host ""
        Write-Host "O trace da tarefa do u03 (copie o link): as checagens com erro e busca.interrompida = true"
        Write-Host (Link-Trace $respostas[0].trace_id)
        Write-Host ""
        Write-Host "As tarefas 'dão certo' (resultado ok), mas sem dados: o alerta de falhas (A1) não vê nada."
        Write-Host "No painel: 'Checagens de permissão por minuto' mostra erros. O alerta A3 fica Pendente em"
        Write-Host "uns 30 s e Disparando em uns 90 s: $GRAFANA/alerting/list"
        Write-Host "Depois: .\scripts\demo.ps1 religar-fga"
    }
    "religar-fga" {
        Write-Host "Religando o OpenFGA. Ele guarda tudo na memória: ao reiniciar, as permissões somem."
        docker compose start openfga
        Write-Host "Recarregando o modelo de autorização e as permissões (o roteiro do alerta A3, passo 2)..."
        docker compose up -d --force-recreate dados busca
        Esperar $BUSCA "busca"
        Write-Host "Conferindo com uma tarefa:"
        Tarefa "u03" "Quais negócios em negociação temos em São Paulo?" "depois_da_falha" | Out-Null
        Write-Host "As checagens com erro voltam a zero e o alerta A3 volta a Normal em uns 2 minutos."
    }
    default {
        Get-Help $PSCommandPath -Full | Out-Null
        Write-Host "Passos: preparar, mini-carga, pergunta, dois-usuarios, derrubar-fga, religar-fga"
        Write-Host "Exemplo: .\scripts\demo.ps1 pergunta"
    }
}
