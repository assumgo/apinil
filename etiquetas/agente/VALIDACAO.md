# Validação do agente local (Windows)

Roteiro para validar, numa máquina Windows com **BarTender** e impressoras **Zebra/Elgin**,
as duas funções do agente: **conversão `.btw`/`.lbl` → ZPL/EPL** e **impressão USB**.

> Enquanto não houver impressora/BarTender, esta validação fica pendente. O resto do
> módulo (designer, tags, importação ZPL/EPL, impressão de rede) já está testado.

---

## Instalação rápida (recomendada)

Numa máquina que vai converter/imprimir (com o BarTender e os drivers já instalados),
rode **como Administrador**, na pasta dos scripts:

```powershell
.\preparar-estacao.ps1 -Token "SEU_TOKEN"
.\preparar-estacao.ps1 -Token "SEU_TOKEN" -CriarTarefas          # + início automático
.\preparar-estacao.ps1 -Token "SEU_TOKEN" -Driver "ZDesigner ZT230 (203 dpi)" -LinguagemSaida zpl
```

O script faz tudo:

1. cria as pastas de trabalho;
2. cria a **impressora que grava em arquivo** (`ETQ-Arquivo`);
3. grava o **`agente.config.json`** (servidor + token) ao lado dos scripts;
4. **testa** o servidor e o token;
5. (com `-CriarTarefas`) cria as **tarefas do Agendador** do coletor e do agente;
6. roda o **diagnóstico** no fim.

O `-Token` é o `ETQ_AGENT_TOKEN` configurado no servidor.

## 0. Pré-requisitos

- Windows 10/11 com **PowerShell 5.1+** (`pwsh` ou `powershell`).
- **BarTender** instalado (UltraLite ou superior).
- **Drivers** Zebra e Elgin instalados (as impressoras aparecem em *Configurações → Impressoras*).
- Acesso à internet/rede até o servidor (ex.: `https://fin.apinil.com`).

---

## 1. Preparar a impressora de saída em arquivo

A conversão funciona assim: o BarTender "imprime" a etiqueta numa impressora cujo
**driver é o da Zebra/Elgin** e cujo **porto é um arquivo**. O arquivo sai em ZPL/EPL.

1. *Configurações → Bluetooth e dispositivos → Impressoras e scanners → Adicionar impressora*.
2. Escolha **"Adicionar uma impressora local ou de rede manualmente"**.
3. **Usar uma porta existente** → **Porta de arquivo (FILE:)** (ou crie uma porta local apontando para `C:\apinil-etiquetas\saida.prn`).
4. Driver: **ZDesigner** (Zebra) para saída ZPL, ou o driver **Elgin** para saída EPL2.
5. Nomeie, por exemplo, **`ZDesigner - Arquivo`** (ZPL) ou **`Elgin - Arquivo`** (EPL).

> Cada vez que o BarTender imprime nessa impressora, o Windows pede o nome do arquivo —
> é o que a linha de comando abaixo automatiza com `/AF` ou redirecionando o porto.

---

## 2. Descobrir o caminho do BarTender

```powershell
Get-ChildItem "C:\Program Files*\Seagull\BarTender Suite\BarTend.exe" -ErrorAction SilentlyContinue |
  Select-Object -ExpandProperty FullName
```

Use o caminho encontrado em `barTender` no `agente.config.json`.

---

## 3. Testar a linha de comando do BarTender

A linha de comando varia com a **edição**. Confirme o que a sua instalação aceita:

```powershell
& "C:\Program Files (x86)\Seagull\BarTender Suite\BarTend.exe" /?
```

Tente uma conversão manual (troque os caminhos):

```powershell
$bt   = "C:\Program Files (x86)\Seagull\BarTender Suite\BarTend.exe"
$btw  = "C:\apinil-etiquetas\teste.btw"
$prn  = "ZDesigner - Arquivo"
$saida = "C:\apinil-etiquetas\teste.zpl"

& $bt /F="$btw" /PRN="$prn" /P /AF="$saida" /X
Get-Content -Raw $saida   # deve conter ^XA ... ^XZ
```

