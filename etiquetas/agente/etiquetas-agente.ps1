<#
  Agente local do módulo Etiquetas (Windows).

  Roda na máquina Windows que tem o BarTender UltraLite e os drivers
  Zebra/Elgin. Ele cuida de duas filas do servidor:

    1. Conversão de etiquetas .btw / .lbl  -> ZPL/EPL (via BarTender "imprimir em arquivo").
    2. Impressão USB  -> envia o ZPL/EPL cru para a impressora local.

  As impressoras de REDE são enviadas direto pelo servidor (TCP 9100) e não
  passam por aqui.

  Uso:
    pwsh -File etiquetas-agente.ps1 -Config .\agente.config.json

  Para rodar sozinho, crie uma tarefa no Agendador de Tarefas do Windows
  ("Ao iniciar o computador") apontando para este script.
#>
#Requires -Version 5.1
[CmdletBinding()]
param(
  [string]$Config = (Join-Path $PSScriptRoot "agente.config.json")
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if (-not (Test-Path $Config)) {
  throw "Configuração não encontrada: $Config (copie agente.config.example.json)."
}
$cfg = Get-Content -Raw -Encoding UTF8 $Config | ConvertFrom-Json

$servidor = ([string]$cfg.servidor).TrimEnd("/")
$token = [string]$cfg.token
$intervalo = if ($cfg.intervaloSegundos) { [int]$cfg.intervaloSegundos } else { 10 }
$linguagemSaida = if ($cfg.linguagemSaida) { [string]$cfg.linguagemSaida } else { "zpl" }
$dirTrabalho = if ($cfg.diretorioTrabalho) { [string]$cfg.diretorioTrabalho } else { Join-Path $env:TEMP "apinil-etiquetas" }
if (-not (Test-Path $dirTrabalho)) { New-Item -ItemType Directory -Path $dirTrabalho -Force | Out-Null }

$headers = @{ "X-Agente-Token" = $token }

function Write-Log([string]$msg) {
  Write-Host ("{0}  {1}" -f (Get-Date -Format "s"), $msg)
}

function Invoke-Api([string]$metodo, [string]$caminho, $corpo) {
  $params = @{
    Uri         = "$servidor/etiquetas/api$caminho"
    Method      = $metodo
    Headers     = $headers
    TimeoutSec  = 30
    UseBasicParsing = $true
  }
  if ($null -ne $corpo) {
    $params.ContentType = "application/json"
    $params.Body = ($corpo | ConvertTo-Json -Depth 8 -Compress)
  }
  Invoke-RestMethod @params
}

# ---------------------------------------------------------------- impressão USB

Add-Type -Namespace Win32 -Name Spool -MemberDefinition @'
[StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
public struct DOCINFOW {
  [MarshalAs(UnmanagedType.LPWStr)] public string pDocName;
  [MarshalAs(UnmanagedType.LPWStr)] public string pOutputFile;
  [MarshalAs(UnmanagedType.LPWStr)] public string pDataType;
}
[DllImport("winspool.drv", CharSet = CharSet.Unicode, SetLastError = true)]
public static extern bool OpenPrinter(string src, out IntPtr hPrinter, IntPtr pd);
[DllImport("winspool.drv", SetLastError = true)]
public static extern bool ClosePrinter(IntPtr hPrinter);
[DllImport("winspool.drv", CharSet = CharSet.Unicode, SetLastError = true)]
public static extern bool StartDocPrinter(IntPtr hPrinter, int level, ref DOCINFOW di);
[DllImport("winspool.drv", SetLastError = true)]
public static extern bool EndDocPrinter(IntPtr hPrinter);
[DllImport("winspool.drv", SetLastError = true)]
public static extern bool StartPagePrinter(IntPtr hPrinter);
[DllImport("winspool.drv", SetLastError = true)]
public static extern bool EndPagePrinter(IntPtr hPrinter);
[DllImport("winspool.drv", SetLastError = true)]
public static extern bool WritePrinter(IntPtr hPrinter, IntPtr pBytes, int dwCount, out int dwWritten);
'@

function Send-RawToPrinter([string]$impressora, [byte[]]$bytes) {
  $h = [IntPtr]::Zero
  if (-not [Win32.Spool]::OpenPrinter($impressora, [ref]$h, [IntPtr]::Zero)) {
    throw "Não foi possível abrir a impressora '$impressora'."
  }
  try {
    $di = New-Object Win32.Spool+DOCINFOW
    $di.pDocName = "Apinil Etiquetas"
    $di.pDataType = "RAW"
    if (-not [Win32.Spool]::StartDocPrinter($h, 1, [ref]$di)) { throw "StartDocPrinter falhou." }
    [void][Win32.Spool]::StartPagePrinter($h)
    $ptr = [Runtime.InteropServices.Marshal]::AllocHGlobal($bytes.Length)
    try {
      [Runtime.InteropServices.Marshal]::Copy($bytes, 0, $ptr, $bytes.Length)
      $escrito = 0
      if (-not [Win32.Spool]::WritePrinter($h, $ptr, $bytes.Length, [ref]$escrito)) {
        throw "WritePrinter falhou."
      }
    } finally {
      [Runtime.InteropServices.Marshal]::FreeHGlobal($ptr)
    }
    [void][Win32.Spool]::EndPagePrinter($h)
    [void][Win32.Spool]::EndDocPrinter($h)
  } finally {
    [void][Win32.Spool]::ClosePrinter($h)
  }
}

# ---------------------------------------------------------------- conversão .btw

function Convert-Label($job) {
  if (-not $cfg.barTender) {
    throw "BarTender não configurado (campo 'barTender' no agente.config.json)."
  }
  $origem = Join-Path $dirTrabalho ([string]$job.arquivo_nome)
  Invoke-WebRequest -Uri "$servidor/etiquetas/api/agente/jobs/$($job.id)/arquivo" `
    -Headers $headers -OutFile $origem -UseBasicParsing

  $saida = [IO.Path]::ChangeExtension($origem, $linguagemSaida)
  if (Test-Path $saida) { Remove-Item $saida -Force }

  # O BarTender UltraLite não tem API; usamos a linha de comando para "imprimir
  # em arquivo". A impressora de saída precisa estar apontada para um arquivo
  # (porta FILE:) com o driver da Zebra/Elgin, para o arquivo sair em ZPL/EPL.
  $argumentos = ([string]$cfg.barTenderArgumentos).
    Replace("{arquivo}", $origem).
    Replace("{saida}", $saida).
    Replace("{impressora}", ([string]$cfg.impressoraSaida))
  Start-Process -FilePath ([string]$cfg.barTender) -ArgumentList $argumentos -Wait -NoNewWindow

  if (-not (Test-Path $saida)) {
    throw "A conversão não gerou o arquivo $saida (confira barTenderArgumentos/impressoraSaida)."
  }
  return (Get-Content -Raw -Encoding UTF8 $saida)
}

# ---------------------------------------------------------------- laço principal

Write-Log "Agente iniciado. Servidor: $servidor · intervalo: ${intervalo}s · saída: $linguagemSaida"

while ($true) {
  # Conversões pendentes
  try {
    $resposta = Invoke-Api "GET" "/agente/jobs" $null
    foreach ($job in @($resposta.jobs)) {
      try {
        $codigo = Convert-Label $job
        $corpo = @{ status = "ok"; mensagem = "Convertido pelo agente local ($linguagemSaida)." }
        $corpo[$linguagemSaida] = $codigo
        [void](Invoke-Api "POST" "/agente/jobs/$($job.id)" $corpo)
        Write-Log "convertido: $($job.nome)"
      } catch {
        [void](Invoke-Api "POST" "/agente/jobs/$($job.id)" @{ status = "erro"; mensagem = "$($_.Exception.Message)" })
        Write-Log "erro na conversão de '$($job.nome)': $($_.Exception.Message)"
      }
    }
  } catch {
    Write-Log "fila de conversão indisponível: $($_.Exception.Message)"
  }

  # Impressões USB pendentes
  try {
    $resposta = Invoke-Api "GET" "/agente/impressao" $null
    foreach ($t in @($resposta.trabalhos)) {
      try {
        $bytes = [Convert]::FromBase64String([string]$t.payload_base64)
        Send-RawToPrinter ([string]$t.nome_local) $bytes
        [void](Invoke-Api "POST" "/agente/impressao/$($t.id)" @{ status = "ok"; mensagem = "Impresso em $($t.nome_local)." })
        Write-Log "impresso: $($t.impressora) ($($t.quantidade) etiqueta(s))"
      } catch {
        [void](Invoke-Api "POST" "/agente/impressao/$($t.id)" @{ status = "erro"; mensagem = "$($_.Exception.Message)" })
        Write-Log "erro ao imprimir em '$($t.nome_local)': $($_.Exception.Message)"
      }
    }
  } catch {
    Write-Log "fila de impressão indisponível: $($_.Exception.Message)"
  }

  Start-Sleep -Seconds $intervalo
}
