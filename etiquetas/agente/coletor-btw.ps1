<#
  Coletor de etiquetas BarTender (.btw/.lbl) convertidas.

  Fica rodando em segundo plano. Sempre que você imprimir uma etiqueta do
  BarTender na impressora de arquivo (ETQ-Arquivo), este coletor salva o código
  gerado (EPL/ZPL) com o nome da etiqueta, pronto para importar no sistema.

  Fluxo do dia a dia:
    1. Deixe este coletor rodando (uma vez).
    2. Abra a etiqueta .btw no BarTender e imprima (Ctrl+P -> ETQ-Arquivo -> Enter).
    3. O arquivo aparece em C:\apinil-etiquetas\convertidas\<nome>.epl.

  Uso:
    pwsh -File coletor-btw.ps1
    pwsh -File coletor-btw.ps1 -Extensao zpl -Saida "C:\apinil-etiquetas\convertidas-zpl"
#>
#Requires -Version 5.1
[CmdletBinding()]
param(
  [string]$Saida = "C:\apinil-etiquetas\convertidas",
  [string]$Trabalho = "C:\apinil-etiquetas\atual.prn",
  [ValidateSet("epl", "zpl")][string]$Extensao = "epl",
  [int]$IntervaloMs = 800
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Path $Saida -Force | Out-Null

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
    $parece = if ($Extensao -eq "zpl") { $conteudo.StartsWith("^XA") } else { $conteudo -match "^\s*[Nn]" }
    $marca = if ($parece) { "OK" } else { "CONFIRA (não parece $($Extensao.ToUpper()))" }
    Write-Host ("{0}  {1}  ({2} bytes)  {3}" -f (Get-Date -Format "HH:mm:ss"), [IO.Path]::GetFileName($destino), $item.Length, $marca) -ForegroundColor $(if ($parece) { "Green" } else { "Yellow" })
  } catch {
    Write-Host ("erro ao salvar: " + $_.Exception.Message) -ForegroundColor Red
  }
}
