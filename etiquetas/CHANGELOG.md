# Histórico — Projeto Etiquetas

O projeto tem versão própria, exibida no rodapé da interface (`APP_VERSION` em `app/__init__.py`).

## 0.13.6 — 2026-12-23

- **Designer — topo e dados da etiqueta**:
  - botão **Excluir** na **mesma linha** do seletor de Etiqueta (e caixa do seletor reduzida);
  - **Nome, DPI, Largura (mm) e Altura (mm)** agora ficam em **uma única linha**.

## 0.13.5 — 2026-12-23

- **Designer — layout**: as **Propriedades do campo** agora ficam **à direita da etiqueta**, com a lista de **Campos** logo abaixo delas (na mesma coluna). O zoom de edição vai até **400%**.

## 0.13.4 — 2026-12-23

- **Correção do zoom no designer**: a escala não era recalculada (ficava fixa). Agora:
  - **Ajustar à tela** ocupa a área disponível (mínimo ~130% do tamanho real);
  - **Zoom (edição)**: `100% (real)`, `150%`, `200%`, `300%`, `400%`, `600%` — amplia a etiqueta para editar detalhes pequenos (ex.: 100×50 mm em 300% = 1134×567 px).

## 0.13.3 — 2026-12-23

- **Designer — largura e campos**:
  - o conteúdo deixou de ficar preso a 820 px (agora até 1400 px), usando melhor telas full-HD;
  - **lista de campos** movida para baixo do canvas — o canvas usa a **largura toda**;
  - novo seletor **Zoom** (Ajustar à tela / 100% / 150% / 200% / 300%);
  - corrigido o **transbordo dos campos** das propriedades (inputs agora ocupam a coluna, sem sobrepor).

## 0.13.2 — 2026-12-23

- **Designer — usabilidade**:
  - a **lista de etiquetas** virou um **seletor no topo** (a área de edição ganhou a largura da tela);
  - o **canvas** cresce conforme a tela (até ~200% do tamanho real);
  - nova lista **"Campos da etiqueta"** ao lado do canvas, com **×** para **excluir** cada campo (linha, retângulo, texto…) — além do botão **"Remover campo"** nas propriedades;
  - **"Propriedades do campo"** e **"Dados (tags)"** reorganizados, sem sobreposição.

## 0.13.1 — 2026-12-23

- **Designer reformulado**:
  - a etiqueta **importada** (fidelidade) aparece **fiel e limpa** no canvas (imagem real do código, sem caixas sobrepostas);
  - aviso de que a impressão usa o código original, com atalho para criar uma etiqueta nova;
  - **Propriedades do campo** e **Dados (tags)** lado a lado, abaixo do canvas;
  - tamanho da etiqueta (mm × DPI) indicado abaixo do canvas e botão **"Atualizar prévia"**.
- **Prévia no Importar**: novo botão **"Ver prévia (tamanho real)"** para o ZPL/EPL colado e prévia automática ao escolher um arquivo (`zpl`/`epl`/`prn`/`txt`).

## 0.13.0 — 2026-12-23

- **Painel do menu Etiquetas** reformulado:
  - lista **selecionável** de etiquetas (todas, com tamanho/DPI/origem);
  - **prévia em tamanho real** da etiqueta selecionada, direto no painel;
  - atalho **"Abrir no designer"** na prévia;
  - contadores, últimas impressões e atalhos mantidos.

## 0.12.4 — 2026-12-23

- **Rotação na impressão**: a tela **Imprimir** ganhou o campo **"Rotação"** (Normal / 90° / 180° / 270°).
  - Na prévia a etiqueta aparece já girada, com o tamanho correto.
  - Para EPL, a rotação é aplicada **no servidor** (as etiquetas do BarTender são gráficas — a imagem é girada e regerada).
  - Útil para etiquetas cujo arquivo foi gerado na vertical e precisam sair na horizontal.

## 0.12.3 — 2026-12-23

- **Sempre 1 etiqueta por arquivo**: o BarTender grava a quantidade salva na etiqueta (ex.: comando `P30`), o que multiplicava a impressão a cada envio. Agora o importador e a impressão trocam `Pn` por **`P1`** — cada envio imprime **uma** etiqueta (a quantidade é escolhida na tela Imprimir).

## 0.12.2 — 2026-12-23

