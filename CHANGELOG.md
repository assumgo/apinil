# Histórico de versões

O número publicado no site fica em `VERSION` e em `public/version.txt`. Cada versão estável recebe uma tag `vX.Y.Z` e um release no GitHub.

## 0.9.42 - 2026-12-23

- **Etiquetas — designer**: botão **Excluir** na mesma linha do seletor de etiqueta (seletor mais compacto) e **Nome / DPI / Largura / Altura** em uma única linha.

## 0.9.41 - 2026-12-23

- **Etiquetas — designer**: propriedades do campo **à direita da etiqueta** (com a lista de campos abaixo delas) e zoom de edição até **400%**.

## 0.9.40 - 2026-12-23

- **Etiquetas — designer**: corrigido o zoom (a escala não era recalculada). Agora o "Ajustar à tela" ocupa a área e o **Zoom (edição)** vai até **600%** para editar detalhes pequenos.

## 0.9.39 - 2026-12-23

- **Etiquetas — designer**: conteúdo até 1400 px (telas full-HD), canvas com a largura toda, seletor de **Zoom** e correção do transbordo dos campos nas propriedades.

## 0.9.38 - 2026-12-23

- **Etiquetas — designer**: seletor de etiqueta no topo (editor usa a largura da tela), canvas até ~200% do tamanho real, lista **"Campos da etiqueta"** com **×** para excluir cada campo e propriedades/dados sem sobreposição.

## 0.9.37 - 2026-12-23

- **Etiquetas — designer**: etiqueta importada exibida **fiel e limpa** no canvas (imagem real), propriedades e dados lado a lado, tamanho indicado e botão "Atualizar prévia".
- **Etiquetas — importar**: prévia em **tamanho real** do conteúdo colado e dos arquivos `zpl`/`epl` antes de importar.

## 0.9.36 - 2026-12-23

- **Etiquetas — painel**: layout melhorado, com **lista selecionável** e **prévia em tamanho real** da etiqueta escolhida (atalho "Abrir no designer").

## 0.9.35 - 2026-12-23

- **Etiquetas — rotação na impressão**: novo campo **"Rotação"** (Normal/90°/180°/270°) na tela Imprimir; a prévia mostra a etiqueta girada e o tamanho correto.
- Em aberto: impressão diferente da prévia em alguns casos (investigando) e o `ÁLCOOL` trazer **4 cópias empilhadas** no próprio arquivo (layout do `.btw`).

## 0.9.34 - 2026-12-23

- **Etiquetas**: cada envio agora imprime **uma** etiqueta. O BarTender gravava a quantidade na própria etiqueta (ex.: `P30`), e o sistema multiplicava a impressão — agora `Pn` é normalizado para `P1`.
- Relatado ainda em aberto: (1) impressão diferente da prévia e (3) etiqueta que precisa ser impressa na horizontal (opção de rotação na impressão).

## 0.9.33 - 2026-12-23

- **Etiquetas**: novo campo **"Margem superior (mm)"** no cadastro da impressora — desloca o conteúdo ao imprimir, para etiquetas cujo desenho chega muito perto da borda (título cortado). Use o mínimo necessário (1–2 mm).

## 0.9.32 - 2026-12-23

- **Etiquetas — prévia**: corrigido o desenho das etiquetas importadas do BarTender (caixas `X` com dois cantos, gráficos `GW` invertidos pelo `ZT` e código de barras com rotação/largura). A prévia agora fica **igual ao que sai no papel**.

## 0.9.31 - 2026-12-23

- **Etiquetas — prévia visual**: a tela de **Imprimir** agora **desenha a etiqueta em tamanho real**, inclusive as importadas do BarTender (fidelidade total), em vez de mostrar apenas o código.
- Diagnóstico da conversão `.btw`: o conteúdo do BarTender é gravado rotacionado 180° (comando `ZT`) e a etiqueta `RQ 011` tem o título a **~1 mm do topo** — margem muito justa, que faz o topo cortar na impressão.

## 0.9.30 - 2026-12-23

