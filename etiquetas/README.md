# Etiquetas — Apinil

Projeto de **impressão de etiquetas** para as impressoras **Zebra** e **Elgin**.
Faz parte do repositório Apinil e é servido em **`/etiquetas`**, atrás do login da área restrita.

## Stack
- **Backend**: FastAPI + Uvicorn (Python 3.12).
- **Banco**: PostgreSQL compartilhado com a área restrita (`app_user`, `app_session`).
- **Frontend**: SPA sem build (HTML/CSS/JS + canvas).
- **Impressão**: ZPL (Zebra) e EPL2 (Elgin); rede (TCP 9100) e USB (agente Windows).

## Autenticação
- Reaproveita o login da área restrita (cookie `apinil_session`).
- Permissões por **grupo** ou por **usuário** (tabelas `etq_grupo`, `etq_grupo_usuario`, `etq_permissao`).
- O módulo só aparece no **menu de módulos** (`/restrito/inicio`) para quem tem permissão ou é administrador.

## Funcionalidades
- **Designer**: texto, código de barras (Code 128 / EAN-13 / Code 39), QR, linha e retângulo; arrastar para posicionar; medidas em mm e DPI.
- **Etiqueta padrão** com **tags** (`titulo`, `descricao`, `codigo`, `link`, `preco`) preenchidas por **fontes de dados** (manual, CSV, consulta somente-leitura, HTTP/JSON).
- **Importação**: ZPL/EPL (colar ou arquivo) interpretados em campos editáveis; `.btw`/`.lbl` entram numa fila de conversão do agente.
- **Impressão**: rede (TCP 9100 direto do servidor) e USB (via agente local), com quantidade, linguagem e histórico.
- **Grupos e permissões** por grupo ou por usuário.

## Rodando localmente (Docker)
```bash
# na raiz do repositório
docker compose -f docker-compose.local.yml up -d --build
# Etiquetas: http://localhost:9091/etiquetas/
```

Variáveis: `DATABASE_URL`, `BIND`, `PORT`, `ETQ_DATA_DIR`, `ETQ_AGENT_TOKEN` (token do agente local).

## Estrutura
```
etiquetas/
├── Dockerfile
├── requirements.txt
├── agente/                 # agente local (Windows)
│   ├── etiquetas-agente.ps1
│   ├── diagnostico.ps1
│   ├── agente.config.example.json
│   └── VALIDACAO.md
└── app/
    ├── main.py        # rotas da API e da SPA
    ├── db.py          # conexão e migração (schema.sql)
    ├── auth.py        # sessão compartilhada e permissões
    ├── grupos.py      # grupos, membros e permissões
    ├── cadastros.py   # impressoras e fontes de dados
    ├── gerador.py     # geração de ZPL/EPL
    ├── modelos.py     # modelos de etiqueta (campos, tags, lote)
    ├── fontes.py      # resolução das fontes de dados
    ├── importador.py  # importação ZPL/EPL e .btw/.lbl (+ API do agente)
    ├── impressao.py   # impressão (rede/USB) e histórico (+ API do agente)
    ├── painel.py      # painel inicial (contadores)
    ├── schema.sql     # tabelas etq_*
    └── static/        # SPA (index.html, app.js, styles.css)
```

## Agente local (Windows)
O agente roda na máquina que tem o **BarTender UltraLite** e os drivers Zebra/Elgin.
Ele cuida de duas filas:

1. **Conversão** de `.btw`/`.lbl` → ZPL/EPL (BarTender "imprimir em arquivo").
2. **Impressão USB**: envia o ZPL/EPL cru para a impressora local.

As impressoras de **rede** são enviadas direto pelo servidor (TCP 9100) e não passam pelo agente.

```powershell
Copy-Item agente\agente.config.example.json agente\agente.config.json
notepad agente\agente.config.json          # ajuste servidor, token, BarTender
pwsh -File agente\etiquetas-agente.ps1
```

- O **token** deve ser o mesmo de `ETQ_AGENT_TOKEN` no `.env` do servidor
  (sem token, o agente precisa de uma sessão com a permissão `etiquetas.importar`).
- Para conversão, a impressora de saída do BarTender precisa apontar para um
  **arquivo** (porta `FILE:`) com o driver da Zebra/Elgin, para o arquivo sair em ZPL/EPL.
- Para iniciar junto com o Windows, crie uma tarefa no **Agendador de Tarefas** ("Ao iniciar o computador").
- A linha de comando do BarTender UltraLite (`barTenderArgumentos`) ainda precisa ser
  validada com a impressora real; o modelo em `agente.config.example.json` é o ponto de partida.
- **Preparar a máquina** (pastas, impressora de arquivo, configuração e tarefas de
  início automático) — como Administrador, na pasta dos scripts:
  ```powershell
  .\preparar-estacao.ps1 -Token "<ETQ_AGENT_TOKEN>" -CriarTarefas
  ```
- **Guia completo**: [`agente/VALIDACAO.md`](agente/VALIDACAO.md).
- **Diagnóstico** (confere configuração, servidor, token, BarTender e impressoras):
  ```powershell
  pwsh -File agente\diagnostico.ps1
  ```
- **Converter `.btw`** (assistido, já que o UltraLite não aceita automação):
  ```powershell
  # modo do dia a dia: deixa o coletor rodando e vai imprimindo;
  # cada etiqueta é importada automaticamente no sistema
  pwsh -File agente\coletor-btw.ps1
  # ou em lote, abrindo cada etiqueta
  pwsh -File agente\converter-btw.ps1 -Pasta "C:\EtiquetasBTW"
  ```
  Você pressiona Ctrl+P e Enter no BarTender e o código EPL/ZPL é salvo em
  `C:\apinil-etiquetas\convertidas` e **enviado ao sistema** (fidelidade total).

## Fases do projeto
0. **Fundação**: estrutura, Docker, versionamento e sessão compartilhada.
1. Autenticação e controle de acesso (grupos/permissões).
2. Cadastros (impressoras e fontes de dados).
3. Designer manual de etiquetas.
4. Etiqueta padrão com variáveis (tags) e fontes de dados.
5. Importação (ZPL/EPL nativo + `.btw` via agente BarTender).
6. Impressão Zebra/Elgin (rede e USB).
7. Publicação e integração com a área restrita.
8. Ajustes finais: painel inicial, agente local e documentação.

## Versão
A versão do módulo fica em `app/__init__.py` (`__version__`) e aparece no rodapé da interface.
Histórico em `CHANGELOG.md`.