- **Margem superior ajustável por impressora** (em mm): desloca o conteúdo para baixo ao imprimir — útil para etiquetas cujo desenho chega muito perto da borda (ex.: título cortado).
  - Funciona para etiquetas **importadas** (fidelidade total) e para as do **designer**.
  - Em etiquetas do BarTender (com `ZT`), o conteúdo é gravado rotacionado, então a margem é aplicada no sentido correto.
  - Atenção: a margem desloca o conjunto — o excesso sai do lado oposto, então use o mínimo necessário (1–2 mm).

## 0.12.1 — 2026-12-23

- **Correções na prévia visual**:
  - o comando `X` (caixa) do EPL2 usa **os dois cantos** (`x1,y1,espessura,x2,y2`); antes desenhava barras gigantes que cobriam o texto (parecia "fundo invertido" e itens sobrepostos);
  - os gráficos (`GW`) do BarTender vêm com os bits **invertidos** (o `ZT` faz a impressora girar e inverter) — a prévia agora também inverte, ficando igual ao papel;
  - o código de barras (`B`) passou a respeitar **rotação e largura** (antes sobrepunha outros itens).

## 0.12.0 — 2026-12-23

- **"Ver prévia" com o desenho real da etiqueta**: a tela de Imprimir passou a **desenhar a etiqueta** (em vez de mostrar só o código), no **tamanho real na tela** (largura × altura em mm).
  - Nas etiquetas **importadas** (fidelidade total), a prévia renderiza o **próprio código** gerado pelo BarTender — incluindo os gráficos (`GW`).
  - Respeita a rotação do comando `ZT` (o BarTender grava o conteúdo rotacionado 180° para essas impressoras; a impressora gira ao imprimir).
  - Correção: o binário do `GW` pode conter **vírgulas e quebras de linha**; o cabeçalho agora é lido até a 4ª vírgula e os bytes têm o tamanho exato.
  - O código continua acessível em **"Ver o código gerado"**.

## 0.11.0 — 2026-12-23

- **Importação automática (coletor → sistema)**:
  - Novo endpoint **`POST /agente/importar`** (autenticado pelo token do agente) que
    importa a etiqueta convertida e, se já existir com o mesmo nome, **atualiza** em vez de
    duplicar — **preservando** o código da outra linguagem (EPL e ZPL no mesmo modelo).
  - O **`coletor-btw.ps1`** agora envia cada etiqueta ao sistema assim que você a imprime
    no BarTender. Servidor e token vêm do `agente.config.json`; `-NaoImportar` salva só local.
  - Detector de EPL corrigido (o código do BarTender começa com `I8,...`, não com `N`).
  - Documentação do fluxo para **vários usuários em várias máquinas**.

## 0.10.0 — 2026-12-23

- **Importação de etiquetas BarTender (`.btw`) com fidelidade total**:
  - O código EPL/ZPL importado é guardado em **base64** (o `GW` do BarTender tem bytes NUL, que o PostgreSQL recusa em texto) e impresso **exatamente como veio**.
  - Correção importante: arquivos `.epl`/`.zpl` eram lidos como **UTF-8**, o que **corrompia** os gráficos binários; agora usa **latin-1** (mapeamento byte a byte).
  - Novo campo **"Imprimir o código importado como veio (fidelidade total)"** no designer: quando marcado, a impressão usa o código original em vez de regerar dos campos.
  - Fluxo validado: `.btw` → BarTender (impressão em arquivo) → importar → imprimir na Elgin **idêntico ao original**.
- **Conversão assistida**: `agente/converter-btw.ps1` e `agente/coletor-btw.ps1` (o UltraLite não aceita automação).

## 0.9.0 — 2026-12-23

- **Impressão EPL2 validada na Elgin L42 Pro** (ajustes para a impressora real):
  - **Texto**: o EPL2 usa fonte + multiplicador; o gerador usava a altura em dots como multiplicador (texto gigante/fora da etiqueta). Agora escolhe a fonte (1–5) e o multiplicador corretos, com rotação.
  - **QR Code**: o comando nativo de QR do EPL2 só existe em modelos japoneses; o QR passou a ser enviado como **gráfico** (`GW`), desenhado a partir da matriz do QR (biblioteca `qrcode`) e dimensionado pelo **tamanho em mm** do campo.
  - **Alinhamento**: o comando `Q` passou a incluir o **gap** entre etiquetas (novo campo "Gap (mm)" na impressora); sem ele a impressora "andava" e imprimia em cima de duas etiquetas.
  - **Payload**: guardado em base64 (`b64:`) porque o QR contém bytes NUL, que o PostgreSQL não aceita em texto.