- **Correção do vhost do grupo `etiqueta.apinil.com`**: o `install-vhost.sh` agora **localiza o certificado** em `/etc/letsencrypt/live` pelo **SAN do domínio** (a pasta do certificado não estava com o nome `financ.apinil.com`). Com isso o vhost do grupo passa a ser gerado com o template atual e o **`/etiquetas/` funciona** nesses domínios.

## 0.9.29 - 2026-12-23

- **Vhost multi-domínio**: o deploy passa a atualizar também o vhost do grupo `financ/finan/etiqueta/etiquetas.apinil.com` (certificado próprio), que estava com o **template antigo** e por isso **não tinha a rota `/etiquetas/`** — os domínios serviam o site e o `/restrito/`, mas davam 404 em `/etiquetas/`.
- `install-vhost.sh` agora aceita **nomes extras de domínio**, grava um arquivo por certificado e **desabilita vhosts antigos** com os mesmos `server_name` (restaurando-os se a configuração não passar no `nginx -t`).

## 0.9.28 - 2026-12-23

- **Etiquetas — importação automática**: o coletor envia ao sistema cada etiqueta convertida do BarTender assim que você a imprime (novo endpoint `/agente/importar`, com atualização por nome e preservação do código da outra linguagem).
- Documentação do fluxo de conversão para **vários usuários em várias máquinas** (conversão centralizada; usuários só imprimem).

## 0.9.27 - 2026-12-23

- **Módulo Etiquetas**: **guia do usuário** para treinamento (`etiquetas/GUIA-USUARIO.md`) —
  passo a passo de cada tela, perguntas frequentes e roteiro de aula de 30 minutos.
- Documentação da **conversão assistida de `.btw`** (BarTender UltraLite) e do importador
  com fidelidade total.

## 0.9.26 - 2026-12-23

- **Módulo Etiquetas — importação de `.btw` com fidelidade total** (validado na Elgin):
  - Código importado guardado em base64 (o gráfico do BarTender tem bytes NUL) e impresso exatamente como veio.
  - **Correção**: `.epl`/`.zpl` eram lidos como UTF-8, corrompendo os gráficos; agora usam latin-1.
  - Campo "fidelidade total" no designer.
- Ferramentas de **conversão assistida** de `.btw` (`converter-btw.ps1`, `coletor-btw.ps1`), já que o BarTender UltraLite não aceita automação.

## 0.9.25 - 2026-12-23

- **Módulo Etiquetas**: impressão **EPL2 validada na Elgin L42 Pro** — correção das fontes/multiplicadores do texto, **QR desenhado como gráfico** (`GW`, o EPL2 deste firmware não tem QR nativo), **gap** entre etiquetas no comando `Q` (novo campo na impressora) e payload em base64.
- **Agente local**: validado o envio cru para a impressora USB e a fila de conversão; guia de validação em `etiquetas/agente/VALIDACAO.md`.

## 0.9.24 - 2026-12-21

- **Correções de deploy** (encontradas ao publicar o módulo Etiquetas):
  - O deploy tolera o repositório em `/opt/apinil` com dono diferente (`safe.directory`), que abortava com "dubious ownership"; se preciso, devolve a posse ao usuário do deploy.
  - O deploy usa `sudo` no Docker quando o usuário não tem acesso ao socket (`/var/run/docker.sock`).
- **Módulo Etiquetas**: painel inicial com contadores e itens recentes, **agente local** (Windows) para conversão `.btw`/`.lbl` e impressão USB, e documentação revisada.

## 0.9.23 - 2026-12-21

- **Novo módulo Etiquetas** publicado em `/etiquetas` (Zebra/Elgin), com proxy reverso no nginx do host para `127.0.0.1:8091` e serviço no `docker-compose.yml` (porta fixada para não colidir com o auth).
- **Menu de módulos** (`/restrito/inicio`): depois do login o usuário escolhe entre **Financeiro** e **Etiquetas**. O módulo Etiquetas só aparece para quem tem permissão (grupo/usuário) ou é administrador.
- A marca e o link "Módulos" na navegação voltam para o menu de módulos.

## 0.9.22 - 2026-12-20

