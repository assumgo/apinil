<#
  Prepara a Estação de Conversão/Impressão de etiquetas (Windows).

  Faz tudo o que a máquina precisa para converter .btw (BarTender) e imprimir
  nas impressoras locais:

    1. Cria as pastas de trabalho.
    2. Cria a impressora que grava em ARQUIVO (para a conversão não gastar etiqueta).
    3. Grava o agente.config.json (servidor + token) ao lado dos scripts.
    4. Testa o servidor e o token.
    5. (Opcional) Cria as tarefas do Agendador para iniciar com o Windows.

  Uso (como Administrador, na pasta dos scripts):
    .\preparar-estacao.ps1 -Token "SEU_TOKEN"
    .\preparar-estacao.ps1 -Token "SEU_TOKEN" -CriarTarefas
    .\preparar-estacao.ps1 -Token "SEU_TOKEN" -Driver "ZDesigner ZT230 (203 dpi)" -LinguagemSaida zpl

  O token é o mesmo `ETQ_AGENT_TOKEN` configurado no servidor.
#>
#Requires -Version 5.1
[CmdletBinding()]
param(
  [string]$Servidor = "https://fin.apinil.com",
  [string]$Token = "",
  [string]$Pasta = "C:\apinil-etiquetas",
  [string]$Driver = "",
  [string]$ImpressoraArquivo = "ETQ-Arquivo",
  [ValidateSet("epl", "zpl")][string]$LinguagemSaida = "epl",
  [string]$BarTender = "",
  [switch]$CriarTarefas
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Continue"

$falhas = 0
function Ok([string]$m)   { Write-Host "  [OK]  $m" -ForegroundColor Green }
function Warn([string]$m) { Write-Host "  [!]   $m" -ForegroundColor Yellow }
function Fail([string]$m) { Write-Host "  [X]   $m" -ForegroundColor Red; $script:falhas++ }
function Titulo([string]$m) { Write-Host ""; Write-Host $m -ForegroundColor Cyan }

$raiz = $PSScriptRoot
if (-not $raiz) { $raiz = (Get-Location).Path }

Write-Host "Preparação da Estação de Etiquetas" -ForegroundColor White
Write-Host "Pasta dos scripts: $raiz" -ForegroundColor DarkGray

# ------------------------------- administrador ------------------------------

$souAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $souAdmin) { Warn "Sem privilégios de administrador: a impressora de arquivo pode não ser criada." }

# --------------------------------- 1. pastas ---------------------------------

Titulo "1. Pastas de trabalho"
foreach ($p in @($Pasta, (Join-Path $Pasta "convertidas"))) {
  New-Item -ItemType Directory -Path $p -Force | Out-Null
}
$ArquivoTrabalho = Join-Path $Pasta "atual.prn"
Ok "Criadas: $Pasta e $Pasta\convertidas"

# ------------------------------- 2. BarTender --------------------------------

Titulo "2. BarTender"
if (-not $BarTender) {
  $achados = @(Get-ChildItem "C:\Program Files*\Seagull\BarTender*\BarTend.exe" -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty FullName)
  if ($achados.Count -gt 0) { $BarTender = $achados[0] }
}
if ($BarTender -and (Test-Path $BarTender)) { Ok "Encontrado: $BarTender" }
else { Fail "BarTender não encontrado. Informe com -BarTender 'C:\...\BarTend.exe' (a conversão de .btw precisa dele)." }

# ---------------------------- 3. impressora-arquivo --------------------------