- **Zebra**: QR em ZPL também passou a respeitar o tamanho em mm do campo.

## 0.8.0 — 2026-12-21

- **Fase 8 — Ajustes finais**:
  - **Painel inicial**: contadores (etiquetas, impressoras ativas, fontes, impressões de hoje), etiquetas recentes, últimas impressões e atalhos (Nova/Importar/Imprimir).
  - **Agente local (Windows)**: script `agente/etiquetas-agente.ps1` que converte `.btw`/`.lbl` (BarTender) e imprime por USB (envio cru ao spooler), com `agente.config.example.json`.
  - **README** reescrito com funcionalidades, estrutura e instruções do agente.

## 0.7.0 — 2026-12-21

- **Fase 6 — Impressão Zebra/Elgin**:
  - **Rede**: envio direto por TCP (porta 9100) do servidor para o IP da impressora.
  - **USB**: trabalho fica **pendente** para o **agente local** no PC (Windows) imprimir.
  - Escolha de **linguagem** (ZPL/EPL, sugerida pela impressora), **quantidade** e **fonte de dados** (uma etiqueta por registro).
  - **Histórico de impressões** com status (ok/erro/pendente).
  - API do agente: `GET /agente/impressao` e `POST /agente/impressao/{id}`.

## 0.6.0 — 2026-12-21

- **Fase 5 — Importação**:
  - **Importar ZPL/EPL** colando o conteúdo ou enviando arquivo (`.zpl`, `.epl`, `.prn`, `.txt`); a etiqueta é interpretada em campos editáveis (texto, barcode, QR, linha, retângulo).
  - **Enviar `.btw`/`.lbl`** (BarTender/ZebraDesigner): armazenados e colocados na **fila de conversão**.
  - **Agente local** (Windows/BarTender): endpoints para listar tarefas, baixar o arquivo e devolver **ZPL/EPL/pré-visualização** (com token `ETQ_AGENT_TOKEN` ou login).
  - Tela **Importar** com status das conversões e pré-visualização.

## 0.5.0 — 2026-12-21

- **Fase 4 — Etiqueta padrão com tags e fontes de dados**:
  - **Tags** nos campos (ex.: `titulo`, `codigo`, `preco`, `link`) que puxam valores das fontes de dados.
  - **Resolução de fontes**: manual, CSV (conteúdo), consulta ao banco (somente leitura) e HTTP/JSON.
  - **Etiqueta padrão** pronta (`+ Padrão`) com título, descrição, código de barras, QR e preço.
  - **Preenchimento** de um registro e **geração em lote** (uma etiqueta por linha da fonte).
  - Mesmo modelo gera **ZPL (Zebra)** e **EPL2 (Elgin)**.

## 0.4.0 — 2026-12-21

- **Fase 3 — Designer manual**:
  - Editor visual (canvas) com **texto, código de barras (Code128/EAN-13/Code39), QR, linha e retângulo**.
  - Arrastar para posicionar, painel de propriedades, tamanhos em mm e DPI.
  - **Geração de ZPL** (Zebra) e **EPL2** (Elgin) a partir do modelo interno.
  - Salvar/editar/excluir etiquetas (modelo + campos).

## 0.3.0 — 2026-12-21

- **Fase 2 — Cadastros**:
  - **Impressoras**: CRUD com marca (Zebra/Elgin), linguagem (ZPL/EPL2), conexão (rede/USB), IP/porta ou nome local, DPI, tamanho padrão e teste de conexão.
  - **Fontes de dados**: CRUD com tipo (manual, CSV, consulta, HTTP) e configuração.

## 0.2.0 — 2026-12-21

- **Fase 1 — Autenticação e controle de acesso**: grupos de acesso e permissões por **grupo** ou por **usuário**.
- Tela de grupos (criar/editar/excluir), seleção de usuários do grupo e marcação de permissões.
- Permissões por usuário (além dos grupos).
- Bloqueio por permissão na API (403 sem a permissão; admin/master com acesso total).

## 0.1.0 — 2026-12-21

- **Fase 0 — Fundação**: projeto `etiquetas/` (FastAPI + SPA sem build).
- Sessão compartilhada com a área restrita (cookie `apinil_session`).
- Schema `etq_*` (grupos/permissões, impressoras, fontes, modelos, campos, impressões).
- Serviço no Docker (local e produção) e controle de versão no rodapé.
