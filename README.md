# APINIL

Aplicação web para controle integrado de contas a pagar e a receber com sistema robusto de controle de acesso por usuários.

## 📋 Sobre

APINIL é uma solução completa para gestão financeira que permite:

- **Controle de Contas a Pagar** - Gerenciar despesas e obrigações financeiras
- **Controle de Contas a Receber** - Acompanhar receitas e pagamentos esperados
- **Controle de Acesso** - Sistema de usuários com permissões granulares
- **Dashboard Integrado** - Visão consolidada da saúde financeira
- **Relatórios** - Análises detalhadas e exportações

## 🚀 Início Rápido

### Pré-requisitos

- Docker e Docker Compose instalados
- Git
- Acesso SSH configurado (para deploy)

### Instalação Local

```bash
# Clonar o repositório
git clone https://github.com/assumgo/apinil.git
cd apinil

# Verificar as branches disponíveis
git branch -a

# (Opcional) Trocar para uma branch de desenvolvimento
git checkout cursor/BRANCH_NAME

# Iniciar com Docker Compose
docker compose up -d

# Acessar a aplicação
# http://localhost:80
```

## 🔧 Configuração

### Variáveis de Ambiente

```bash
# Porta web (padrão: 80)
WEB_PORT=80

# Host de deploy (padrão: 104.161.32.245)
DEPLOY_HOST=104.161.32.245

# Porta SSH para deploy (padrão: 2289)
PORT_SSH=2289
```

### GitHub Actions Secrets

Configure os seguintes secrets em **Settings → Secrets and variables → Actions**:

| Secret | Descrição | Obrigatório |
|--------|-----------|-----------|
| `DEPLOY_USER` | Usuário SSH com sudo sem senha | ✅ Sim |
| `DEPLOY_SSH_KEY` | Chave privada SSH autorizada | ✅ Sim |
| `DEPLOY_HOST` | IP do servidor (padrão: 104.161.32.245) | ❌ Não |

## 📦 Deploy

### Deploy Automático

O repositório possui workflow GitHub Actions que permite deploy automático em duas situações:

#### 1. Por Release
```bash
# Criar uma release no GitHub (via interface ou CLI)
gh release create v1.0.0 --target main
```

#### 2. Manualmente
```bash
# Acionar workflow manualmente
gh workflow run deploy.yml -f ref=main
```

**Nota:** O deploy suporta qualquer branch ou tag do repositório.

### Deploy Manual

Caso precise fazer deploy manualmente no servidor:

```bash
ssh -i ~/.ssh/deploy_key -p 2289 \
  -o StrictHostKeyChecking=yes \
  deploy_user@104.161.32.245 \
  "sudo APP_DIR=/opt/apinil PORT=80 REF=main bash"
```

## 🌿 Branches

| Branch | Descrição | Status |
|--------|-----------|--------|
| `main` | Branch principal - Produção | ✅ Estável |
| `cursor/*` | Branches de desenvolvimento | 🔄 Em desenvolvimento |

### Branches de Desenvolvimento Ativas

- `cursor/apinil-static-deploy-0b69` - Deploy estático
- `cursor/cadastro-pessoa-financeiro-c6a3` - Cadastro financeiro
- `cursor/centro-custo-cadastro-c6a3` - Gestão de centros de custo
- `cursor/contas-pagar-plano-centro-c6a3` - Contas a pagar
- `cursor/deploy-ssh-2289-c4c0` - Configuração SSH
- `cursor/inicio-backup-historico-c6a3` - Backup histórico
- `cursor/inicio-receber-ordem-c6a3` - Recebimento de ordens
- `cursor/pessoas-pix-layout-c6a3` - Layout PIX
- `cursor/recibos-contas-pagar-c6a3` - Recibos
- `cursor/titulos-pesquisa-c6a3` - Pesquisa de títulos

## 📁 Estrutura do Projeto

```
apinil/
├── .github/
│   └── workflows/
│       └── deploy.yml              # Workflow de deploy automático
├── deploy/
│   └── known_hosts                 # Hosts SSH conhecidos
├── docker-compose.yml              # Configuração Docker (futuro)
├── .gitignore                       # Arquivos ignorados
└── README.md                        # Este arquivo
```

## 🔐 Segurança

- ✅ Autenticação SSH com chaves
- ✅ Controle de acesso por usuários
- ✅ Conexão HTTPS em produção
- ✅ Secrets gerenciados via GitHub Actions
- ✅ Host key verification habilitado

## 📝 Fluxo de Desenvolvimento

```
1. Clone o repositório
   ↓
2. Crie/mude para uma branch de desenvolvimento
   ↓
3. Faça suas alterações
   ↓
4. Commit e push das mudanças
   ↓
5. Crie um Pull Request para main
   ↓
6. Após merge, criar uma release
   ↓
7. Deploy automático via GitHub Actions
```

## 🤝 Contribuindo

1. Clone o repositório
2. Crie uma branch para sua feature (`git checkout -b feature/minha-feature`)
3. Commit suas mudanças (`git commit -m 'Adiciona minha feature'`)
4. Push para a branch (`git push origin feature/minha-feature`)
5. Abra um Pull Request

## 📞 Suporte

Para questões sobre deploy ou configuração, consulte os secrets e variáveis no GitHub Actions.

## 📄 Licença

© 2024 APINIL. Todos os direitos reservados.

---

**Última atualização:** Dezembro 2024