Titulo "3. Impressora que grava em arquivo ($ImpressoraArquivo)"
try {
  if (Get-Printer -Name $ImpressoraArquivo -ErrorAction SilentlyContinue) {
    Ok "Já existe: $ImpressoraArquivo"
  } else {
    $drivers = @(Get-PrinterDriver -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
    if (-not $Driver) {
      $preferidos = @($drivers | Where-Object { $_ -match "ELGIN L42" }) +
                    @($drivers | Where-Object { $_ -match "ZDesigner|Zebra" })
      if ($preferidos.Count -gt 0) { $Driver = $preferidos[0] }
    }
    if (-not $Driver -or $drivers -notcontains $Driver) {
      Fail "Driver não encontrado. Informe um com -Driver. Disponíveis: $([string]::Join(', ', $drivers))"
    } else {
      if (-not (Get-PrinterPort -Name $ArquivoTrabalho -ErrorAction SilentlyContinue)) {
        Add-PrinterPort -Name $ArquivoTrabalho -ErrorAction Stop
        Ok "Porta local criada: $ArquivoTrabalho"
      }
      Add-Printer -Name $ImpressoraArquivo -DriverName $Driver -PortName $ArquivoTrabalho -ErrorAction Stop
      Ok "Impressora criada: $ImpressoraArquivo (driver '$Driver' -> arquivo)"
    }
  }
} catch {
  Fail "Não foi possível preparar a impressora de arquivo: $($_.Exception.Message)"
}

# ------------------------- 4. configuração do agente -------------------------

Titulo "4. Configuração do agente (agente.config.json)"
if (-not $Token) {
  $seguro = Read-Host "Informe o token do agente (ETQ_AGENT_TOKEN do servidor)"
  $Token = $seguro.Trim()
}
if (-not $Token) {
  Fail "Token não informado; a importação automática não vai funcionar."
} else {
  $cfg = [ordered]@{
    servidor           = $Servidor.TrimEnd("/")
    token              = $Token
    intervaloSegundos  = 10
    linguagemSaida     = $LinguagemSaida
    diretorioTrabalho  = $Pasta
    barTender          = $BarTender
    impressoraSaida    = $ImpressoraArquivo
    barTenderArgumentos = '/F="{arquivo}" /PRN="{impressora}" /P /AF="{saida}"'
  }
  $destinoCfg = Join-Path $raiz "agente.config.json"
  ($cfg | ConvertTo-Json) | Set-Content -Path $destinoCfg -Encoding UTF8
  Ok "Gravado: $destinoCfg"
}

# ------------------------------ 5. servidor/token ----------------------------

Titulo "5. Servidor e token"
if ($Token) {
  try {
    $r = Invoke-RestMethod -Uri "$($Servidor.TrimEnd('/'))/etiquetas/api/agente/jobs" `
      -Headers @{ "X-Agente-Token" = $Token } -TimeoutSec 20
    Ok "Servidor respondeu ($(@($r.jobs).Count) conversões pendentes)."
  } catch {
    Fail "Servidor/token: $($_.Exception.Message)"
  }
}

# --------------------------- 6. scripts necessários --------------------------

Titulo "6. Scripts ao lado desta preparação"
function Achar([string[]]$nomes) {
  foreach ($n in $nomes) {
    $c = Join-Path $raiz $n
    if (Test-Path $c) { return $c }
  }
  return ""
}
$scriptColetor = Achar @("coletor-btw.ps1", "coletor.ps1")
$scriptAgente  = Achar @("etiquetas-agente.ps1", "agente.ps1")
$scriptDiag    = Achar @("diagnostico.ps1")
if ($scriptColetor) { Ok "Coletor: $(Split-Path $scriptColetor -Leaf)" } else { Warn "Coletor não encontrado nesta pasta." }
if ($scriptAgente)  { Ok "Agente:  $(Split-Path $scriptAgente -Leaf)" }  else { Warn "Agente de impressão não encontrado nesta pasta." }
if ($scriptDiag)    { Ok "Diagnóstico: $(Split-Path $scriptDiag -Leaf)" }

# ------------------------------ 7. tarefas -----------------------------------

if ($CriarTarefas) {
  Titulo "7. Tarefas do Agendador (iniciar com o Windows)"
  $pwsh = (Get-Command pwsh -ErrorAction SilentlyContinue).Source
  if (-not $pwsh) { $pwsh = (Get-Command powershell -ErrorAction SilentlyContinue).Source }
  $usuario = "$env:USERDOMAIN\$env:USERNAME"

  function CriarTarefa([string]$nome, [string]$arquivo) {
    if (-not $arquivo) { Warn "Sem script para a tarefa '$nome'."; return }
    try {
      $acao = New-ScheduledTaskAction -Execute $pwsh -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$arquivo`""
      $gatilho = New-ScheduledTaskTrigger -AtLogOn -User $usuario
      $config = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -Hidden
      Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilho -Settings $config `
        -Description "Etiquetas Apinil" -Force | Out-Null
      Ok "Tarefa criada: $nome"
    } catch {
      Fail "Tarefa '$nome': $($_.Exception.Message)"
    }
  }
  CriarTarefa "Etiquetas - Coletor (.btw)" $scriptColetor
  CriarTarefa "Etiquetas - Agente (impressao)" $scriptAgente
} else {
  Titulo "7. Tarefas do Agendador"
  Warn "Não criadas (use -CriarTarefas para criar as tarefas de início automático)."
}

# ------------------------------- 8. diagnóstico ------------------------------

if ($scriptDiag) {
  Titulo "8. Diagnóstico"
  try { & $pwsh -NoProfile -ExecutionPolicy Bypass -File $scriptDiag -Config (Join-Path $raiz "agente.config.json") }
  catch { Warn "Diagnóstico não pôde ser executado: $($_.Exception.Message)" }
}

Titulo "Resumo"
if ($falhas -eq 0) {
  Write-Host "Estação pronta." -ForegroundColor Green
  Write-Host "  1) Rode o coletor:  $scriptColetor" -ForegroundColor DarkGray
  Write-Host "  2) Rode o agente:   $scriptAgente" -ForegroundColor DarkGray
  Write-Host "  3) No BarTender: abrir a .btw -> Ctrl+P -> $ImpressoraArquivo -> Enter" -ForegroundColor DarkGray
} else {
  Write-Host "$falhas item(ns) com problema; corrija e rode de novo." -ForegroundColor Red
}