- **Correção**: o HTTPS do servidor estava com certificado expirado desde 12/12/2026. A camada TLS passou a ser versionada em `deploy/tls/`, com emissão e renovação automáticas e hook que recarrega o nginx após cada renovação.
- Novo `deploy/tls/check-tls.sh`: verifica validade, confiança da cadeia e cobertura do nome, com janela de aviso proporcional à validade (certificado de IP vale 160 horas).
- Novo workflow `tls.yml`: checagem diária do certificado publicado, para expiração não passar despercebida.
- O deploy agora falha se o certificado publicado não estiver válido.
- O vhost do host deixa de duplicar `X-Content-Type-Options` e `Referrer-Policy`, que já vinham do container.
- **Segurança**: o `docker-compose.yml` passa a publicar o site em `127.0.0.1:${PORT:-8080}:80`. Antes escutava em todas as interfaces e permitia acessar o site e o `/restrito/` por HTTP puro, sem TLS.
- Removido `deploy/apache-apinil.conf`, vhost do Apache que não corresponde mais à topologia (o proxy é o nginx do host).
- `scripts/prepare-server.sh` e `scripts/install.sh` deixam de sugerir `PORT=80`, que agora conflita com o nginx do host.
- O deploy não falha mais por causa do certificado: é justamente com o certificado quebrado que a correção precisa poder ser publicada. Ele apenas avisa; a checagem diária (`tls.yml`) é quem falha.
- `check-tls.sh` reporta a causa real: certificado expirado deixa de aparecer como "cadeia não confiável" (o openssl reprova os dois casos).
- **Causa raiz da expiração**: o `renew_hook` em `/etc/letsencrypt/renewal/104.161.32.245.conf` era `systemctl reload apache2`, e o Apache não roda nesse servidor. A renovação gravava o certificado novo no disco e o nginx continuava servindo o antigo até expirar. O instalador agora corrige esse hook.
- O instalador não desabilita mais todos os vhosts do servidor: só os que declaram exatamente o mesmo `server_name` (o servidor também hospeda `sag.govidros.com.br`).
- **Deploy sem root**: o usuário `apinil` passou a ser dono de `/opt/apinil` e membro do grupo `docker`, e o `deploy.yml` deixou de usar `sudo bash -s`. O sudo dele ficou restrito a `docker`, `nginx` e `certbot`. Antes havia `apinil ALL=(ALL) NOPASSWD: ALL` no `/etc/sudoers` e a entrada de `sudoers.d` era inócua.
- **Headers duplicados na resposta**: o nginx do host reaplicava `X-Frame-Options`, `Content-Security-Policy`, `Referrer-Policy`, `X-Content-Type-Options` e `Strict-Transport-Security` que o auth e o web já enviavam. HSTS passou a usar `proxy_hide_header` + `add_header`, o que mantém exatamente um header e cobre também o site estático.

## 0.9.21 — 2026-12-16

- **Correção**: a baixa individual de título (botão **"Baixar"**) falhava com "Informe um valor de baixa maior que zero" por conflito de nome no formulário (o campo `valor` do filtro vinha antes do `valor` da baixa). O campo da baixa passou a ser `valor_baixa`.

## 0.9.20 — 2026-12-16

- **Cadastro de Contas**: novo campo **Empresa** (a qual empresa do grupo a conta pertence) e **coluna Empresa** na grade. O formulário foi compactado para caber o novo campo sem aumentar o espaço.

## 0.9.19 — 2026-12-16

- Menu lateral: **fonte reduzida** (~25%) nos itens e rótulos de grupo.
- Relatórios (Títulos em aberto/baixados): filtro de **Empresa**, campo **Pessoa** com combobox de busca, **coluna Empresa** na grade e **totalizador** (quantidade e valor) com fonte em destaque.
- **Backup corrigido**: instalado o `pg_dump` (cliente PostgreSQL 18) na imagem, volume persistente para os arquivos (`./backups`) e versão registrada no manifesto.
- Vídeo **passo a passo dos menus** (`apinil-passo-a-passo.mp4`).

## 0.9.18 — 2026-12-15