- Se o arquivo sair com `^XA ... ^XZ` → **ZPL ok** (driver Zebra).
- Se sair com `N ... P1` → **EPL2 ok** (driver Elgin).

**Se a edição não aceitar linha de comando** (o UltraLite pode não suportar automação):
abra o `.btw` no BarTender e use *Imprimir → imprimir em arquivo* uma vez para gerar o
padrão; depois ajuste `barTenderArgumentos` para o formato que a sua edição aceitar, ou
avise que a conversão automática precisará de outra estratégia.

---

## 4. Configurar o token no servidor

No `.env` do servidor (mesma pasta do `docker-compose.yml`):

```env
ETQ_AGENT_TOKEN=um-token-forte-e-unico
```

Reinicie o serviço:

```bash
cd /opt/apinil
sudo docker compose up -d etiquetas
```

> Sem `ETQ_AGENT_TOKEN`, o agente precisa de uma sessão de usuário com a permissão
> `etiquetas.importar` — o token é mais simples para rodar como tarefa do Windows.

---

## 5. Configurar o agente

```powershell
Copy-Item agente\agente.config.example.json agente\agente.config.json
notepad agente\agente.config.json
```

Campos:

| Campo | Exemplo | Observação |
|---|---|---|
| `servidor` | `https://fin.apinil.com` | sem barra no fim |
| `token` | `um-token-forte-e-unico` | igual ao `ETQ_AGENT_TOKEN` |
| `intervaloSegundos` | `10` | frequência de checagem |
| `linguagemSaida` | `zpl` ou `epl` | conforme o driver da impressora de saída |
| `diretorioTrabalho` | `C:\apinil-etiquetas` | arquivos temporários |
| `barTender` | `...\BarTend.exe` | caminho do passo 2 |
| `impressoraSaida` | `ZDesigner - Arquivo` | do passo 1 |
| `barTenderArgumentos` | `/F="{arquivo}" /PRN="{impressora}" /P /AF="{saida}"` | do passo 3 |

---

## 6. Rodar o diagnóstico

```powershell
pwsh -File agente\diagnostico.ps1
```

Ele confere: configuração, alcance do servidor, token, caminho do BarTender, impressora de
saída, impressoras locais e trabalhos pendentes. Corrija o que aparecer com ✖ antes de seguir.

---

## 7. Testar a conversão (`.btw` → ZPL/EPL)

1. No sistema, abra **Importar** e envie um arquivo **`.btw`** (ou `.lbl`).
2. Ele aparece em **Conversões** com status **pendente**.
3. Rode o agente:
   ```powershell
   pwsh -File agente\etiquetas-agente.ps1
   ```
4. Em alguns segundos o status muda para **ok** e a etiqueta fica editável no **Designer**
   (com os campos interpretados).
5. Confira em **Conversões** e no **Designer**.

## 8. Testar a impressão USB

1. Em **Impressoras**, cadastre a Elgin/Zebra com **conexão USB** e o **Nome local** exatamente
   como aparece em *Impressoras e scanners* do Windows.
2. Em **Imprimir**, escolha a etiqueta e essa impressora e clique em **Imprimir**
   (o status fica **pendente**).
3. O agente envia o ZPL/EPL cru para a impressora e marca **ok**.
4. O histórico (**Imprimir → Histórico**) deve mostrar **ok**.

## 9. Rodar sempre (Agendador de Tarefas)

1. *Agendador de Tarefas → Criar tarefa*.
2. **Geral**: "Executar estando o usuário conectado ou não" (se quiser sem sessão aberta).
3. **Disparadores**: *Ao inicializar* (ou *Ao fazer logon*).
4. **Ações**: programa `pwsh` (ou `powershell`), argumentos:
   ```
   -ExecutionPolicy Bypass -File "C:\caminho\etiquetas\agente\etiquetas-agente.ps1"
   ```
