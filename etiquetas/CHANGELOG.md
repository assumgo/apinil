# Histórico — Projeto Etiquetas

O projeto tem versão própria, exibida no rodapé da interface (`APP_VERSION` em `app/__init__.py`).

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
