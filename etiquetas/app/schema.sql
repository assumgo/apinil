-- Projeto Etiquetas — tabelas (idempotente).
-- Compartilha o banco com a área restrita (app_user / app_session).

-- Grupos de acesso
CREATE TABLE IF NOT EXISTS etq_grupo (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome text NOT NULL,
    descricao text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS etq_grupo_nome_idx ON etq_grupo (lower(nome));

-- Usuários dos grupos (user_id referencia app_user.id, sem FK para não depender da ordem de migração)
CREATE TABLE IF NOT EXISTS etq_grupo_usuario (
    grupo_id bigint NOT NULL REFERENCES etq_grupo (id) ON DELETE CASCADE,
    user_id bigint NOT NULL,
    PRIMARY KEY (grupo_id, user_id)
);

-- Permissões por grupo ou por usuário
CREATE TABLE IF NOT EXISTS etq_permissao (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    grupo_id bigint REFERENCES etq_grupo (id) ON DELETE CASCADE,
    user_id bigint,
    chave text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS etq_permissao_grupo_idx
    ON etq_permissao (grupo_id, chave) WHERE grupo_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS etq_permissao_user_idx
    ON etq_permissao (user_id, chave) WHERE user_id IS NOT NULL;

-- Impressoras (Zebra/Elgin)
CREATE TABLE IF NOT EXISTS etq_impressora (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome text NOT NULL,
    marca text NOT NULL DEFAULT 'zebra',
    modelo text NOT NULL DEFAULT '',
    linguagem text NOT NULL DEFAULT 'zpl',
    conexao text NOT NULL DEFAULT 'rede',
    endereco text NOT NULL DEFAULT '',
    porta integer NOT NULL DEFAULT 9100,
    nome_local text NOT NULL DEFAULT '',
    dpi integer NOT NULL DEFAULT 203,
    largura_mm numeric(6, 2) NOT NULL DEFAULT 100,
    altura_mm numeric(6, 2) NOT NULL DEFAULT 50,
    gap_mm numeric(6, 2) NOT NULL DEFAULT 3,
    margem_mm numeric(6, 2) NOT NULL DEFAULT 0,
    ativo boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT etq_impressora_marca_chk CHECK (marca IN ('zebra', 'elgin')),
    CONSTRAINT etq_impressora_ling_chk CHECK (linguagem IN ('zpl', 'epl')),
    CONSTRAINT etq_impressora_conexao_chk CHECK (conexao IN ('rede', 'usb'))
);

-- Fontes de dados
CREATE TABLE IF NOT EXISTS etq_fonte (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome text NOT NULL,
    tipo text NOT NULL DEFAULT 'manual',
    config text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT etq_fonte_tipo_chk CHECK (tipo IN ('manual', 'csv', 'consulta', 'http'))
);

-- Modelos de etiqueta
CREATE TABLE IF NOT EXISTS etq_modelo (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome text NOT NULL,
    descricao text NOT NULL DEFAULT '',
    largura_mm numeric(6, 2) NOT NULL DEFAULT 100,
    altura_mm numeric(6, 2) NOT NULL DEFAULT 50,
    dpi integer NOT NULL DEFAULT 203,
    origem text NOT NULL DEFAULT 'manual',
    artefato_zpl text NOT NULL DEFAULT '',
    artefato_epl text NOT NULL DEFAULT '',
    preview_path text NOT NULL DEFAULT '',
    btw bytea,
    criado_por text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT etq_modelo_origem_chk CHECK (origem IN ('manual', 'importado'))
);

-- Campos do modelo
CREATE TABLE IF NOT EXISTS etq_campo (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    modelo_id bigint NOT NULL REFERENCES etq_modelo (id) ON DELETE CASCADE,
    ordem integer NOT NULL DEFAULT 0,
    tipo text NOT NULL DEFAULT 'texto',
    x_mm numeric(6, 2) NOT NULL DEFAULT 0,
    y_mm numeric(6, 2) NOT NULL DEFAULT 0,
    largura_mm numeric(6, 2) NOT NULL DEFAULT 0,
    altura_mm numeric(6, 2) NOT NULL DEFAULT 0,
    fonte text NOT NULL DEFAULT 'A',
    tamanho integer NOT NULL DEFAULT 30,
    rotacao integer NOT NULL DEFAULT 0,
    alinhamento text NOT NULL DEFAULT 'left',
    conteudo text NOT NULL DEFAULT '',
    tag text NOT NULL DEFAULT '',
    fonte_id bigint REFERENCES etq_fonte (id) ON DELETE SET NULL,
    CONSTRAINT etq_campo_tipo_chk CHECK (
        tipo IN ('texto', 'barcode', 'qr', 'linha', 'retangulo', 'imagem')
    )
);

CREATE INDEX IF NOT EXISTS etq_campo_modelo_idx ON etq_campo (modelo_id, ordem);

-- Log de impressões
CREATE TABLE IF NOT EXISTS etq_impressao (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    modelo_id bigint REFERENCES etq_modelo (id) ON DELETE SET NULL,
    impressora_id bigint REFERENCES etq_impressora (id) ON DELETE SET NULL,
    usuario text NOT NULL DEFAULT '',
    quantidade integer NOT NULL DEFAULT 1,
    dados text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'ok',
    mensagem text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS etq_impressao_created_idx ON etq_impressao (created_at DESC);

-- Subtipo do campo (ex.: tipo do código de barras: code128, ean13, code39)
ALTER TABLE etq_campo ADD COLUMN IF NOT EXISTS subtipo text NOT NULL DEFAULT '';

-- Arquivo de origem (nome original do .btw/.lbl/ZPL/EPL) e pré-visualização (imagem)
ALTER TABLE etq_modelo ADD COLUMN IF NOT EXISTS arquivo_nome text NOT NULL DEFAULT '';
ALTER TABLE etq_modelo ADD COLUMN IF NOT EXISTS preview bytea;

-- Gap (intervalo) entre etiquetas, em mm, usado no comando Q do EPL2
ALTER TABLE etq_impressora ADD COLUMN IF NOT EXISTS gap_mm numeric(6, 2) NOT NULL DEFAULT 3;

-- Margem superior (mm): desloca o conteúdo para baixo ao imprimir
ALTER TABLE etq_impressora ADD COLUMN IF NOT EXISTS margem_mm numeric(6, 2) NOT NULL DEFAULT 0;

-- Imprimir o código importado como veio (fidelidade total, sem regerar dos campos)
ALTER TABLE etq_modelo ADD COLUMN IF NOT EXISTS fidelidade boolean NOT NULL DEFAULT false;

-- Fila de conversão de etiquetas importadas (agente Windows/BarTender)
CREATE TABLE IF NOT EXISTS etq_conversao (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    modelo_id bigint NOT NULL REFERENCES etq_modelo (id) ON DELETE CASCADE,
    status text NOT NULL DEFAULT 'pendente',
    mensagem text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT etq_conversao_status_chk CHECK (status IN ('pendente', 'processando', 'ok', 'erro'))
);

CREATE INDEX IF NOT EXISTS etq_conversao_status_idx ON etq_conversao (status, created_at);