5. **Configurações**: marque "Reiniciar a tarefa se ela falhar".

## 10. Solução de problemas

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Diagnóstico: token inválido (401/403) | `token` ≠ `ETQ_AGENT_TOKEN` | iguale os valores e reinicie o serviço |
| Conversão fica **pendente** | agente não está rodando | rode o script e veja o log no console |
| Conversão **erro** | caminho do BarTender ou argumentos | refaça o passo 3 |
| Arquivo sai vazio/ilegível | driver errado na impressora de saída | use o driver Zebra (ZPL) ou Elgin (EPL) |
| Impressão USB **erro: não abriu a impressora** | `nome_local` diferente do Windows | copie o nome exato de *Impressoras e scanners* |
| Nada imprime, mas status **ok** | porta/driver da impressora local | teste imprimir uma página de teste no Windows |

## 11. Converter etiquetas `.btw` (BarTender)

O BarTender **UltraLite não aceita automação** (linha de comando e API são das
edições Automation/Enterprise). Por isso a conversão das `.btw` é **assistida**:
o script `converter-btw.ps1` abre cada etiqueta no BarTender e espera você
pressionar **Ctrl+P** e **Enter**. A impressão vai para uma impressora cujo
**porto é um arquivo**, e o script salva o código gerado.

**Preparo (uma vez):** impressora `ETQ-Arquivo` com o driver da Elgin/Zebra e
**porta local** apontando para `C:\apinil-etiquetas\atual.prn`:

```powershell
New-Item -ItemType Directory -Path "C:\apinil-etiquetas" -Force
Add-PrinterPort -Name "C:\apinil-etiquetas\atual.prn"
Add-Printer -Name "ETQ-Arquivo" -DriverName "ELGIN L42PRO FULL" -PortName "C:\apinil-etiquetas\atual.prn"
```

**Converter:**

```powershell
# uma etiqueta
pwsh -File agente\converter-btw.ps1 -Arquivo "C:\EtiquetasBTW\Acido Latico.btw"

# uma pasta inteira (uma por vez, você confirma cada uma)
pwsh -File agente\converter-btw.ps1 -Pasta "C:\EtiquetasBTW" -Saida "C:\apinil-etiquetas\convertidas"
```

Os arquivos saem em `C:\apinil-etiquetas\convertidas\<nome>.epl`. Depois é só
importar no sistema em **Importar → Enviar arquivo**.

> Para **Zebra**, use `-Extensao zpl` e uma impressora de saída com driver Zebra.

### Modo do dia a dia (recomendado)

Deixe o **coletor** rodando e imprima as etiquetas conforme a necessidade — ele
salva e **já importa no sistema** automaticamente, com o nome da etiqueta:

```powershell
pwsh -File agente\coletor-btw.ps1
```

Aí é só: abrir a `.btw`, **Ctrl+P → ETQ-Arquivo → Enter**. A etiqueta **aparece no
sistema na hora** (com fidelidade total) e uma cópia fica em
`C:\apinil-etiquetas\convertidas\<nome>.epl`.

- Se a etiqueta **já existir** (mesmo nome, importada), ela é **atualizada** — não duplica.
- O servidor e o token vêm do `agente.config.json`. Sem token, o coletor só salva os
  arquivos (`-NaoImportar` força esse modo).

## 12. Checklist final
- [ ] Impressora de saída em arquivo criada com o driver correto.
- [ ] Linha de comando do BarTender gera ZPL/EPL.
- [ ] `ETQ_AGENT_TOKEN` no servidor e no `agente.config.json`.
- [ ] Diagnóstico sem ✖.
- [ ] Conversão de um `.btw` real → status **ok**.
- [ ] Impressão USB → status **ok** e etiqueta física impressa.
- [ ] Tarefa agendada para iniciar com o Windows.