- Cadastro de **Empresas** do grupo (física/jurídica) e escolha **obrigatória** da empresa em recibos, contas a pagar e a receber.
- Filtro de **Empresa** nas telas de contas a pagar, contas a receber e títulos.
- Filtro de **Pessoa** (contas e títulos) com busca por nome/CNPJ (combobox), igual ao campo Fornecedor.
- Contas a pagar/receber: **parcelas expansíveis** com título e status; **baixa parcial** e **estorno** com histórico em `titulo_baixa` e auditoria.
- **Nova entrada** em janela (modal) mais larga e baixa; importação de XML/PDF com "Ler arquivo"; popup de sucesso que zera o formulário.
- Recibos: geração de **PDF com 2 vias A5 em folha A4**; correção do JavaScript da tela; máscaras de valor/data.
- Títulos: **totalizador** (quantidade e valor), filtro de **status**, alinhamento do botão Baixar e correção das larguras da subgrid.
- Máscaras de **data** (ano com 4 dígitos) e **valor** (decimal só quando digita vírgula).
- **Controle de versão** exibido no menu lateral da área restrita.

## 0.8.0 — 2026-12-04

- Merge do código de produção na main: site estático completo (215+ arquivos), aplicação de contas (app.py, financeiro.py, painel.py, bancos.py) e schema do banco.
- Serviço PostgreSQL no docker-compose para a área restrita.
- Dockerfile do auth passou a copiar os módulos `bancos.py`, `financeiro.py` e `painel.py`.
- Volume da pasta `public` montado no container auth para servir CSS e imagens.
- Logout seguro com tela de confirmação e opções: encerrar sessão, voltar para o site ou cancelar.
- "Voltar para o site" (menu lateral e tela de confirmação) encerra a sessão antes de navegar ao site público.
- Logo e título centralizados em todos os forms de login (login, confirmação de saída e sessão encerrada).
- Corrigido VIEWER contextvar para reutilizar o módulo app em `import app`.

## 0.7.0 — 2026-11-07

- Cadastro de usuários com ID, nome, login, e-mail único e senha.
- A inclusão bem-sucedida abre um aviso. Depois disso, só o nome e o login podem ser alterados.
- O administrador bloqueia, exclui, define outro administrador e pode pedir a troca de senha.
- No primeiro acesso, e quando o administrador pede, o usuário troca a senha antes de continuar.

## 0.6.3 — 2026-10-24

- O menu Painel sai da área restrita. O cadeado e o login abrem Cadastros.

## 0.6.2 — 2026-10-23

- Cadastros ganha o submenu Centros de Custo.

## 0.6.1 — 2026-10-23

- O menu principal da área restrita ganha o item Titulos.

## 0.6.0 — 2026-10-23

- Condições de Pagamentos ganha grade com incluir, editar, pesquisar e deletar.
- A tabela começa com 16 prazos, de AVISTA a 30/60/90/120DD.

## 0.5.1 — 2026-10-23

- Formas de Pagamentos passa a ter nome e descrição. Os oito registros iniciais ficam DIH/Dinheiro, PIX/Pix, BOL/Boleto, CRE/Cartão Crédito, DEB/Cartão Débito, CHQ/Cheque, DUP/Duplicata e PRO/Promissória.

## 0.5.0 — 2026-10-23

- Formas de Pagamentos ganha grade com incluir, editar, pesquisar e deletar.
- A tabela começa com DIH, PIX, BOL, CRE, DEB, CHQ, DUP e PRO.

## 0.4.0 — 2026-10-22

- Tipos de Documentos ganha grade com incluir, editar, pesquisar e deletar.
- A tabela começa com os 20 tipos iniciais, da NFe ao GRNE.

## 0.3.0 — 2026-10-22

- Cadastros abre os submenus Pessoas, Tipos de Documentos, Condições de Pagamentos, Formas de Pagamentos e Usuários.

## 0.2.0 — 2026-10-22

- Ícone de cadeado no cabeçalho abre a área restrita.
- Login com sessão no PostgreSQL. O usuário master é criado no banco do servidor, fora do repositório.
- Painel com Cadastros, Contas a pagar e Contas a receber.

## 0.1.0 — 2026-10-22

- Site estático da Apinil, com as páginas públicas, fotos e textos.
- Imagem Docker com nginx e `docker compose` para o servidor.
- Script `scripts/prepare-server.sh` para instalar Docker e publicar uma tag.
- Workflow de deploy por SSH, disparado por um release, quando os segredos do servidor existirem.
