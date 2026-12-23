<#
  Coletor de etiquetas BarTender (.btw/.lbl) convertidas.

  Fica rodando em segundo plano. Sempre que você imprimir uma etiqueta do
  BarTender na impressora de arquivo (ETQ-Arquivo), este coletor:
    1. salva o código gerado (EPL/ZPL) com o nome da etiqueta; e
    2. envia a etiqueta para o sistema (importação automática).

  Assim o fluxo fica: abrir o .btw -> Ctrl+P -> Enviar -> já aparece no sistema.

  O servidor e o token são lidos do `agente.config.json` (mesma pasta).
  Sem token, o coletor apenas salva os arquivos (sem importar).

  Uso:
    pwsh -File coletor-btw.ps1
    pwsh -File coletor-btw.ps1 -Extensao zpl -NaoImportar

  Prepare uma vez a impressora de arquivo (ver VALIDACAO.md):
    Add-PrinterPort -Name "C:\apinil-etiquetas\atual.prn"
    Add-Printer -Name "ETQ-Arquivo" -DriverName "ELGIN L42PRO FULL" -PortName "C:\apinil-etiquetas\atual.prn"
#>
#Requires -Version 5.1
[CmdletBinding()]
param(
  [string]$Saida = "C:\apinil-etiquetas\convertidas",
  [string]$Trabalho = "C:\apinil-etiquetas\atual.prn",
  [ValidateSet("epl", "zpl")][string]$Extensao = "epl",
  [string]$Config = (Join-Path $PSScriptRoot "agente.config.json"),
  [switch]$NaoImportar,
  [int]$IntervaloMs = 800
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Path $Saida -Force | Out-Null

$servidor = ""
$token = ""
if ((Test-Path $Config) -and -not $NaoImportar) {
  try {
    $cfg = Get-Content -Raw -Encoding UTF8 $Config | ConvertFrom-Json
    $servidor = ([string]$cfg.servidor).TrimEnd("/")
    $token = [string]$cfg.token
  } catch {
    Write-Host "Aviso: não consegui ler $Config ($($_.Exception.Message))." -ForegroundColor Yellow
  }
}
$importar = ((-not $NaoImportar) -and $servidor -and $token)

function NomeDaEtiqueta {
  $p = Get-Process BarTend -ErrorAction SilentlyContinue |
    Where-Object { $_.MainWindowTitle } | Select-Object -First 1
  if ($p -and $p.MainWindowTitle -match "\[(.+?)\]") {
    return [IO.Path]::GetFileNameWithoutExtension($Matches[1])
  }
  return ""
}

function Sanear([string]$nome) {
  $invalidos = [IO.Path]::GetInvalidFileNameChars() -join ""
  (($nome.ToCharArray() | ForEach-Object { if ($invalidos.Contains($_)) { "_" } else { $_ } }) -join "").Trim()
}

Write-Host "Coletor ativo." -ForegroundColor Green
Write-Host "  Observando: $Trabalho" -ForegroundColor DarkGray
Write-Host "  Salvando em: $Saida  (.$Extensao)" -ForegroundColor DarkGray
if ($importar) {
  Write-Host "  Importando para: $servidor (automático)" -ForegroundColor Green
} else {
  Write-Host "  Importação automática DESLIGADA (salva só localmente)." -ForegroundColor Yellow
}
Write-Host "  Imprima as etiquetas no BarTender (Ctrl+P -> ETQ-Arquivo). Ctrl+C para sair." -ForegroundColor DarkGray
Write-Host ""

$ultimo = if (Test-Path $Trabalho) { (Get-Item $Trabalho).LastWriteTimeUtc.Ticks } else { 0 }

while ($true) {
  Start-Sleep -Milliseconds $IntervaloMs
  if (-not (Test-Path $Trabalho)) { continue }
  $item = Get-Item $Trabalho
  if ($item.Length -eq 0 -or $item.LastWriteTimeUtc.Ticks -eq $ultimo) { continue }

  # espera o arquivo estabilizar (a impressora pode gravar em partes)
  Start-Sleep -Milliseconds 700
  $item = Get-Item $Trabalho
  $ultimo = $item.LastWriteTimeUtc.Ticks

  $nome = NomeDaEtiqueta
  if (-not $nome) { $nome = "etiqueta-" + (Get-Date -Format "yyyyMMdd-HHmmss") }
  $destino = Join-Path $Saida ((Sanear $nome) + "." + $Extensao)

  try {
    Copy-Item $Trabalho $destino -Force
    $conteudo = Get-Content -LiteralPath $destino -Raw -Encoding UTF8
    $parece = if ($Extensao -eq "zpl") { $conteudo.StartsWith("^XA") } else { $conteudo -match "(?m)^\s*(N|I|q|Q|GW|A|B|b|X|LO|P)" }
    $marca = if ($parece) { "OK" } else { "CONFIRA (não parece $($Extensao.ToUpper()))" }
    Write-Host ("{0}  {1}  ({2} bytes)  {3}" -f (Get-Date -Format "HH:mm:ss"), [IO.Path]::GetFileName($destino), $item.Length, $marca) -ForegroundColor $(if ($parece) { "Green" } else { "Yellow" })
  } catch {
    Write-Host ("erro ao salvar: " + $_.Exception.Message) -ForegroundColor Red
    continue
  }

  if ($importar) {
    try {
      $b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes($destino))
      $corpo = @{ nome = $nome; linguagem = $Extensao; conteudo_base64 = $b64 } | ConvertTo-Json -Compress
      $r = Invoke-RestMethod -Uri "$servidor/etiquetas/api/agente/importar" -Method Post `
        -Headers @{ "X-Agente-Token" = $token } -ContentType "application/json" -Body $corpo -TimeoutSec 60
      Write-Host ("      -> no sistema: $($r.acao), id $($r.id), $($r.campos) campo(s)") -ForegroundColor Green
    } catch {
      Write-Host ("      -> falha ao importar: " + $_.Exception.Message) -ForegroundColor Red
    }
  }
}
