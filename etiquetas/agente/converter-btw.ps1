<#
  Conversor assistido de etiquetas BarTender (.btw / .lbl) para código de
  impressora (EPL/ZPL).

  Por que assistido? O BarTender UltraLite não aceita linha de comando nem
  automação. Então este script abre cada etiqueta no BarTender e espera você
  pressionar Ctrl+P e Enter (a impressão vai para uma impressora cujo porto é
  um ARQUIVO). O script captura o arquivo gerado e salva com o nome da etiqueta.

  Preparo necessário (feito uma vez):
    - Impressora "ETQ-Arquivo" com o driver da Elgin/Zebra e porta local para
      um arquivo (o script confere se ela existe).

  Uso:
    # uma etiqueta
    pwsh -File converter-btw.ps1 -Arquivo "C:\EtiquetasBTW\Acido Latico.btw"

    # todas de uma pasta (uma por vez, você confirma cada uma)
    pwsh -File converter-btw.ps1 -Pasta "C:\EtiquetasBTW"

  Depois, importe os arquivos gerados em: sistema -> Importar -> Enviar arquivo.
#>
#Requires -Version 5.1
[CmdletBinding(DefaultParameterSetName = "Arquivo")]
param(
  [Parameter(ParameterSetName = "Arquivo", Mandatory = $true)]
  [string]$Arquivo,

  [Parameter(ParameterSetName = "Pasta", Mandatory = $true)]
  [string]$Pasta,

  [string]$Saida = "C:\apinil-etiquetas\convertidas",
  [string]$Impressora = "ETQ-Arquivo",
  [string]$Trabalho = "C:\apinil-etiquetas\atual.prn",
  [ValidateSet("epl", "zpl")][string]$Extensao = "epl",
  [int]$TempoLimiteSegundos = 90,
  [switch]$IncluirSubpastas
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$BT = "C:\Program Files (x86)\Seagull\BarTender UltraLite\BarTend.exe"

function Escrever([string]$texto, [string]$cor = "Gray") {
  Write-Host $texto -ForegroundColor $cor
}

function Sanear([string]$nome) {
  $invalidos = [IO.Path]::GetInvalidFileNameChars() -join ""
  $limpo = ($nome.ToCharArray() | ForEach-Object { if ($invalidos.Contains($_)) { "_" } else { $_ } }) -join ""
  return $limpo.Trim()
}

# ------------------------------- preparação -------------------------------

if (-not (Test-Path $BT)) {
  Escrever "BarTender não encontrado em: $BT" "Red"; exit 1
}
if (-not (Get-Printer -Name $Impressora -ErrorAction SilentlyContinue)) {
  Escrever "A impressora '$Impressora' não existe." "Red"
  Escrever "Crie uma impressora com o driver da Elgin/Zebra e porta local para '$Trabalho'." "Yellow"
  exit 1
}
New-Item -ItemType Directory -Path $Saida -Force | Out-Null
New-Item -ItemType Directory -Path (Split-Path $Trabalho) -Force | Out-Null

if ($PSCmdlet.ParameterSetName -eq "Arquivo") {
  $lista = @(Get-Item -LiteralPath $Arquivo)
} else {
  $lista = @(Get-ChildItem -LiteralPath $Pasta -Filter *.btw -File -Recurse:$IncluirSubpastas) +
           @(Get-ChildItem -LiteralPath $Pasta -Filter *.lbl -File -Recurse:$IncluirSubpastas)
}

if (-not $lista -or $lista.Count -eq 0) { Escrever "Nenhuma etiqueta encontrada." "Yellow"; exit 1 }

# deixa a impressora-arquivo como padrão durante a conversão
$padraoAntes = (Get-CimInstance Win32_Printer -Filter "Default=True" | Select-Object -First 1).Name
$alvo = Get-CimInstance Win32_Printer -Filter "Name='$Impressora'"
if ($alvo -and $padraoAntes -ne $Impressora) {
  Invoke-CimMethod -InputObject $alvo -MethodName SetDefaultPrinter | Out-Null
}

Escrever ""
Escrever "Conversão assistida — $($lista.Count) etiqueta(s)" "Cyan"
Escrever "Impressora de saída: $Impressora  ->  $Trabalho" "DarkGray"
Escrever "Salvando em: $Saida" "DarkGray"
Escrever ""

$convertidas = 0
$falhas = 0

try {
  $i = 0
  foreach ($item in $lista) {
    $i++
    $nome = [IO.Path]::GetFileNameWithoutExtension($item.Name)
    $destino = Join-Path $Saida ((Sanear $nome) + "." + $Extensao)

    Escrever "[$i/$($lista.Count)] $($item.Name)" "Cyan"
    if (Test-Path $destino) { Escrever "   já convertida (existe $([IO.Path]::GetFileName($destino))); pulando." "DarkGray"; continue }

    Remove-Item $Trabalho -ErrorAction SilentlyContinue
    Get-Process BarTend -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Milliseconds 600

    Start-Process -FilePath $BT -ArgumentList "/F=`"$($item.FullName)`""

    # espera a janela do BarTender abrir com esta etiqueta
    $janela = $null
    $limite = (Get-Date).AddSeconds(45)
    while ((Get-Date) -lt $limite) {
      $p = Get-Process BarTend -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle } | Select-Object -First 1
      if ($p -and $p.MainWindowTitle -like "*$nome*") { $janela = $p; break }
      Start-Sleep -Milliseconds 500
    }
    if (-not $janela) { Escrever "   não consegui abrir no BarTender." "Red"; $falhas++; continue }

    Start-Sleep -Seconds 2
    Escrever "   -> No BarTender: pressione Ctrl+P e depois Enter (imprimindo em '$Impressora')." "Yellow"

    $limite = (Get-Date).AddSeconds($TempoLimiteSegundos)
    $tamanho = -1
    $estavel = 0
    while ((Get-Date) -lt $limite) {
      if (Test-Path $Trabalho) {
        $atual = (Get-Item $Trabalho).Length
        if ($atual -gt 0 -and $atual -eq $tamanho) { $estavel++; if ($estavel -ge 2) { break } }
        else { $estavel = 0; $tamanho = $atual }
      }
      Start-Sleep -Milliseconds 700
    }

    if (-not (Test-Path $Trabalho) -or (Get-Item $Trabalho).Length -eq 0) {
      Escrever "   tempo esgotado: nada foi gerado." "Red"; $falhas++
      Get-Process BarTend -ErrorAction SilentlyContinue | Stop-Process -Force
      continue
    }

    Copy-Item $Trabalho $destino -Force
    $conteudo = Get-Content -LiteralPath $destino -Raw -Encoding UTF8
    $parece = if ($Extensao -eq "zpl") { $conteudo.StartsWith("^XA") } else { $conteudo -match "^\s*[Nn]" }
    if ($parece) {
      Escrever "   ok -> $([IO.Path]::GetFileName($destino)) ($((Get-Item $destino).Length) bytes)" "Green"
      $convertidas++
    } else {
      Escrever "   gerado, mas NÃO parece $($Extensao.ToUpper()) — confira o driver da '$Impressora'." "Yellow"
      $convertidas++
    }

    Get-Process BarTend -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Milliseconds 500
  }
} finally {
  Get-Process BarTend -ErrorAction SilentlyContinue | Stop-Process -Force
  if ($padraoAntes -and $padraoAntes -ne $Impressora) {
    $ant = Get-CimInstance Win32_Printer -Filter "Name='$padraoAntes'" -ErrorAction SilentlyContinue
    if ($ant) { Invoke-CimMethod -InputObject $ant -MethodName SetDefaultPrinter | Out-Null }
  }
}

Escrever ""
Escrever "Convertidas: $convertidas   Falhas: $falhas" "Cyan"
Escrever "Arquivos em: $Saida" "DarkGray"
Escrever "Importe no sistema: Importar -> Enviar arquivo." "DarkGray"
