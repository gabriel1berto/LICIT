-- Vertical Informática (19/nov/2026) — schema isolado de public/oncologia/pecas_automotivas.
-- Só editais abertos/futuros (busca PNCP status=recebendo_proposta) + itens deles.
-- Categoria/cobertura GET NÃO é gravada: calculada na leitura (conectar_informatica.py),
-- então ajuste no filtro_informatica.py vale na hora, sem script de recompute.

CREATE SCHEMA IF NOT EXISTS informatica;

CREATE TABLE IF NOT EXISTS informatica.editais (
    numero_controle_pncp      text PRIMARY KEY,
    uf                        text,
    codigo_ibge               integer,
    municipio_nome            text,
    orgao_nome                text,
    orgao_cnpj                text,
    unidade_nome              text,
    modalidade_licitacao_nome text,
    titulo                    text,
    descricao                 text,
    ano                       text,
    numero_sequencial         text,
    srp                       boolean,
    link_sistema_origem       text,
    data_publicacao_pncp      text,
    data_inicio_vigencia      text,   -- abertura de proposta (search API)
    data_fim_vigencia         text,   -- fim de proposta (ou vigência de ata em SRP/credenciamento)
    situacao_nome             text,
    cancelado                 boolean,
    valor_total_estimado      numeric,
    termos                    text[] NOT NULL DEFAULT '{}',
    coletado_em               timestamptz NOT NULL DEFAULT now(),
    itens_coletados_em        timestamptz
);

CREATE TABLE IF NOT EXISTS informatica.itens (
    numero_controle_pncp    text NOT NULL REFERENCES informatica.editais ON DELETE CASCADE,
    numero_item             integer NOT NULL,
    descricao               text,
    quantidade              numeric,
    unidade_medida          text,
    valor_unitario_estimado numeric,
    valor_total             numeric,
    material_ou_servico     text,
    beneficio_nome          text,
    orcamento_sigiloso      boolean,
    PRIMARY KEY (numero_controle_pncp, numero_item)
);

CREATE TABLE IF NOT EXISTS informatica.vocabulario_termos (
    termo              text PRIMARY KEY,
    total_ultima_busca integer,
    ultima_busca_em    timestamptz
);

CREATE INDEX IF NOT EXISTS editais_fim_idx ON informatica.editais (data_fim_vigencia);

-- Varredura por data (09/dez/2026, coletor_informatica.py --varredura): todo edital
-- aberto cujos itens já foram lidos. Sem informática → fica só aqui (não volta pra fila);
-- com informática → também vai pra editais/itens.
CREATE TABLE IF NOT EXISTS informatica.varredura_vistos (
    numero_controle_pncp text PRIMARY KEY,
    tem_informatica      boolean NOT NULL,
    n_itens              integer,
    categorias           text[] NOT NULL DEFAULT '{}',
    verificado_em        timestamptz NOT NULL DEFAULT now()
);

-- RLS ligada 09/dez/2026: nada acessa via anon/PostgREST; coletores e dashboard
-- usam DATABASE_URL (role postgres, dona das tabelas, passa por cima da RLS).
ALTER TABLE informatica.editais ENABLE ROW LEVEL SECURITY;
ALTER TABLE informatica.itens ENABLE ROW LEVEL SECURITY;
ALTER TABLE informatica.vocabulario_termos ENABLE ROW LEVEL SECURITY;
ALTER TABLE informatica.varredura_vistos ENABLE ROW LEVEL SECURITY;

-- Coletor (spec docs/specs/2026-12-16-coletor-informatica-design.md §3, 16/dez/2026).
-- Aditivo: só ADD COLUMN IF NOT EXISTS, nada é apagado/renomeado.
ALTER TABLE informatica.editais
    ADD COLUMN IF NOT EXISTS uasg              text,
    ADD COLUMN IF NOT EXISTS esfera            text,      -- F/E/M/D (orgaoEntidade.esferaId)
    ADD COLUMN IF NOT EXISTS capag             text,      -- 'Federal' | 'Estado A' | 'Mun B' | 'Mun n.d.'
    ADD COLUMN IF NOT EXISTS portal            text,
    ADD COLUMN IF NOT EXISTS modo_disputa      text,
    ADD COLUMN IF NOT EXISTS me_epp_resumo     text,      -- todos/alguns/nenhum
    ADD COLUMN IF NOT EXISTS habilitacao_flags text[],    -- parte 3 (leitura do TR)
    ADD COLUMN IF NOT EXISTS entrega           text,      -- parte 3
    ADD COLUMN IF NOT EXISTS pagamento         text,      -- parte 3
    ADD COLUMN IF NOT EXISTS modelo_proposta   boolean,   -- parte 3
    ADD COLUMN IF NOT EXISTS tr_status         text NOT NULL DEFAULT 'pendente',
    ADD COLUMN IF NOT EXISTS tr_lido_em        timestamptz,
    ADD COLUMN IF NOT EXISTS enriquecido_em    timestamptz;

ALTER TABLE informatica.itens
    ADD COLUMN IF NOT EXISTS ncm           text,
    ADD COLUMN IF NOT EXISTS catmat        text,
    ADD COLUMN IF NOT EXISTS categoria     text,         -- uma das 8 categorias-foco ou NULL
    ADD COLUMN IF NOT EXISTS criterio      text,         -- Menor preço / Maior desconto
    ADD COLUMN IF NOT EXISTS julgamento    text,         -- item/lote/global; NULL = não verificado (parte 3)
    ADD COLUMN IF NOT EXISTS numero_lote   text,         -- parte 3
    ADD COLUMN IF NOT EXISTS spec_tr       text,         -- parte 3
    ADD COLUMN IF NOT EXISTS spec_fonte    text,         -- parte 3
    ADD COLUMN IF NOT EXISTS tem_resultado boolean;

CREATE INDEX IF NOT EXISTS itens_categoria_idx ON informatica.itens (categoria) WHERE categoria IS NOT NULL;
CREATE INDEX IF NOT EXISTS editais_enriquecer_idx ON informatica.editais (data_fim_vigencia) WHERE enriquecido_em IS NULL;
