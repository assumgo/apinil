# Apinil Cosméticos - Sistema Integrado

**Aplicação web completa para controle integrado de contas a pagar e a receber + site estático da Apinil Indústria de Cosméticos.**

---

## 📋 Sobre

APINIL é uma solução completa que combina:

1. **Site Estático** - Catálogo público de cosméticos (HTML estático servido por Nginx)
2. **Área Restrita** - Sistema robusto de controle de contas a pagar e receber com:
   - **Controle de Contas a Pagar** - Gerenciar despesas e obrigações financeiras
   - **Controle de Contas a Receber** - Acompanhar receitas e pagamentos esperados
   - **Controle de Acesso** - Sistema de usuários com permissões granulares
   - **Dashboard Integrado** - Visão consolidada da saúde financeira
   - **Relatórios** - Análises detalhadas e exportações

---

## 🌐 Site Estático (público)

O site estático da Apinil Indústria de Cosméticos é uma republicação do conteúdo público de [apinil.com](https://www.apinil.com) em HTML puro, sem runtime do Wix.

### Páginas Disponíveis

- `/` - Linha Pele
- `/about-1/` - Home com destaques
- `/biography/` - Sobre a fábrica
- `/catálogo/` - Catálogo de produtos
- `/contact/` - Contato (WhatsApp ou e-mail)
- Páginas individuais para cada produto publicado

**Estrutura:**
```
public/
├── index.html              # Página principal
├── 404.html               # Página de erro
├── assets/
│   ├── css/site.css       # Estilos
│   ├── js/site.js         # Scripts
│   └── img/               # Imagens (WebP otimizadas)
├── about-1/index.html     # Sobre nós
├── catálogo/index.html    # Catálogo
├── contact/index.html     # Contato
├── biography/index.html   # Biografia
└── [produtos]/index.html  # Páginas de produtos
```

---

## 🔐 Área Restrita (aplicação Python)

Sistema de contas a pagar e receber com interface web segura.

### Funcionalidades

**📊 Dashboard:**
- Resumo financeiro (a pagar hoje, a receber, pago, vencidos)
- Tabelas de pendências e últimas alterações
- Histórico de backups

**📋 Cadastros:**
- Contas a pagar / Contas a receber
- Recibos
- Títulos
- Pessoas (CPF/CNPJ)
- Tipos de Documentos
- Condições de Pagamentos
- Formas de Pagamentos
- Plano de Contas
- Centros de Custo
- Usuários

**📈 Relatórios:**
- Backups
- Análises financeiras

### Arquivos da Aplicação

```
auth/
├── app.py               # Aplicação principal (Flask/FastAPI)
├── financeiro.py        # Módulo de contas a pagar/receber
├── painel.py            # Dashboard e interface
├── bancos.py            # Configuração de bancos
├── schema.sql           # Schema do banco de dados PostgreSQL
├── requirements.txt     # Dependências Python
└── Dockerfile          # Containerização
```

---

## 🚀 Início Rápido

### Pré-requisitos

- Docker e Docker Compose v2+
- Git
- SSH configurado (para deploy em produção)

### Instalação Local

```bash
# Clonar o repositório
git clone https://github.com/assumgo/apinil.git
cd apinil

# Verificar as branches disponíveis
git branch -a

# Iniciar com Docker Compose
docker compose up -d

# Acessar
# Site: http://localhost:8080
# Área Restrita: http://localhost:8090
```

### Arquivos de Configuração

**`.env.example`** - Template de variáveis de ambiente:

```bash
# Banco de dados PostgreSQL
DATABASE_URL=postgresql://apinil_app:senha@127.0.0.1:5432/apinil

# Aplicação
BIND=127.0.0.1
PORT=8090
ADMIN_USERNAME=admin
ADMIN_PASSWORD=sua_senha_segura
```

Copie para `.env` e atualize os valores conforme necessário.

---

## 🔧 Configuração de Deploy

### GitHub Actions Secrets

Configure os seguintes secrets em **Settings → Secrets and variables → Actions**:

| Secret | Descrição | Obrigatório |
|--------|-----------|-----------|
| `DEPLOY_HOST` | IP ou domínio do servidor (104.161.32.245) | ✅ Sim |
| `DEPLOY_USER` | Usuário SSH com sudo sem senha | ✅ Sim |
| `DEPLOY_SSH_KEY` | Chave privada SSH autorizada | ✅ Sim |
| `DEPLOY_PORT` | Porta SSH (padrão: 2289) | ❌ Não |

Variáveis opcionais (Settings → Variables):

| Variável | Descrição | Padrão |
|----------|-----------|--------|
| `WEB_PORT` | Porta local do container do site (só loopback) | `8080` |
| `TLS_NAME` | Domínio ou IP do certificado verificado no deploy | `DEPLOY_HOST` |
| `TLS_WARN_PCT` | Folga mínima de validade exigida pela checagem diária | `25` |

### Deploy Automático

```bash
# 1. Por Release
gh release create v1.0.0 --target main

# 2. Manualmente
gh workflow run deploy.yml -f ref=main
```

### Deploy Manual

```bash
ssh -i ~/.ssh/apinil_deploy -p 2289 \
  -o StrictHostKeyChecking=yes \
  apinil@104.161.32.245 \
  "cd /opt/apinil && git pull && docker compose up -d --build"
```

O usuário `apinil` é dono de `/opt/apinil` e pertence ao grupo `docker`, então
não precisa de `sudo` para publicar. O sudo dele é restrito a `docker`,
`systemctl reload|restart nginx`, `nginx` e `certbot` (ver `/etc/sudoers.d/apinil`).

---

## 🔐 HTTPS em Produção

O TLS fica no **nginx do host**, na frente dos containers. O proxy encaminha
para `127.0.0.1:8080` (site) e `127.0.0.1:8090` (área restrita), e o
`docker-compose.yml` publica o site apenas em loopback — nada do sistema fica
acessível por HTTP puro de fora.

Arquivos:

- `deploy/tls/nginx-apinil.conf` — vhost do host: 80 só serve o desafio ACME e
  redireciona o resto para 443; 443 faz o proxy para o site e para `/restrito/`.
- `deploy/tls/install-tls.sh` — instala o vhost, emite/renova o certificado e
  configura o hook de recarga do nginx.
- `deploy/tls/check-tls.sh` — verifica o certificado publicado e falha se ele
  estiver expirado, não confiável ou perto de vencer.

### Instalação

Use um **nome DNS** sempre que possível: certificado de nome vale 90 dias e é
instalado pelo próprio plugin do certbot.

```bash
# Apontar sistema.apinil.com (A) para 104.161.32.245 e então:
sudo ./deploy/tls/install-tls.sh sistema.apinil.com admin@apinil.com
```

Só use IP se não houver nome disponível. O Let's Encrypt só emite certificado de
IP no perfil `shortlived`, com **160 horas** de validade e renovação a cada ~3
dias:

```bash
sudo ./deploy/tls/install-tls.sh 104.161.32.245 admin@apinil.com
```

O script é idempotente, desabilita vhosts antigos que disputem o `server_name`
(guardando cópia em `/etc/nginx/sites-enabled.apinil-backup-*`) e termina
validando o certificado publicado.

### Renovação

A renovação é automática (timer do certbot) e o hook
`/etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh` recarrega o nginx depois
de cada renovação — sem ele o certificado novo fica no disco sem entrar em uso.

```bash
sudo certbot renew --dry-run     # testa o ciclo completo
sudo certbot certificates        # datas e nomes
systemctl list-timers | grep certbot
```

O workflow `.github/workflows/tls.yml` roda `check-tls.sh` todo dia e o deploy
falha se o certificado não estiver válido, para uma expiração não passar
despercebida como já aconteceu.

> **Atenção:** HSTS não tem efeito quando o acesso é por IP (RFC 6797), e
> certificado de IP muda a cada ~3 dias. Migrar para um nome DNS resolve os dois.

---

## 🌿 Branches

| Branch | Descrição | Status |
|--------|-----------|--------|
| `main` | Branch principal - Produção | ✅ Estável |
| `cursor/apinil-static-deploy-0b69` | Deploy estático | 🔄 Ativo |
| `cursor/*` | Branches de desenvolvimento | 🔄 Diversos |

---

## 📁 Estrutura do Projeto

```
apinil/
├── .github/
│   └── workflows/
│       ├── deploy.yml              # Workflow de deploy automático
│       └── docker-image.yml        # Build de imagens Docker
├── auth/                           # Aplicação Python (contas)
│   ├── app.py
│   ├── financeiro.py
│   ├── painel.py
│   ├── bancos.py
│   ├── schema.sql
│   ├── requirements.txt
│   └── Dockerfile
├── public/                         # Site estático (Nginx)
│   ├── index.html
│   ├── assets/
│   └── [páginas e produtos]/
├── scripts/
│   └── install.sh                  # Script de instalação
├── deploy/
│   ├── known_hosts                 # Hosts SSH conhecidos
│   └── tls/                        # HTTPS do host (nginx + certbot)
│       ├── nginx-apinil.conf       # Vhost 80/443 e proxy para os containers
│       ├── install-tls.sh          # Instala TLS e renovação automática
│       └── check-tls.sh            # Verifica validade/confiança do certificado
├── docker-compose.yml              # Orquestração dos containers
├── Dockerfile                      # Build da imagem web (Nginx)
├── nginx.conf                      # Configuração do Nginx
├── .env.example                    # Template de ambiente
├── VERSION                         # Versão atual
├── CHANGELOG.md                    # Histórico de mudanças
└── README.md                       # Este arquivo
```

---

## 🔐 Segurança

- ✅ Autenticação SSH com chaves ED25519
- ✅ Controle de acesso por usuários na aplicação
- ✅ HTTPS em produção, versionado em `deploy/tls/` com renovação automática e checagem diária
- ✅ Secrets gerenciados via GitHub Actions
- ✅ Host key verification habilitado
- ✅ Banco de dados PostgreSQL com senha
- ✅ Variáveis sensíveis em `.env` (não commitado)

---

## 📝 Versioning

- Versão atual: consulte `VERSION` (também replicada em `version.txt` e em `public/version.txt`).
- Histórico: `CHANGELOG.md`.
- Tags: `vX.Y.Z` correspondem a releases estáveis; cada release dispara o deploy automático.
- **Rodapé do site:** lê `public/version.txt` (ex.: `0.9.18`).
- **Área restrita:** o menu lateral exibe a versão no formato `vX.Y.Z` (ex.: `v0.9.18`), definida em `APP_VERSION` no arquivo `auth/app.py`.
- Ao publicar uma versão, atualize os três arquivos de versão (`VERSION`, `version.txt`, `public/version.txt`), o `APP_VERSION` em `auth/app.py` e o `CHANGELOG.md`; depois crie a tag/release `vX.Y.Z`.

---

## 🤝 Fluxo de Desenvolvimento

```
1. Clone o repositório
   ↓
2. Crie/mude para uma branch de desenvolvimento (cursor/*)
   ↓
3. Faça suas alterações (site HTML/CSS ou app Python)
   ↓
4. Commit e push das mudanças
   ↓
5. Crie um Pull Request para main
   ↓
6. Após merge, criar uma release (v0.X.X)
   ↓
7. Deploy automático via GitHub Actions
```

---

## 🛠️ Contribuindo

1. Clone o repositório
2. Crie uma branch (`git checkout -b cursor/minha-feature`)
3. Commit suas mudanças (`git commit -m 'feat: descrição'`)
4. Push para a branch (`git push origin cursor/minha-feature`)
5. Abra um Pull Request para `main`

---

## 📄 Licença

© 2024 APINIL. Todos os direitos reservados.

---

**Última atualização:** Dezembro 2024  
**Versão do repositório:** Sincronizado com produção (104.161.32.245)
