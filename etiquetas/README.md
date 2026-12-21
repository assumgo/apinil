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

## Rodando localmente (Docker)
```bash
# na raiz do repositório
docker compose -f docker-compose.local.yml up -d --build
# Etiquetas: http://localhost:9091/etiquetas/
```

Variáveis: `DATABASE_URL`, `BIND`, `PORT`, `ETQ_DATA_DIR`.

## Estrutura
```
etiquetas/
├── Dockerfile
├── requirements.txt
└── app/
    ├── main.py        # rotas da API e da SPA
    ├── db.py          # conexão e migração (schema.sql)
    ├── auth.py        # sessão compartilhada e permissões
    ├── schema.sql     # tabelas etq_*
    └── static/        # SPA (index.html, app.js, styles.css)
```

## Fases do projeto
0. **Fundação** (atual): estrutura, Docker, versionamento e sessão compartilhada.
1. Autenticação e controle de acesso (grupos/permissões).
2. Cadastros (impressoras e fontes de dados).
3. Designer manual de etiquetas.
4. Etiqueta padrão com variáveis (tags) e fontes de dados.
5. Importação (ZPL/EPL nativo + `.btw` via agente BarTender).
6. Impressão Zebra/Elgin (rede e USB).
7. Publicação e integração com a área restrita.
