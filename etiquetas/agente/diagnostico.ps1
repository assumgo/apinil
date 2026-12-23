<#
  Diagnóstico do agente local do módulo Etiquetas (Windows).

  Confere, sem imprimir nada: configuração, alcance do servidor, token,
  caminho do BarTender, impressora de saída e impressoras locais, além dos
  trabalhos pendentes (conversões e impressões).

  Uso:
    pwsh -File diagnostico.ps1
    pwsh -File diagnostico.ps1 -Config .\agente.config.json
#>
#Requires -Version 5.1
[CmdletBinding()]
param(
  [string]$Config = (Join-Path $PSScriptRoot "agente.config.json")
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Continue"

$falhas = 0
function Ok([string]$m)   { Write-Host "  [OK]  $m" -ForegroundColor Green }
function Warn([string]$m) { Write-Host "  [!]   $m" -ForegroundColor Yellow }
function Fail([string]$m) { Write-Host "  [X]   $m" -ForegroundColor Red; $script:falhas++ }
function Titulo([string]$m) { Write-Host ""; Write-Host $m -ForegroundColor Cyan }

function Get-ImpressorasLocais {
  if (Get-Command Get-Printer -ErrorAction SilentlyContinue) {
    return @(Get-Printer -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
  }
  return @(Get-CimInstance Win32_Printer -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
}

Titulo "1. Configuração"
if (-not (Test-Path $Config)) {
  Fail "Arquivo de configuração não encontrado: $Config"
  Write-Host "      Copie agente.config.example.json para agente.config.json." -ForegroundColor DarkGray
  exit 1
}
$cfg = Get-Content -Raw -Encoding UTF8 $Config | ConvertFrom-Json
Ok "Configuração lida: $Config"

$servidor = ([string]$cfg.servidor).TrimEnd("/")
$token = [string]$cfg.token
$headers = @{ "X-Agente-Token" = $token }

if ($servidor) { Ok "Servidor: $servidor" } else { Fail "Campo 'servidor' vazio." }
if ($token)    { Ok "Token: definido" }      else { Warn "Campo 'token' vazio (o agente dependerá de sessão de usuário)." }

Titulo "2. Servidor"
try {
  $h = Invoke-RestMethod -Uri "$servidor/etiquetas/healthz" -TimeoutSec 15
  Ok "healthz: versão $($h.versao)"
} catch {
  Fail "Não foi possível falar com $servidor ($($_.Exception.Message))."
}

Titulo "3. Token (fila do agente)"
try {
  $jobs = Invoke-RestMethod -Uri "$servidor/etiquetas/api/agente/jobs" -Headers $headers -TimeoutSec 20
  Ok "Conversões pendentes: $(@($jobs.jobs).Count)"
  foreach ($j in @($jobs.jobs)) { Write-Host "      - #$($j.id) $($j.nome) ($($j.arquivo_nome))" -ForegroundColor DarkGray }
} catch {
  Fail "Fila de conversão: $($_.Exception.Message) (token inválido ou serviço sem ETQ_AGENT_TOKEN)."
}
try {
  $imp = Invoke-RestMethod -Uri "$servidor/etiquetas/api/agente/impressao" -Headers $headers -TimeoutSec 20
  Ok "Impressões pendentes: $(@($imp.trabalhos).Count)"
  foreach ($t in @($imp.trabalhos)) {
    Write-Host "      - #$($t.id) $($t.impressora) -> '$($t.nome_local)' ($($t.linguagem))" -ForegroundColor DarkGray
  }
} catch {
  Fail "Fila de impressão: $($_.Exception.Message)."
}

Titulo "4. BarTender"
if ($cfg.barTender) {
  if (Test-Path ([string]$cfg.barTender)) { Ok "Encontrado: $($cfg.barTender)" }
  else { Fail "Não encontrado: $($cfg.barTender)" }
} else {
  Warn "Campo 'barTender' vazio (necessário para converter .btw/.lbl)."
}

Titulo "5. Impressoras locais"
$locais = Get-ImpressorasLocais
if ($locais.Count) { Ok "$($locais.Count) impressora(s): $([string]::Join(', ', $locais))" }
else { Warn "Nenhuma impressora encontrada no Windows." }

if ($cfg.impressoraSaida) {
  if ($locais -contains [string]$cfg.impressoraSaida) { Ok "Saída de conversão existe: $($cfg.impressoraSaida)" }
  else { Fail "Impressora de saída '$($cfg.impressoraSaida)' não existe no Windows." }
}

Titulo "Resumo"
if ($falhas -eq 0) { Write-Host "Tudo certo. Pode rodar o agente." -ForegroundColor Green }
else { Write-Host "$falhas item(ns) com problema. Corrija antes de rodar o agente." -ForegroundColor Red }
exit $falhas
