# LICIT

Empresa individual (CNPJ 46.552.201/0001-00) que participa de licitações públicas. Duas verticais hoje — ver "Verticais" abaixo. Contexto completo do negócio (riscos, fórmulas, habilitação, Notion): `CLAUDE.md`.

Documento organizado em 3 partes: **espinha dorsal** (ferramentas e arquitetura comuns às 2 verticais), **Anexo — Vertical Pneu** (negócio ativo) e **Anexo — Vertical Oncológico** (exploração de mercado). Nomes de seção não mudam quando referenciados de outro lugar (CLAUDE.md, memória) — só a posição física foi reorganizada.

---

# PARTE 1 — ESPINHA DORSAL

## Verticais

| Vertical | Status | O que já roda |
|---|---|---|
| **Pneu** | Ativo — vende de verdade pro governo | Radar → análise → cotação → habilitação → proposta, ponta a ponta (ver Anexo Pneu) |
| **Oncológico** | Exploração de mercado (iniciado 23/jul/2026) | Só coleta/classifica/mostra tamanho de mercado — vitrine, não vende ainda (ver Anexo Onco) |
| **Informática** | Radar (iniciado 19/nov/2026) — foco periférico fornecido pela GET | Radar de editais abertos/futuros com selo de cobertura GET; análise/cotação ainda manuais (ver Anexo Informática) |

Cada vertical tem seu pipeline de mercado próprio (`analise/` pra pneu, `analise_onco/` pra onco) na mesma arquitetura — ver "Estrutura" abaixo. O que muda é o vocabulário/regra do filtro de classificação e se o resto do fluxo comercial (cotação/habilitação/proposta) já existe por trás.

## Estrutura

```
licit/
├── pncp_radar.py            [Pneu] Radar diário — busca edital novo no PNCP, envia email. Resiliente a queda:
│                            ciclo de 10 tentativas, se falhar avisa por email (1x) e repete a cada
│                            30min até conseguir (job do GH Actions com budget de tempo maior pra isso).
│                            Achado 17/ago/2026: "EXCLUSIVO LOCAL OU REGIONAL" (participação restrita a
│                            ME/EPP de um município/microrregião, via lei local) não existe em nenhum campo
│                            da API do PNCP — só na capa do PDF do Aviso/Edital. Radar baixa 1-2 docs (só
│                            dos candidatos já confirmados como pneu real, não de todo hit "pneu") e faz
│                            match por regex — sinaliza no email (🌎), não descarta o edital sozinho.
├── analisa_edital.py        [Pneu] Camada 1. Baixa edital via API PNCP (pdf/docx/txt/html), Claude extrai JSON → card Notion.
│                            Trava (ExtracaoInsuficiente) se o documento não puder ser lido com confiança —
│                            nunca analisa sem base documental real. Usa valorTotalEstimado oficial do PNCP
│                            (api/consulta/v1), não o texto livre. Anexa os documentos originais no card.
│                            Card inclui recomendação "evoluir_parecer_juridico" (sim/não + motivo) —
│                            não chama a Camada 2 sozinho, só sinaliza se vale a pena rodar.
├── parecer_juridico.py      [Pneu] Camada 2, script SEPARADO — só roda manualmente, nunca encadeado pela Camada 1.
│                            Lê analise_{cnpj}_{ano}_{seq}.json (saída da Camada 1) + arsenal_juridico.md
│                            inteiro, gera recomendações ARS-XX (cada uma com baseado_em + confiança),
│                            escreve seção própria no card. Nunca presume fato com "fonte": null da Camada 1.
├── bransales_scraper.py     [Pneu] Cotação — Bransales Atacadista
├── cantu_scraper.py         [Pneu] Cotação — Cantu / SpeedMax B2B
├── gp_scraper.py            [Pneu] Cotação — GP Fácil (cookies exportados — reCAPTCHA bloqueia login direto)
├── green_scraper.py         [Pneu] Cotação — PneuGreen (só ele valida se a medida do produto bate com a pedida
│                            antes de aceitar — os outros 3 usam URL estruturada por medida, mais seguro)
├── notion_upload.py         [Pneu] Upload resultado Bransales → Notion (REST API)
├── cantu_upload.py          [Pneu] Upload resultado Cantu → Notion (REST API)
├── preencher_planilha_precificacao.py  [Pneu] Preenche cópia da planilha modelo (Sheets) com resultado dos
│                            4 scrapers + referência do edital — ver Anexo Pneu § Precificação
├── inmetro_lookup.py        [Pneu] Busca certificado INMETRO no ProdCert oficial (Portaria 379/2021,
│                            pneus). Rodar só pros itens marcados "x" na coluna AA da planilha
│                            (Produto Escolhido) — nunca pra todos os candidatos, ver CLAUDE.md §15.5
├── precificacao_gsheets.py  [Pneu] ⚠️ DEPRECADO — hardcoded pro Cantagalo (jun/2026), não usar em edital novo
├── sample_objeto.py         [Pneu] Script de exploração pontual da API PNCP (objetoCompra)
├── items_X.json / results_X_*.json / analise_X.json   [Pneu] Input/output de cotação por edital
│                            (gitignorado — dado local, nome muda por processo)
│
├── analise/                 [Pneu] Pipeline de mercado (dado público PNCP)
│   ├── coletor_pncp.py         Fase 1 — descobre editais (API de busca), grava em Postgres
│   ├── coletor_pncp_detalhe.py Fase 2 — baixa detalhe+itens+resultado de cada edital da fila
│   ├── filtro_pneu.py          Filtro compartilhado "é pneu de verdade?" (regex + regras) — achados
│   │                           por rodada: ver Anexo Pneu § Auto-aperfeiçoamento do filtro
│   ├── test_filtro_pneu.py     Regressão do filtro (39 casos — histórico completo no próprio arquivo)
│   ├── pneu_medida_matcher.py  Matching determinístico de medida (tupla largura/perfil/aro),
│   │                           reusado pelo cotacao_master/ — ver Anexo Pneu § Ciclo de match
│   ├── conectar_pncp.py        Queries do schema `public` (mercado PNCP) usadas pelo dashboard —
│   │                           inclui carregar_editais_abertos() (ver Anexo Pneu § Radar de Editais)
│   │                           e carregar_itens_fracasso() (ver Anexo Pneu § Desertos & Fracassos)
│   ├── conectar_cotacao_master.py  Queries do schema `cotacao_fornecedor` (ver Anexo Pneu § Cotação Master)
│   ├── ui_explicacao.py        Padrão de explicabilidade local (16/jul/2026) — cabecalho_pagina()
│   │                           (pergunta+fonte no topo) e regra() (expander "Regra e cálculo")
│   ├── dashboard_common.py     Estilo/cores/loaders compartilhados entre as páginas do dashboard —
│   │                           inclui dominio_de()/portal_de()/PORTAIS_CONHECIDOS (movidos de
│   │                           radar_abertos.py 14/ago/2026, agora 2 páginas usam)
│   ├── .streamlit/config.toml  Tema escuro (16/jul/2026) — ver "Tema e paleta" abaixo
│   ├── dashboard_pncp.py       Entrypoint do dashboard (Streamlit multi-page — `st.navigation`)
│   ├── views/                  Conteúdo de cada página do dashboard (Mercado PNCP + Radar de Editais +
│   │                           Radar de Fornecedor + Peças Automotivas + Informática)
│   ├── assets/radar_fornecedor.html  Página do Radar de Fornecedor (09/nov/2026): snapshot estático da base
│   │                           Notion "📫 Fornecedores e portais" (113 fornecedores), mapa por UF + fila de
│   │                           prioridade de contato. Atualizar = regenerar o HTML, não lê banco/Notion ao vivo
│   ├── coletor_pecas.py        [Peças Automotivas, 17-19/ago/2026] Fase 1 só — busca óleo lubrificante/
│   │                           graxa/filtro (ar/óleo/combustível)/bateria automotiva/amortecedor na API
│   │                           de busca, grava em schema `pecas_automotivas` (isolado de `public`/
│   │                           `oncologia`). Exploração de mercado, mesmo estágio do Onco — sem fase 2
│   │                           (detalhe/item) nem cotação de fornecedor, decisão deliberada de ficar
│   │                           enxuto (ver conversa 19/ago/2026). Desde 05/out/2026 busca só
│   │                           `status=recebendo_proposta` (até 25 páginas/termo) e roda todo dia
│   │                           via `.github/workflows/pecas_coletor_editais.yml` — antes era rodada
│   │                           manual única e o radar ficou vazio por base velha.
│   ├── filtro_pecas.py         Classifica o OBJETO do edital (Peças / Serviço com peças / nenhum) — a busca
│   │                           do PNCP casa o termo nos itens, então "amortecedor" trazia móvel planejado.
│   │                           Radar filtra por isso desde 05/out/2026. Testes: test_filtro_pecas.py.
│   ├── conectar_pecas.py       Query única (carregar_editais_abertos_pecas) — "aberto" decidido por
│   │                           situacao_nome + data_fim_vigencia (dataFimVigencia do search API),
│   │                           sem precisar de fase 2 pra isso.
│   ├── coletor_informatica.py  [Informática, 19/nov/2026] Busca 14 termos (nobreak, monitor, teclado, mouse,
│   │                           headset, projetor, SSD, computador...) com `status=recebendo_proposta`
│   │                           (abertos + futuros) e coleta os ITENS de cada edital. Schema `informatica`
│   │                           (`schema_informatica.sql`). Busca via `informatica_coletor.yml`, itens via `informatica_itens.yml`.
│   ├── filtro_informatica.py   Categoria do item + cobertura do catálogo GET (sim/talvez/não) + selo do
│   │                           edital. A categoria ampla segue calculada na LEITURA (radar); a categoria-foco
│   │                           (`categoria_foco()`, 8 classes) é gravada em `itens.categoria`.
│   │                           Testes: test_filtro_informatica.py.
│   ├── campos_informatica.py   Campos do Coletor (UASG, esfera, CAPAG, portal, ME/EPP, NCM/CATMAT...) a partir
│   │                           do JSON da API; funções puras. Testes: test_campos_informatica.py.
│   ├── medir_categoria_informatica.py  Mede (e, com --aplicar, grava em lote) o impacto de mudança no filtro
│   │                           na base inteira (§7.15). Testes: test_medir_categoria_informatica.py.
│   ├── conectar_informatica.py Editais abertos/futuros + itens classificados (usado por views/radar_informatica.py).
│   ├── recomputar_filtro.py    Reaplica filtro_pneu.py sem reraspar (quando o filtro muda)
│   ├── migrar_para_supabase.py Migração one-shot SQLite → Postgres (já rodada, mantida por histórico)
│   ├── schema_supabase.sql     Schema das 6 tabelas (schema `public`, mercado PNCP)
│   └── requirements.txt        Deps desse pipeline (psycopg2+psycopg v3, streamlit, plotly, curl_cffi...)
│
├── analise_onco/            [Onco] Pipeline de mercado para medicamentos oncológicos (espelha analise/,
│   │                        iniciado 23/jul/2026 — vitrine de capacidade, não vende oncológico
│   │                        ainda: ver `views/mais_no_licit.py`)
│   ├── coletor_onco.py         Fase 1 — busca por LISTA de termos (genérico+marca, ~86 termos),
│   │                           não 1 termo fixo como o de pneu — grava em schema `oncologia`
│   ├── coletor_onco_detalhe.py Fase 2 — detalhe+itens+resultado por edital (mesmo padrão do de pneu)
│   ├── filtro_onco.py          Filtro "é medicamento oncológico de verdade?" — match por substring
│   │                           normalizado (case/acento-insensível) contra genéricos+marcas, com
│   │                           exclusão de uso duplo (mesma substância tem indicação não-oncológica:
│   │                           osteoporose/reumatologia/dermatologia/oftalmologia) — achados por
│   │                           rodada: ver Anexo Onco § Auto-aperfeiçoamento do filtro oncológico
│   ├── test_filtro_onco.py     Regressão do filtro (39 casos — histórico completo no próprio arquivo)
│   ├── recomputar_filtro_onco.py  Reaplica filtro_onco.py sem rebuscar API (espelha recomputar_filtro.py)
│   ├── conectar_onco.py        Queries do schema `oncologia` usadas pelo dashboard
│   ├── dashboard_onco.py + dashboard_common_onco.py  Dashboard Streamlit (multi-página, espelha dashboard_pncp.py)
│   ├── views/                  Conteúdo de cada página — inclui `mais_no_licit.py` (vitrine de
│   │                           possibilidades: capacidade já validada na plataforma, sem citar
│   │                           a vertical de origem, apresentada como próxima prioridade)
│   └── requirements.txt
│
├── cotacao_master/           [Pneu] Coleta diária de preço direto nos 4 distribuidor (ver Anexo Pneu § Cotação Master)
│   ├── *_scraper_master.py     Cópia dos 4 scrapers de edital, adaptada (sem limite de candidato,
│   │                           ficha técnica sempre) — originais na raiz NUNCA são alterados
│   ├── cotacao_master.py       Orquestrador — roda os 4 sequencial, grava no Supabase
│   ├── classificador_alias.py  Regra determinística (zero custo de token) pra sinalizar produto
│   │                           reforçado/comercial (sufixo C, índice de carga duplo, Lonas, Van)
│   └── requirements.txt
│
├── schema_cotacoes_diarias.sql  [Pneu] Schema do schema `cotacao_fornecedor` (medidas/aliases_medida/cotacoes)
├── medidas_prioritarias.json    [Pneu] Config versionada — lista de medida cotada diariamente
│
└── .github/workflows/        Automação (ver abaixo)
```

## Automação (GitHub Actions)

| Workflow | Vertical | Quando roda | O que faz |
|---|---|---|---|
| `pncp_radar.yml` | Pneu | dias úteis, 5h BRT | Radar diário → email |
| `pncp_coletor_editais.yml` | Pneu | diário, ~meia-noite BRT (+ manual) | Fase 1 — reescaneia as 27 UFs pra achar edital novo (`--reset`, ver docstring de `coletor_pncp.py`) |
| `pncp_coletor_detalhe.yml` | Pneu | a cada ~5h30 | Fase 2 — processa fila pendente (editais novos entram sozinhos) |
| `onco_coletor_editais.yml` | Onco | diário | Fase 1 onco — busca todos os termos do vocabulário (`analise_onco/coletor_onco.py`) |
| `onco_coletor_detalhe.yml` | Onco | periódico | Fase 2 onco — processa fila pendente (`coletor_onco_detalhe.py`) |
| `cotacao_master.yml` | Pneu | diário, 12h UTC / 9h BRT | Ver Anexo Pneu § Cotação Master |
| `informatica_coletor.yml` | Informática | 2x/dia, 05:30 e 11:30 UTC (+ manual) | Só a busca por termo (`--so-busca`, ~30 min, timeout 45) |
| `informatica_itens.yml` | Informática | a cada 3h (+ manual) | Itens pendentes (teto 400 editais, ~20 min) + `--enriquecer` do recorte da planilha (teto 400 editais / 25 min). Separado da busca em 16/dez/2026: a rodada única passava de 2h e o runner caiu no meio |

Fase 2 não descobre edital novo sozinha — só fase 1 faz isso (API não permite paginar por data). Rodar `coletor_pncp.py --reset` é a única forma de achar processo novo.

## Auto-aperfeiçoamento dos filtros de classificação (processo comum)

Regra fixada em `CLAUDE.md` §17.15/16, mesma cadência do §17.14 (mensal, último dia útil
— compartilha o lembrete de calendário, ver `feedback_licit_cotacao_master_autoaperfeicoamento`
na memória). Vale igual pras 2 verticais (`filtro_pneu.py` e, desde 23/jul/2026,
`filtro_onco.py`) — **resultado de cada rodada (bugs, impacto medido) mora no anexo da
vertical correspondente, não aqui** (regra "1 dono só", CLAUDE.md §17.12).

2 investigações separadas, cada rodada:

1. **Falso positivo/negativo no filtro item-a-item** — cruza a classificação gravada
   (`itens.eh_pneu` / `itens.eh_medicamento_onco`) contra o campo estruturado
   `material_ou_servico` (sinal barato, nunca usado por padrão) + amostra os buckets de
   risco. Todo bug achado vira teste de regressão **antes** do fix (prova que é bug de
   verdade), depois o fix, depois **medir o impacto na base inteira** (quantos itens
   mudariam de classificação) antes de aplicar via `recomputar_filtro.py`/
   `recomputar_filtro_onco.py` — repetir a medição até estabilizar (achado 14/jul/2026:
   um fix mal calibrado regride caso que já funcionava; só medição contra a base real
   pega isso).
2. **Cobertura da busca (fase 1)** — pra pneu, `TERMO_BUSCA` é 1 palavra só ("Pneu"):
   testar se edital com pneu "escondido" escapa, buscando termo mais amplo/adjacente na
   API ao vivo e **confirmando item a item** se os "novos" achados são reais. Pra onco, a
   fase 1 já busca por LISTA de termos (não é gargalo de termo único) — o risco de
   cobertura é **vocabulário incompleto**: testar fármaco de peso comercial ainda não
   cadastrado contra a base já coletada (coocorrência) e sinalizar risco de uso duplo
   antes de adicionar.

**Subagente que audita nunca aplica sozinho em produção** — regra dura fixada 23/jul/2026
depois de um incidente real (subagente alucinou aprovação e rodou o recompute sozinho),
ver `CLAUDE.md` §17.16.

## Tema e paleta (skill dataviz)

Paleta categórica/diverging validada pela skill `dataviz` (`references/palette.md`) desde
14/jul/2026 (`PALETA_CATEGORICA_8`, `DIVERGING_POLO_NEG/NEUTRO/POS` em `dashboard_common.py`)
— mas os gráficos já assumiam fundo escuro (`COR_GRID_DARK`, `COR_INK_DARK`) sem o dashboard
ter tema escuro configurado, rodando no claro padrão do Streamlit (achado 16/jul/2026: causa
raiz do visual "descombinado"). `analise/.streamlit/config.toml` fixa `base="dark"` com as
mesmas cores de chrome escuro da paleta (`#0d0d0d` fundo de página, `#1a1a19` superfície,
`#2a78d6` cor primária = slot 1 categórico). Testado nas 7 páginas, sem regressão.

Status palette (fixa, nunca themed — `COR_STATUS_CRITICAL/WARNING/GOOD` em
`dashboard_common.py`) é reservada pra estado (urgência/alerta), nunca reusada como cor
categórica de série — sempre com ícone/label junto (usada 1ª vez no Kanban de Editais
Abertos, ver Anexo Pneu).

## Setup

Variáveis de ambiente (`.env`, nunca commitado):

```
NOTION_TOKEN, NOTION_DB_ID
ANTHROPIC_API_KEY
BRANSALES_EMAIL, BRANSALES_PASSWORD
CANTU_EMAIL, CANTU_PASSWORD
GREEN_EMAIL, GREEN_PASSWORD
DATABASE_URL              # Postgres/Supabase, pooler transaction mode
```

`credentials.json`/`token.json` (OAuth Google Sheets, gitignorados) — setup de 1x só, ver docstring de `preencher_planilha_precificacao.py`.

Radar (`requirements_radar.txt`) e pipelines de mercado (`analise/requirements.txt`,
`analise_onco/requirements.txt`) têm dependências separadas de propósito — o radar não
precisa puxar `psycopg2`/`streamlit`.

**Bug corrigido 01/out/2026 — dash "Radar de Editais" (`/radar_abertos`) fora do ar:**
Streamlit Cloud passou a rodar o app em Python 3.14 (bleeding edge — `runtime.txt` pedindo
3.12 não é mais respeitado pela plataforma, pin ficou obsoleto), e `psycopg2-binary` ainda
não tem wheel pra 3.14 — `create_engine(DATABASE_URL)` em `conectar_pncp.py` quebrava com
`ModuleNotFoundError` na resolução do dialect do SQLAlchemy. Fix: adicionado `psycopg[binary]`
(driver v3, com wheel pra 3.14) ao `analise/requirements.txt`, junto do `psycopg2-binary`
já existente — não depende de mexer no painel do Streamlit Cloud. Mesmo requirements.txt
cobre todas as páginas do dashboard (`conectar_pncp.py`, `conectar_pecas.py`,
`conectar_cotacao_master.py` usam o mesmo padrão `create_engine`).

`cotacao_master.yml` (GitHub Actions) roda em nuvem, não lê `.env` — precisa dos mesmos pares
acima (`BRANSALES_EMAIL/PASSWORD`, `CANTU_EMAIL/PASSWORD`, `GREEN_EMAIL/PASSWORD`,
`DATABASE_URL`) cadastrados como **Secrets do repo** (Settings → Secrets and variables →
Actions), mais `GP_COOKIES_JSON` (conteúdo inteiro do `gp_cookies.json`, escrito em arquivo por
um step do workflow). Bransales não entra — roda só local (ver Anexo Pneu § Cotação Master).

## Segurança

- `.env`, `gp_cookies.json`, `credentials.json`/`token.json` (OAuth Google Sheets) — gitignorados, nunca commitados
- Credenciais dos distribuidores viveram hardcoded no código, repo público, entre 29/jun e 07/jul/2026 (commit `2456dcf` corrigiu, moveu pra `.env`) — histórico antigo do git ainda contém as senhas removidas; **trocar as 3 senhas nos portais (Bransales/Cantu/PneuGreen) e avaliar reescrever o histórico do git** enquanto o repo for público
- RLS habilitado nas 6 tabelas do Supabase (sem policy — acesso só via `DATABASE_URL`/service role, que faz bypass)

---

# PARTE 2 — ANEXO: VERTICAL PNEU (negócio ativo)

## Fluxo do negócio

```
RADAR (pncp_radar.py)              → email diário com edital novo publicado no PNCP
ANÁLISE DE EDITAL (analisa_edital.py) → baixa docs do PNCP, Claude extrai critérios → card Notion
                                       → card recomenda (ou não) evoluir pro parecer jurídico
PARECER JURÍDICO (parecer_juridico.py) → Camada 2, manual, só se recomendado — lê arsenal_juridico.md
                                       + fatos da Camada 1, gera recomendações ARS-XX no card
COTAÇÃO (*_scraper.py)             → busca preço em cada distribuidor
PRECIFICAÇÃO (preencher_planilha_precificacao.py) → planilha Sheets (modelo no Drive)
HABILITAÇÃO                        → checklist de documentação da empresa (Notion)
PROPOSTA                           → carta espelha linguagem do edital, preço = custo × 1.24
CICLO DE APRENDIZADO               → após sessão, compara nossa cotação vs resultado real (Notion)
```

## Auto-aperfeiçoamento do filtro (`filtro_pneu.py`)

Processo comum descrito na espinha dorsal (ver acima) — esta seção só guarda os
**resultados de cada rodada**.

**Achado 16/jul/2026 — contaminação de `categoria` (não é falso positivo/negativo de `eh_pneu`,
é classificação errada dentro dos itens já corretos):**
- `RE_CATEGORIA_CAMINHAO` só cobria aro 17-19,5 (ônibus) e 22-29 (caminhão) via "R" — perdia aro
  solto sem R (16.5/20.5), notação decimal de OTR/agrícola (17.5-25, 12.4-24 — largura decimal
  nunca existe em pneu de passeio) e notação antiga inteira de caminhão (750-16, 1000-20 —
  largura ≥600mm, impossível em passeio). Fix cobre as 3, com `\b` logo após o 1º grupo decimal
  pra não reinterpretar número de decreto formatado "5.123" como largura de pneu (bug de
  backtracking, fechado). **8.565 de 33.804 itens "Passeio" migraram pra "Caminhão"** (25.238 →
  24.958, restante foi pro fix de moto abaixo).
- `RE_CATEGORIA_MOTO_NOTACAO` (novo) — notação de moto sem palavra-chave ("90/90-18",
  "110/90-17") caía em "Passeio". Exige o trio completo largura/perfil/aro (aro obrigatório, não
  opcional) — com aro opcional, par solto de índice de carga/velocidade ("IC 82/88") virava falso
  positivo. **281 itens migraram pra "Moto"** (574 → 855).
- Medição contra a base real antes de aplicar, `recomputar_filtro.py` rodado 16/jul/2026 —
  distribuição final: Passeio 24.958, Caminhão 11.417, Câmara de ar 6.934, Agrícola 1.101,
  Moto 855 (161.491 itens reprocessados, `eh_pneu=TRUE` inalterado em 46.654 — só `categoria`
  mudou, nenhum item entrou/saiu do filtro).

**Rodada 23/jul/2026 (auditoria avançada, 3ª rodada) — 12 bugs corrigidos, 147/163.876
itens mudariam (0,09% da base), `recomputar_filtro.py` rodado — `eh_pneu=TRUE` foi de
47.258 → 47.313 (+55):**

Falso positivo (46 itens, ~R$4,82 milhões tirados da métrica — todos veículo/serviço
classificado como pneu):
- Boilerplate de especificação técnica antes do nome do veículo ("Esp. Mínimas.",
  "CONTENDO NO MÍNIMO AS SEGUINTES ESPECIFICAÇÕES...", "DESCRIÇÃO COMPLETA SOMENTE NO
  EDITAL -", "Características Gerais do Veículo:Tipo:") quebrava a âncora de início —
  6 veículos inteiros (ambulâncias R$127-427k, hatch R$85,8k, micro-ônibus R$829,9k,
  ônibus R$1,485 milhão) escapavam.
- "Automóvel"/"automotor", "minivan" grudado (sem espaço), "unidade ODONTOLÓGICA/DE
  VACINAÇÃO móvel" (qualificador entre "unidade" e "móvel"), "triciclo", "reboque"/
  "carretinha" nunca estiveram na lista de veículo (`RE_VEICULO_INICIO`).
- Typos não reconhecidos: "concerto" sem preposição, "raparo" (erro de "reparo").
- "Recape" (jargão de recapagem) e "reforma de pneu" nunca excluíam.
- Locação MENSAL de veículo (só "diária" era coberta).

Falso negativo (101 itens — maior achado da rodada):
- **"Câmaras" no plural nunca era reconhecido** (`RE_CAMARA_INICIO`/`RE_CAMARA_GENERICA`
  só aceitavam singular) — catálogo real de câmara de caminhão/OTR/moto é quase sempre
  plural e usa medida fora do formato estrito `.../..R..`. Sozinho responde por 101 dos
  147 itens (R$22,9 mil recuperados).

Ângulos que não acharam nada (robustez confirmada): NCM (campo nunca populado nesta
base), `criterio_julgamento_nome`.

**Rodada 04/ago/2026 (achado via análise manual de edital, não auditoria em massa) — 1
bug corrigido, 6/167.376 itens mudariam (0,004% da base), `recomputar_filtro.py`
rodado — `eh_pneu=TRUE` foi de 48.193 → 48.187 (-6):**

Falso positivo (6 itens, todos a mesma frase): "Câmara Conservação"/"Câmara de
conservação de vacinas" (geladeira/frigobar de vacina, equipamento de saúde) batia
`RE_CAMARA_GENERICA` + alguma dimensão do equipamento (ex: voltagem "127/220") batia
`RE_MEDIDA_AMPLA` por coincidência — mesma classe do bug já corrigido de "câmara
refrigerada/frigorífica" (ver Anexo, achado anterior), só que com a palavra
"conservação" em vez de "refrigerada/fria/frigorífica", não coberta pela exclusão
`RE_CAMARA_NAO_PNEU` até então. Achado ao analisar manualmente um card do Kanban
"Radar de Editais" (Prefeitura de Fazenda Rio Grande-PR, emenda parlamentar de saúde,
72 itens — nenhum pneu de verdade, o card só existia por causa desse item 9).

**Rodada 14/ago/2026 (validação cruzada com extração nacional independente,
market-scan-2026 — bulk download sem keyword, ver projeto irmão em CLAUDE.md §2) — 1 bug achado,
NÃO corrigido (decisão explícita do usuário, "a margem de erro está ótima, não
vamos mexer"):**

Cruzados 88 processos distintos de pneu Deserto/Fracassado (achados pelo
market-scan bulk, sem depender de busca por termo) contra a tabela `editais`
do LICIT (achada via `q=Pneu`) — **87/88 (98,9%) apareceram**, cobertura de
Fase 1 muito melhor do que o risco documentado em §17.15/16 do CLAUDE.md fazia
temer. O 1 que faltou é ruído real (item de carreta agrícola, não pneu).

Dos 87, **70 tinham item marcado `eh_pneu=TRUE`; 17 não.** Auditoria manual dos
17: 16 são ruído genuíno (corretamente excluídos), mas **1 é falso negativo
real** — processo `18017400000175-1-000021/2026` (MG), 6 itens de pneu
genuínos somando **R$275.858** (Caminhão 275/80-22.5 R$70k×2, Agrícola/OTR
17.5-25 R$55k×2, Passeio 215/65-16C R$19k, 205/65-16 R$6,6k), todos com
prefixo `"Item 4. Pneu 275 / 80 - 22.5 RADIAL"`. `RE_PREFIXO_IGNORAR` cobre
`"Lote N -"` e `"N -"` bare mas **não cobre `"Item N."` (palavra "Item" por
extenso + ponto)** — mesmo padrão bateu em `14662467000101-1-000016/2026`
(valor R$0, irrelevante, mas confirma que não é caso isolado).

Fix seria 1 linha (`item\s+\d+[.\-–]\s*` como nova alternativa no regex) — **não
aplicado**, usuário decidiu manter o filtro como está. Registrado aqui pra não
redescobrir do zero numa auditoria futura.

## Radar de Editais (Kanban, 16/jul/2026, colunas por dia desde 11/ago/2026)

Página "🗂️ Radar de Editais" no dashboard — Kanban só-leitura dos editais com item de pneu
que ainda estão com proposta aberta. **1 coluna por dia de encerramento** (substituiu, em
11/ago/2026, as 3 faixas fixas — urgente ≤2 dias / esta semana 3-7 / depois >7): todo dia
corrido entre hoje e o edital mais distante vira coluna, mesmo sem edital naquele dia,
cabeçalho mostra a data + quantos dias faltam, cor do topo do card segue a mesma faixa de
urgência de antes. Linha de colunas tem scroll horizontal próprio (CSS injetado via
`st.markdown`, escopado por `:has()` — kanban é o único `st.columns()` da página com
dezenas/centenas de colunas, filtro de 6 colunas no topo não é afetado). Fonte: mesma base
do Mercado PNCP
(`conectar_pncp.carregar_editais_abertos()`), filtrada por `situacao_compra_nome =
'Divulgada no PNCP'` + `data_encerramento_proposta` no futuro — não precisa de scraper novo,
o dado já é coletado pela Fase 2 (`coletor_pncp_detalhe.py`).

**Decisão explícita (16/jul/2026): nenhum botão dispara escrita.** O card mostra o
identificador `cnpj/ano/seq` pra rodar `analisa_edital.py` manualmente no terminal — dashboard
é público, disparar a Camada 1 (chamada de API + Claude + escrita no Notion) a partir de um
clique ali violaria a regra de nunca automatizar o pipeline buscar→card→análise (CLAUDE.md
§17.8) e exporia custo de token a qualquer visitante. Mesmo raciocínio já usado em "Aliases
Pendentes" (sem botão de aprovar no dashboard público).

Filtros (UF, Modalidade, Categoria de produto, Regime RP/CD) afetam mapa e Kanban juntos.
Mapa "Onde estão os editais abertos" — 1 ponto por edital, cor por urgência (status palette,
não categórica). Ponto de saída dos distribuidores ainda não existe (aguardando cadastro
manual no Notion).

**Achados 16/jul/2026 (EDA real, skill `programmatic-eda`) — 2 bugs de dado + 2 evoluções:**
- Teto de valor por ITEM (`valor_unitario_estimado <= R$50k`, mesmo teto de
  `carregar_base_pncp()`) — sem ele, um edital com câmara de ar cotada a R$521k/unidade
  aparecia como oportunidade de R$195mi (soma real dos itens: ~R$1,64mi). O teto de
  processo (R$300M) não pegava porque o erro estava no item, não no total.
  `valor_pneu_estimado` (soma só dos itens de pneu já filtrados) substitui
  `valor_total_estimado` do processo no card — mais preciso e imune a esse tipo de erro.
- Dedup trocado de `(cnpj+abertura)` pra `(cnpj+valor+encerramento)` — retificação pode
  mudar a data de abertura sem mudar o processo (achado real: Touros/RN duplicado 2x).
- Aviso "N de M itens são pneu" quando o edital não é 100% dedicado (pneu é item
  secundário num edital genérico maior).
- Badge 🔁 de comprador recorrente — mesmo órgão com 2+ editais de pneu abertos ao mesmo
  tempo, sinal de relacionamento a cultivar, não só oportunidade pontual.

## Desertos & Fracassos (Kanban dia a dia, 14/ago/2026)

Página "📉 Desertos & Fracassos" no dashboard — irmã do "Radar de Editais", mesmo grupo
de navegação, mas **retrospectiva**: processos que já FECHARAM sem sucesso (`Deserto`
= ninguém apareceu; `Fracassado` = apareceu, foi desclassificado), não os que ainda
estão com proposta aberta. Objetivo: achar padrão de recompra e decidir contato direto
com o órgão (ver memória do assistente, plano "ocupar o gap" — ainda não registrado
formalmente, sessão de 14/ago/2026).

Fonte: `conectar_pncp.carregar_itens_fracasso()` (nova, mesma base `itens`/`detalhes`/
`editais` do Radar de Editais — nenhuma coleta nova precisou ser feita, o dado já
estava sendo gravado, só não tinha view pra ele) — `situacao_item_nome IN
('Deserto','Fracassado')`, `eh_pneu=TRUE`, mesmo teto de sanidade de valor do resto
do dashboard.

**Ano travado em 2026 na query** (pedido usuário, 14/ago/2026) — coleta tem resíduo
de itens 2024/2025 que distorcia a leitura de UF/categoria; virar filtro de UI em vez
de trava fixa é evolução futura, não feita ainda.

Filtro do topo (UF/Categoria/Situação/Tipo/Portal/Janela) afeta **KPI + gráficos +
"Quem compra de novo" + Kanban juntos** — não é filtro parcial. "Janela" (30/60/90
dias ou 2026 inteiro) começou existindo só dentro do Kanban, virou filtro global no
mesmo dia a pedido do usuário.

**Portal — `dominio_de`/`portal_de`/`PORTAIS_CONHECIDOS` movidos de
`radar_abertos.py` pra `dashboard_common.py`** (14/ago/2026, regra "1 dono só") já
que as 2 páginas passaram a usar. Achado que motivou a coluna: **portal privado
conhecido (BLL, Licitanet, etc) e sistema `.gov.br` próprio do órgão falham ~3x mais
(8,9% cada) que domínio não mapeado (3,0%)** — "Não informado" (link vazio no PNCP,
~40% do volume) só parece dominar a lista porque é o maior balde em volume bruto, não
porque falha mais. Gráfico "Valor por portal" (top 10 + "Outros") substituiu "Valor
por categoria" no lado direito — "Valor por UF" virou empilhado por categoria no
mesmo dia (mesma paleta `CORES_CATEGORIA` do gráfico de categoria original).

**Motivo da desclassificação não está na página** — PNCP não estrutura esse campo
(`resultados` só grava fornecedor homologado, sem coluna pra proposta rejeitada);
só sai lendo ata/documento manualmente (mesmo trabalho do `analisa_edital.py`).
Decisão explícita de escopo: cobrir só tipo+valor+geografia+portal+recompra por
ora, motivo fica pra depois, só nos processos de maior valor.

Kanban dia a dia (retrospectivo, dia de ENCERRAMENTO, não de abertura) reusa o
mesmo padrão CSS de scroll horizontal do Radar de Editais, mas só mostra dia com
processo de verdade (janela típica é meses, não dias — mostrar todo dia corrido
geraria centenas de coluna vazia).

## Cotação Master (coleta diária de preço, independente de edital)

Pipeline separado do fluxo de cotação por edital (que segue intocado) — cota diariamente as
medidas de `medidas_prioritarias.json` nos distribuidores já cadastrados (Bransales, Cantu, GP,
Green Pneus, Della Via), grava histórico no schema `cotacao_fornecedor` (mesmo projeto Supabase
do mercado PNCP, schema separado — ver `schema_cotacoes_diarias.sql`). A aba "💰 Cotação
Fornecedor" do dashboard (Preço Atual/Tendência/Aliases Pendentes) foi removida em 09/nov/2026,
substituída pelo "📡 Radar de Fornecedor". O dado continua sendo coletado e usado no Radar de
Editais (coluna "meu custo"); revisão de aliases (§7.14 do CLAUDE.md) passa a ser via query
direta no schema, não mais pela página.

**Giga Pneus removido do grupo (15/jul/2026):** nunca ficou em 1º/2º lugar em nenhuma das 12
medidas comparadas, sem tier de atacado (testado login + kit de 4 unidades, preço idêntico nos
2 casos), e perde 100% das vezes pro GP (já ativo). Scraper root (`giga_scraper.py`) continua
existindo pra cotação por edital pontual, só saiu do pipeline de coleta diária.

**Bug corrigido (15/jul/2026):** a página "Preço Atual" filtrava pela data mais recente
combinando TODOS os fornecedores — quando um fornecedor novo rodava num dia diferente dos
outros, a comparação sumia com quem tinha rodado em dia mais antigo (mesmo sendo a cotação
mais recente daquele fornecedor). Corrigido pra usar a última cotação de CADA fornecedor,
não o dia mais recente do conjunto (`analise/views/cotacao_preco_atual.py`, página removida em
09/nov/2026).

**Expansão de cobertura (17/jul/2026):** `medidas_prioritarias.json` foi de 30 para 98
medidas — 30 originais (frequência real, itens Passeio 2026) + 28 achadas faltando no
Radar de Editais + 40 novas do mesmo filtro de frequência real (threshold 2+ ocorrências
nos itens Passeio 2026, PNCP). 3 tamanhos descartados do filtro (`110/90 R17`,
`340/80 R18`, `120/80 R18`) por parecerem contaminação de categoria (moto/agrícola
classificado como Passeio — mesmo bug em investigação no §17.15 do CLAUDE.md).

**Automação:** `.github/workflows/cotacao_master.yml` — cron **ativado 17/jul/2026**
(diário, 12h UTC / 9h BRT), depois de validar rodagem manual. `timeout-minutes` subiu de
120 para 350 pra caber o volume novo (3.3x mais medidas). Tarefa agendada local do
Bransales também precisou de `ExecutionTimeLimit` maior (30min → 4h) pelo mesmo motivo.

### Bransales — só roda local (fixado 14/jul/2026)

O WAF da Bransales ("gocache") serve reCAPTCHA pro IP de datacenter do runner do GitHub Actions
— nunca chega no formulário de login (confirmado via screenshot/HTML do artifact
`cotacao-master-debug`, IP `52.x.x.x`, faixa Azure). Não é bug, é bloqueio de rede real — não
contornamos captcha.

`cotacao_master.py` detecta `GITHUB_ACTIONS=true` (setado pelo próprio runner) e pula Bransales
sozinho na nuvem, sem contar como quebra/disparar alerta. Os outros 3 (Cantu/GP/Green Pneus)
rodam normal todo dia via Actions.

Bransales roda **só local** (IP residencial, nunca bloqueado — já provado em todo teste manual):

```
python cotacao_master.py --apenas Bransales
```

Tarefa agendada no Windows (`LICIT - Cotacao Master Bransales`, diária 6h, `WakeToRun` +
`StartWhenAvailable`) cobre isso automaticamente nesta máquina. Limitação real: nenhum software
liga um PC totalmente desligado — `WakeToRun` só acorda de Suspensão/Hibernação;
`StartWhenAvailable` roda a tarefa assim que a máquina ligar de novo se perdeu o horário; ligar
sozinho a partir de desligado de verdade exige BIOS ("Power On By RTC Alarm"), fora do que
Windows/Task Scheduler alcança.

### Resiliência

`cotacao_master.py` retenta cada fornecedor até 3x (30s entre tentativas) antes de marcar
quebra real — a maioria de falha de scraping web é instabilidade passageira do site, não bug
(já visto: Bransales/Cantu falharam na 1ª tentativa e passaram limpo na 2ª, mesmo código, mesmo
dia). Escrita no banco é isolada por fornecedor (rollback + segue pros próximos) — bug na
gravação de 1 fornecedor não impede os outros de rodar. Só sai com `exit(1)` (dispara e-mail do
GitHub Actions) se restar quebra real depois de esgotar tentativas.

### Ciclo de match de medida

Alias novo (nunca visto daquele fornecedor) sempre entra pendente (`aprovado_por_humano=false`)
— cotação correspondente vira confiança `parcial` até revisão manual. Revisão obrigatória por
fornecedor novo + mensal no último dia útil (`CLAUDE.md` §17.14). `classificador_alias.py`
pré-sinaliza suspeita de produto reforçado/comercial antes da revisão (zero custo de token).

## Dados

- **Fonte:** API de busca do PNCP (não o export bulk do ComprasGOV — tem gap de ~17x, ver `analise/coletor_pncp.py` docstring)
- **Armazenamento:** Postgres no Supabase, projeto `LICIT` (`koqsgnvmnzkqzxnskzgq`, sa-east-1)
- **Dashboard público:** https://gsuh5zthgffvohk8xqbuhe.streamlit.app/
- **Documentação do achado/histórico de bugs de filtro:** Notion → [Dados públicos](https://app.notion.com/p/395ca98e9281806684a6c34186a520ca)

## Precificação (planilha)

- **Modelo mestre:** [pasta no Drive](https://drive.google.com/drive/folders/1Nf10IsY2Gzpf_1WXWuKBC0B58vAbnuXX) — nunca editar direto, sempre duplicar (`copy_file`) antes de preencher. Só tem o banner (linhas 1-2) — os 4 blocos (Bransales/Cantu/GP/Green) e as fórmulas são construídos do zero pelo script a cada rodada, altura dinâmica (não mais 12 linhas fixas por bloco). Colunas de entrada A-L (Item/Produto/Modelo/Especificação Técnica/Critérios/Distribuidor/Marca/Link/Observação/Preço UN/Ref. Edital/Qtde) + coluna Vencedor (fórmula, compara os 4 blocos).
- `python preencher_planilha_precificacao.py <spreadsheet_id> <analise.json> --bransales X --cantu X --gp X --green X`
- **`--sheet <nome_aba>`** (default `Página1`, achado 17/ago/2026): permite precificar mais de 1 edital na mesma planilha, 1 aba por edital — duplicar a aba `Página1` dentro da própria planilha (`worksheet.duplicate(new_sheet_name=...)`) antes de rodar com `--sheet <nome_aba>`. Pasta do mês (`Ago`/`Jul`/...) organiza 1 subpasta por edital, convenção `DD/MÊS | ÓRGÃO - DD/MÊS(sessão)`.
- **Fallback de busca no `bransales_scraper.py` (achado/corrigido 17/ago/2026):** a rota de filtro (`/pneus/Largura-X,Altura-Y,Aro-Z/`, inclusive variantes com só 1 filtro tipo `/pneus/Aro-14/`) pode levar 403 do WAF (GoCache) — rotas estáticas (`/pneus/`, `/camaras/`, home) e a própria busca (`/busca?q=`) continuam liberadas, então é rate-limit seletivo por rota "cara", não bloqueio de domínio nem falta de estoque. `scrape_listing()` agora detecta o 403 e cai sozinho pro fallback `build_url_busca()` (mesmo parser, só troca a URL) — não precisa mais de intervenção manual quando isso acontecer de novo.
- Detalhe completo: `CLAUDE.md` §15.5

## Ciclo de Aprendizado

Depois de cada sessão de lances, comparar nossa cotação vs resultado real e registrar em [Ciclo de aprendizado](https://app.notion.com/p/392ca98e928180c6a1bbcef7942f583b) (4 pontos fixos: Concorrentes/Produto/Edital/Processo). Processo documentado em `CLAUDE.md` §15.6.

---

# PARTE 3 — ANEXO: VERTICAL ONCOLÓGICO (exploração de mercado)

Pipeline iniciado 23/jul/2026, espelha a arquitetura do pneu (`analise_onco/`) — ainda
**não vende** medicamento oncológico pro governo, é vitrine de capacidade da plataforma
(ver `analise_onco/views/mais_no_licit.py`, página "Possibilidades pro LICIT
Oncológico" — mostra funcionalidade validada em produção como possibilidade a construir
aqui, sem citar a vertical de origem). Se virar negócio real, este anexo ganha as mesmas
seções do Anexo Pneu (fluxo do negócio, cotação, precificação, ciclo de aprendizado).

**Dashboard público:** https://licit-oncologia.streamlit.app/

## Auto-aperfeiçoamento do filtro oncológico (`filtro_onco.py`)

Processo comum descrito na espinha dorsal (ver Parte 1) — esta seção só guarda os
**resultados de cada rodada**.

**Double-check inicial (23/jul/2026, mesmo dia da criação — 2 rodadas antes de
qualquer dado ir pro dashboard):**
- 5 termos de uso duplo (mesma substância, indicação NÃO-oncológica é a fatia real
  maior): Talidomida (bloco de receituário/telemedicina ≠ comprimido oncológico),
  Ácido zoledrônico 5mg/Aclasta (osteoporose) vs 4mg/Zometa (oncológico), Denosumabe
  60mg/Prolia (osteoporose) vs 120mg/Xgeva (oncológico), Metotrexato 2,5mg comprimido
  (reumatologia) vs injetável alta dose (oncológico), Tretinoína tópico/Vitacid
  (dermatologia) vs cápsula oral (oncológico).
- `material_ou_servico="S"` exclui direto — amostra de 57 itens "S" marcados onco eram
  quase todos infusão/aplicação/manipulação/importação (serviço em torno do fármaco,
  não compra do fármaco).
- Contexto oftalmológico exclui Bevacizumabe/Avastin e Mitomicina (uso ocular real e
  comum — anti-VEGF intravítreo, cirurgia de pterígio) — sem contexto ocular explícito,
  mantido `True` (risco de descartar compra oncológica real > risco de manter ambíguo).
- "Sutent" removido da lista de marcas — 100% colisão com "sustentação"/"sustentável",
  zero compra real do fármaco na amostra (genérico "Sunitinibe" já cobre a droga).
- 9 fármacos novos adicionados ao vocabulário (Bicalutamida, Fulvestranto, Everolimo,
  Avelumabe, Carfilzomibe, Trametinibe, Lapatinibe, Apalutamida, Ixazomibe).

**Auditoria avançada (23/jul/2026, mesmo dia, rodada seguinte) — 1 bug de
classificação + achado de cobertura, `recomputar_filtro_onco.py` rodado —
`eh_medicamento_onco=TRUE` foi de 13.355 → 14.038 (+683):**
- **Bug (17 itens):** catálogo do PNCP às vezes escreve princípio ativo composto em
  ordem invertida ("ZOLEDRONICO, ACIDO" em vez de "ACIDO ZOLEDRONICO", "ARSENIO
  TRIOXIDO" em vez de "TRIOXIDO DE ARSENIO") — substring exato nunca batia. Fix
  (`_bate_termo()`) restrito aos 2 únicos termos multi-palavra do vocabulário atual
  (escopo explícito, não regex genérico de permutação — evita abrir risco se o
  vocabulário crescer com termo multi-palavra novo sem entrada deliberada).
- 7 termos sem `CLASSE_FARMACO` (caíam em "Outro" silenciosamente) mapeados pra classe
  correta — não afeta `True`/`False`, só a quebra por classe farmacológica.
- **Achado de cobertura (não virou código — vocabulário vive em `coletor_onco.py`,
  decisão do usuário se/quando expandir):** ~35 fármacos oncológicos de peso comercial
  testados contra a base já coletada, **todos apareceram por coocorrência** mesmo nunca
  tendo sido termo de busca (Octreotida 153x, Ruxolitinibe 117x, Alectinibe 96x,
  Brentuximabe vedotina 93x, Interferona 83x, Megestrol 83x, Lanreotida 89x, Ponatinibe
  51x, Triptorrelina 65x, entre outros) — sinal de que o volume real de mercado onco é
  maior do que o coletado hoje, já que esses termos nunca foram buscados na API.
  **Risco de uso duplo a avaliar antes de adicionar** (mesmo padrão do double-check
  inicial): Interferona (hepatite, risco alto), BCG (vacina infantil universal — só
  "Onco BCG"/"BCG intravesical" seguro), Pamidronato (osteoporose, mesmo padrão do
  zoledrônico), Megestrol/Octreotida/Lanreotida (acromegalia).
- Ângulos que não acharam nada (robustez confirmada): ordenação termo-curto-contido-
  em-termo-maior (0 colisões nos 115 termos), variantes em inglês sem sufixo "-e",
  sinais estruturais (`criterio_julgamento_nome`, `tipo_beneficio_nome`, `unidade_medida`,
  extremos de valor).

---

# PARTE 4 — ANEXO: VERTICAL INFORMÁTICA (radar, 19/nov/2026)

Contexto de negócio (fornecedor GET, como cota, fluxo): CLAUDE.md Anexo C. Aqui só o técnico.
Sem funil "meu preço x histórico" porque a cotação GET é manual (WhatsApp), sem preço nosso na base.

## Radar (`views/radar_informatica.py`)

Mesma estrutura do Radar de Editais do pneu: filtros Região (padrão Nordeste)/UF/Categoria/
Modalidade/Regime/Portal/Custo/CAPAG, mapa por urgência, CAPAG, Kanban por dia (teto 45 dias +
coluna "Vigência longa", 8 cards/dia) e tabela completa. Prazo = `data_fim_vigencia` do search API
(mesmo proxy do radar de Peças). 🔜 = abertura de proposta ainda no futuro (`data_inicio_vigencia`).

## Classificação (`filtro_informatica.py`)

- **Categoria:** termo do produto precisa aparecer nos primeiros 50 caracteres da descrição do item;
  ganha o que aparece primeiro. Exclui serviço/locação/toner/bateria avulsa/suporte/equipamento médico.
- **Cobertura GET** (catálogo 19/nov/2026, 718 SKUs): ✅ nobreak até 3.000VA, monitor 15-27", teclado/
  mouse, headset/fone, projetor, SSD/pendrive/memória, caixa de som de PC · ❔ computador, tablet,
  nobreak/monitor sem número na descrição, caixa de som genérica · ❌ notebook, impressora, webcam,
  estabilizador, nobreak > 3kVA, monitor > 27".
- **Selo do edital:** 100% GET (todo item de informática ✅/❔) · Parcial · Fora · Itens não coletados.
- ⚠️ Nobreak GET é quase todo saída 115V (só 3000VA é 220V) — TR com saída 220V elimina.

Calibração 19/nov/2026 (678 itens reais, 1ª coleta do termo Nobreak): 12 falsos positivos corrigidos
com teste antes do fix — tomógrafo "computadorizado", autoclave/ultrassom com "impressora/teclado" no meio
do texto, "Computador Portátil (Notebook)" (CATMAT), monitor de uso médico, projetor de optótipos,
"Fonte Alimentação Ininterrupta" (nome CATMAT de nobreak), formato "tamanho tela: 25", HTML na descrição.
48 casos em `test_filtro_informatica.py`. Rodada de auto-aperfeiçoamento: mesmo processo comum (Parte 1).

Calibração 19/nov/2026 #2 (1ª coleta completa do Nordeste, 677 editais): 3 regras novas, testadas e
medidas antes de aplicar — (1) objeto do edital de serviço/locação sem compra descarta os itens (locação
de TI em Caucaia/Ipojuca, outsourcing de impressão, "serviços de Monitor de Apoio" = cargo); (2) unitário
acima de R$50 mil não conta (mesmo teto do pneu; "notebook" a R$871 mil/un); (3) retificação republicada
(mesmo órgão + prazo + valor) deduplicada. Nordeste antes→depois: 677→664 editais, com informática
227→212, 100% GET 100→92, valor informática R$156→80 mi. 56 casos em `test_filtro_informatica.py`.

Calibração 19/nov/2026 #3 (planilha de cotação, itens que não eram produto de informática): exclui aspirador
"- Microcomputador", fita/bobina de impressora, peça/acessório de impressora, filamento (só no início — impressora
3D continua Impressora), pedestal, apoio de punho, microfone (só no início — "headset com microfone" continua;
regressão pega no teste), caixa passiva, "Monitor Imagem" ≥40" (TV/painel). Medido na base inteira (156.368 itens):
informática 4.340→4.249 (−91), todas as classes revisadas. 65 casos em `test_filtro_informatica.py`.

Calibração 16/dez/2026 (falso negativo 02/dez): `cabo` e `controle remoto` só excluem quando a descrição
**começa** com eles (antes derrubavam "TECLADO ... cabo 1,5 m", projetor "com controle remoto"). Medido na
base inteira com `medir_categoria_informatica.py --ref origin/main` antes de aplicar: 521.894 itens; com
categoria-foco 5.714 → 6.244 (+566 entram: Teclado/Mouse 165, Monitor 145, Headset 98, SSD 85, Nobreak 35,
Webcam 31, Pen drive 7; −36 saem, todos falso positivo revisado: gaveta/case de HD 33, gaveta KVM, bateria de
nobreak com código no início, teclado sintetizador). Junto entraram exclusões novas só no início da descrição:
gaveta, case, conversor, sintetizador; e o início tolera código numérico ("9140-CABO VGA").

## Campos do Coletor (`campos_informatica.py`, 16/dez/2026)

Spec: `docs/specs/2026-12-16-coletor-informatica-design.md`. Colunas novas (aditivas, `schema_informatica.sql`):
- **editais:** `uasg`, `esfera` (F/E/M/D), `capag` ("Federal" | "Estado <nota>" | "Mun <nota>"), `portal`
  (pelo link de origem), `modo_disputa`, `me_epp_resumo` (todos/alguns/nenhum), `enriquecido_em`; e as da
  leitura do TR (parte 3, ainda vazias): `habilitacao_flags`, `entrega`, `pagamento`, `modelo_proposta`,
  `tr_status`, `tr_lido_em`.
- **itens:** `ncm`, `catmat`, `categoria` (uma das 8 categorias-foco: SSD, RAM, Teclado/Mouse, Headset,
  Webcam, Nobreak, Monitor, Pen drive — `categoria_foco()` em `filtro_informatica.py`), `criterio`, `tem_resultado`; e da parte 3:
  `julgamento` (NULL = não verificado — a API não informa lote), `numero_lote`, `spec_tr`, `spec_fonte`.
- Preenchimento: varredura grava direto; busca por termo é completada por `--enriquecer` (1 chamada à API de
  consulta + itens por edital, a cada 3h no `informatica_itens.yml`). O enriquecer cobre só o recorte da
  planilha (aberto, não-SRP, Dispensa/Pregão Eletrônico, com item de categoria-foco), para por prazo
  (`--prazo-min`) ou após 20 editais seguidos sem resposta da API.
- `me_epp_resumo` conta como reservado o item com `beneficio_nome` contendo "exclusiva" ou "cota reservada"
  ("Subcontratação" não conta).
- `uasg` só é gravada quando o portal é Compras.gov.br (fora dele o PNCP devolve `codigoUnidade` = "1", achado 16/dez/2026).

## Publicar — aba Editais (`publicar_informatica.py`, 16/dez/2026)

Escreve o recorte do Coletor na aba **Editais** da planilha de cotação de informática (id no secret
`PLANILHA_COLETOR_ID`). Roda depois do enriquecer (`informatica_itens.yml`, a cada 3h) e da varredura
(`informatica_varredura.yml`). Credencial: conta de serviço `licitar-publicar` (projeto mindful-hall),
JSON no secret `GOOGLE_SA_JSON`; local, `GOOGLE_SA_FILE=<caminho do .json>`. A planilha precisa estar
compartilhada com o e-mail da conta (Editor).
- Linha 1 = regras, linha 2 = cabeçalho, dados da 3. Linha achada pelo **ID**, coluna pelo **nome do
  cabeçalho** (pode reordenar/mover colunas e ordenar linhas). Só as 16 colunas do robô são escritas, e só
  quando o valor mudou; **Obs**, **▶ Ler TR** e **▶ Cotar** nunca (coluna Decisão removida em 22/dez/2026). Edital novo entra depois da última linha; nada é apagado.
- Aba sem coluna do robô ou com ID repetido → para sem escrever (`CabecalhoInvalido`).
- `python publicar_informatica.py --simular` só lê e mostra contagens (editais, novos, células); não escreve.
- Apagar a linha não tira o edital da lista — ela volta na próxima rodada se o edital ainda estiver no recorte (use Obs ou filtro).
- A comparação da coluna Edital é canônica (URL + rótulo): `;` ou `,` na fórmula HYPERLINK, espaços e caixa não geram reescrita.
- Escrita em 2 lotes: `Edital` (fórmula HYPERLINK com `;`, exige planilha em locale pt_BR) vai USER_ENTERED; as outras colunas vão RAW (CNPJ/UASG/Encerra ficam texto — sem perder zero à esquerda nem virar data).
- `--simular` só lê: se a aba não existe, avisa quantos editais entrariam; nada é criado nem escrito.
- A grade cresce sozinha (`add_rows`) quando o plano passa da última linha.
- Coluna **▶ Ler TR** (caixinha, depois de Obs, 22/dez/2026) é do usuário: o robô nunca escreve nela.
- Habilitação mostra o aviso da leitura do TR quando ela não terminou em "lido": `⚠️ TR ilegível — conferir`,
  `⚠️ sem TR no PNCP — pedir ao órgão`, `⚠️ leitura rejeitada — conferir`.

## Leitura do TR (`leitor_tr.py`, 22/dez/2026)

Parte 3 da spec (§5/§5.1). Roda **neste PC**, tarefa do Agendador `LICIT - Leitor de TR`
(`pythonw -I analise\leitor_tr.py`, a cada 30 min; não sobrepõe rodadas — trava em `.leituras_tr/leitor.lock`).
- **Pedido:** linha da aba Editais com a caixinha **▶ Ler TR** marcada (ou pedido **▶ Cotar** sem TR lido), e
  `tr_status = 'pendente'` no banco. Até 3 editais por rodada (`--max`); cada um vai pra aba assim que termina.
- **Fluxo:** baixa os documentos do PNCP (extração do `analisa_edital.py`, com marcador `[arquivo p.N]`) →
  `claude -p` (prompt em `leitor_tr_prompt.md`) → validador → grava `editais`/`itens` → roda o publicar.
- **Custo:** usa a assinatura do Claude, não a API, com o modelo **Sonnet** (`MODELO`, consome menos do limite). O script remove `ANTHROPIC_API_KEY` do ambiente do
  `claude` (com ela, cobraria na API) e chama sem ferramentas, sem MCP e sem hooks. Não usar `--bare`
  (só autentica por API key). Cada leitura consome do limite de uso da assinatura.
- **Validador:** campos do schema (faltando derruba; campo a mais é ignorado); rótulo só da lista fechada; um
  objeto por item de interesse; todo valor preenchido com `trecho` literal (15–300 caracteres) que **existe** no
  texto extraído (comparação sem caixa/pontuação/quebra de linha). Formato inválido → 1 nova tentativa mostrando o
  motivo ao Claude; inválido de novo → `tr_status = 'rejeitado'`, nada gravado. Trecho que não confere derruba só
  aquele campo (entrega/pagamento viram `⚠️ conferir no TR`, spec fica vazia e o item não é cotado, modelo de
  proposta fica nulo) e a leitura vira `incompleto` (motivo no log e em `motivo.txt`); flag e julgamento
  lote/global sem prova **ficam** (lado restritivo). Item por lote/global acrescenta `⛔ Lote/global` sozinho;
  nº de lote com julgamento "item" vira "lote" (23/dez/2026 — antes, 4 de 22 leituras eram rejeitadas inteiras).
- **PDF:** extração por PyMuPDF (~60x mais rápida: 7 MB em ~1 s); relação de itens segue no pdfplumber (tabelas).
  Documento com cara de TR sem texto (média < 40 caracteres/página = imagem) acrescenta `⚠️ TR escaneado — conferir`
  na Habilitação — não há OCR, o TR em imagem não é lido.
- **Status:** nenhum item de interesse com especificação (ex.: PNCP só tem o aviso) → `incompleto`, aba mostra `⚠️`
  antes das flags; sem arquivo no PNCP → `sem TR`; extração insuficiente (CLAUDE.md §7.7) → `ilegível`;
  documentos acima de 600 mil caracteres → `rejeitado` (não trunca). Erro de rede/Claude → fica `pendente`,
  tenta na próxima rodada. Status ≠ `pendente` não é relido sozinho: `python analise/leitor_tr.py --id <ID>`.
- Texto, resposta e motivo de cada leitura: `analise/.leituras_tr/<ID>/` (gitignorado); `log.txt` e
  `saida.txt` na mesma pasta. `--simular` só lista os pedidos.
- Env local: `DATABASE_URL` e `PLANILHA_COLETOR_ID` no `.env`; `GOOGLE_SA_FILE` padrão `sa-publicar.json`.

## Cotar nos fornecedores (`cotacao_informatica/inserir_cotacao.py`, 22/dez/2026)

Coluna **▶ Cotar** da aba Editais (lista suspensa, achada pelo começo do nome) = pedido + estado. O usuário põe
`▶ Cotar`; o ciclo do `leitor_tr.py` escreve: `⏳ aguardando TR` → `🔄 lendo TR` (▶ Cotar puxa a leitura do TR
sozinho) → `⏳ na fila` → (botão **T1**) `🔄 cotando` → `✅ cotado dd/mm hh:mm` ou `⚠️ erro: …` (TR incompleto/
ilegível/sem TR também vira erro). **T1** (caixinha) dispara a cotação de tudo que está na fila e só desmarca
quando nada mais espera leitura do TR; **U1** = resumo (editais cotados, fornecedores ok / com problema, data do
preço de cada catálogo). Limpar a célula de ▶ Cotar cancela o pedido.
Para cada item de interesse com especificação do TR:
- **Cotação:** 1 linha depois da última (fórmulas da última linha copiadas com PASTE_FORMULA; dados por nome de
  coluna: ref. edital, CNPJ, encerramento, links, produto, item, especificação do TR, qtde, unid., preço ref.,
  prazos, **Fornecedor Escolhido** = menor preço entre os que atendem, ✅ antes de ⚠️; nomes `Mazer`/`Get`/`TS`/
  `Hayamax`, os que a fórmula de COGS reconhece).
- **Abas dos fornecedores** (GET, TS Shara, Mazer, Hayamax, Oderço, Concórdia, Whale, CR Energia, JBR — os 3 últimos
  desde 23/dez/2026: Whale e CR Energia com catálogo sem preço, cota com o vendedor; JBR com preço de varejo KaBuM):
  produto sugerido + link, flag, preço do catálogo
  local, "o que conferir". GET/TS Shara/Mazer moram na planilha de cada vendedor: escreve na **última aba do
  IMPORTRANGE** de "Cotação - <fornecedor>". Colunas do vendedor nunca são escritas. A especificação é a chave do
  XLOOKUP da Cotação: mesmo texto nos dois lugares.
- Cada destino confere sozinho o que já tem (Cotação: link PNCP + item; fornecedor: CNPJ + especificação) —
  falha no meio se completa no ciclo seguinte, sem duplicar. Multilaser/Coletek: manual.
- **Blocos na Cotação** (nome = flag, R$, Link): Concórdia, Whale, CR Energia e JBR são fórmula (XLOOKUP pela
  especificação na aba do fornecedor, `BLOCOS_ABA`); a fórmula de COGS reconhece todos os nomes do Fornecedor
  Escolhido (`formulas_fixas`).

## Cadastro no Compras.gov.br (`cotacao_informatica/cadastro_compras.py`, 23/dez/2026)

Sobe e salva as propostas dos itens "Cotado" da aba Cotação, sem IA (Playwright no Chrome do usuário, porta 9333).
Disparo: caixinha **EJ4** (coluna "Status do processo", linha 4) → a tarefa de 1 min chama `rodada()`; resumo na
célula ao lado (EK4); a caixinha desmarca no fim. Regras e travas: CLAUDE.md §19 "Robô de cadastro".
Por compra: menu "Todas as compras" → busca UASG + nº (5 dígitos + ano, do `compra=` do Link Portal) → Acompanhar →
Termo "Marcar todas" + Confirmar → ME/EPP Sim (+ equidade/integridade no pregão) → por item: valor (BZ), marca e
modelo ("Conforme TR"), Salvar → relê. Ok = status "Cadastrado" + nota; falha = fica "Cotado" + motivo na nota.

```
python cotacao_informatica/cadastro_compras.py --simular   # o que subiria e o que foi barrado (sem portal)
python cotacao_informatica/cadastro_compras.py --ensaio    # portal: preenche tudo, NÃO salva
python cotacao_informatica/cadastro_compras.py             # portal: cadastra e salva
```
Testes: `python -m pytest -p no:dash cotacao_informatica/test_cadastro_compras.py` (seleção e travas). A navegação
no portal ainda não foi calibrada ao vivo (seletores de 20/nov e 22/dez/2026).

## Lote de preços (`cotacao_informatica/lote_precos.py`, 22/dez/2026)

Preço do dia da Mazer, Hayamax, Oderço, Concórdia e JBR (varejo KaBuM, desde 23/dez/2026), sem IA. Disparo: tarefa
`LICIT - Lote de precos` (todo dia 06:00) ou à mão. Resultado em **U1** (atualizados × com problema); sessão
expirada não trava o outro fornecedor e o preço anterior fica — logar com
`python cotacao_informatica\precos_<fornecedor>.py --login`. A cotação (T1) mostra a data do preço em U1.
Log: `analise/.leituras_tr/lote_precos.txt`.

## Cotação — catálogo dos fornecedores x critérios do edital (`cotacao_informatica/`, 19/nov/2026)

| Script | O que faz |
|---|---|
| `catalogo_get.py` | GET: lista de SKUs embutida no portal do revendedor (`app.ibyte.com.br/get-catalog/`, sem preço) + tabela "ESPECIFICAÇÕES TÉCNICAS" de cada SKU |
| `catalogo_tsshara.py` | TS Shara: API WordPress `/wp-json/wp/v2/product` + ficha de cada nobreak/estabilizador |
| `catalogo_mazer.py` | Mazer Distribuidora: categorias paginadas (`?&pagina=N`) + bloco "Atributos" de cada produto (preço vem do `precos_mazer.py`). **Usar `--sitemap`** (14/dez/2026): lista pelo `/sitemap_produtos.xml` e coleta ficha + preço logado c/ST numa passada (~25 min, 4 em paralelo, precisa da sessão do `precos_mazer.py --login`). As listagens de categoria cobriam só 39% dos produtos das nossas linhas; o vendedor achou SSD/RAM/mouse mais baratos fora do catálogo. Sitemap 14/dez: 1.879 produtos, 452 com preço (resto esgotado) |
| `precos_mazer.py [--login] [--links lista.txt]` | Preço **logado** da Mazer (13/dez/2026): "Preço c/ST" da página do produto, menor entre os CDs com estoque > 0; esgotado = `preco: null`. Grava `preco`/`estoque`/`precos_cd`/`preco_data` no `catalogo_mazer.json` (preço varia por CD: até 21%, média 3,3%). Coleta por HTTP direto com os cookies da sessão, 4 em paralelo (~90 págs/min, 2× o navegador, preço idêntico — benchmark 13/dez/2026). Sessão = `cotacao_informatica/.mazer_profile/sessao.json` (gitignorado; o cookie de login da Mazer é de sessão e some ao fechar o navegador, por isso é salvo via `storage_state`): `--login` abre o Google Chrome, login humano, sem senha em arquivo; sessão expirada no servidor → script para e pede `--login` |
| `precos_hayamax.py [--login\|--explorar]` | Hayamax B2B (loja.hayamax.com.br, 13/dez/2026): vitrine montada por JS, então abre as categorias de `CATEGORIAS` num Chrome logado (Playwright) e lê os cards — nome, código, preço, CDs com "Disponível" (PR/ES/HYX). Categoria do filtro sai do nome (`categoria_nome`). Grava `dados/catalogo_hayamax.json` (preço = null se nenhum CD disponível). Sessão: `.hayamax_profile/sessao.json` (gitignorado), login humano via `--login`. Nome com "5+" = possível preço por faixa de quantidade — conferir |
| `catalogo_whale.py` | Whale Electronics (headset WH1–WH4, webcam WW1–WW5; site Wix, **sem preço** — cotação por contato, igual GET). Ficha técnica do texto de cada página |
| `catalogo_crenergia.py` | CR Energia (fabricante, Caxias do Sul/RS — marca que mais vence em nobreak/estabilizador): linhas nobreak senoidal/interativo e estabilizador monofásico, ficha em texto por modelo (KSB/KNBE/KEE/KCEI). **Sem preço** no site — orçamento por vendas@crenergia.com.br |
| `catalogo_jbr.py` | JBR Energy: sem portal de revenda localizado; preço de **varejo** da KaBuM (JSON `__NEXT_DATA__` da busca), só referência. Linha Guard é monovolt — fraca p/ itens que pedem entrada bivolt |
| `criterios.py` | Lê os critérios da **spec do TR** (texto livre; padrão CATMAT ainda aceito) e da ficha, compara um a um: OK / FALHA / ? (ficha não informa → vendedor confirma; nunca vira "atende"). Número pedido é mínimo, sem tolerância. Desde 13/dez/2026, produto sem ficha (só nome: Oderço/Multilaser) tem tensão de entrada/saída lida do nome ("bivolt / 115v", "127v/127v"), item "bivolt" sem rótulo "entrada" é checado, e reprovam teclado numérico p/ teclado comum, RAM de servidor (ECC/RDIMM) p/ item desktop e SSD avulso p/ item "com case externo"; spec curta "RAM DDR4…" passou a ser reconhecida como RAM; auditoria 13/dez/2026 (amostra manual de 40 reprovações + 25 escolhidos) acrescentou: velocidade de pen drive checada, Bluetooth exigido no teclado/mouse, USB-C/dock e câmera integrada no monitor (USB-C em lista de alternativas não é exigido), monitor > 1,5× o tamanho pedido reprova, painel/ângulo/luz azul do monitor (15/dez/2026, após desclassificação real em Osasco — SKUL TN 160°/120° p/ TR "WVA ou equivalente, 178°, redução de luz azul"): painel lido só do nome + valores da ficha (a chave Mazer "Tecnologia de Tela IPS/WVA" fazia todo monitor passar em IPS), "IPS, VA ou equivalente"/"WVA" aceita IPS/VA/PLS/ADS e reprova TN, ângulo lido com ou sem rótulo (par H/V, meia-abertura 89/89 = 178°), luz azul sem menção na ficha = dúvida, headset USB x P2/P3 nos dois sentidos, "On-Die ECC" do DDR5 não libera memória de servidor, campo "entrada" do nobreak não engole a "saída" (`test_criterios_nome.py`). Desde 23/nov/2026 também confere tipo (pen drive/SSD/RAM), memória desktop x notebook, leitura/gravação MB/s, TLC/TBW, DPI, botões, teclado ampliado, VGA, tempo de resposta, autonomia, garantia (meses e on-site), WUXGA, brilho, Windows Pro, GPU dedicada, S Pen e bateria de tablet |
| `casar.py <spreadsheet_id> [--aba Cotação]` | Lê a aba de cotação (cabeçalho achado pela coluna "Ref. edital…"), escolhe o melhor produto de cada fornecedor por item e escreve as abas "Cotação - GET/TS Shara/Mazer". **Busca em 2 etapas** (`duas_etapas()`, 13/dez/2026, também usada pelo `escolher()` das abas Oderço/Multilaser/Mazer da rodada): 1) só produtos que atendem (0 falha); 2) entre eles o mais barato, ✅ antes de ⚠️ — dúvida **leve** (cor, garantia, conector de mouse/teclado sem fio, ABNT2) conta como ✅ no desempate (`DUVIDA_LEVE`). Só vale com preço no catálogo (Mazer via `precos_mazer.py`, Oderço, Multilaser); GET/TS sem preço seguem a ordem por aderência à spec. A spec do casamento é **só** a coluna "Especificação técnica (TR do edital)": sem essa coluna o script para; TR vazio, ilegível ou que remete a anexo não publicado vira "🚩 SEM TR — não cotar" (vermelho) e não é casado |
| `test_criterios_tr.py` | Regressão contra a conferência manual de 23/nov/2026 (48 casos GET + Mazer, `test_dados/`) + red flag de TR. Antes do fix: 29 de 48 errados. `python -m pytest -p no:dash test_criterios_tr.py` |
| `preco_historico.py <spreadsheet_id>` | Preço pago pelo setor público nos últimos 12 meses por item: código CATMAT (PNCP `catalogoCodigoItem`) → API de dados abertos do Compras.gov.br (`modulo-pesquisa-preco/1_consultarMaterial`, mesma base do Painel de Preços). Mediana + P25–P75 com corte de outlier (IQR), nº de compras e marcas que mais venderam. 1ª rodada: 67 de 71 itens com histórico; preço de referência do edital ficou em mediana 1,46× o preço pago |
| `prazos_pagamento.py <spreadsheet_id>` | Lê dos documentos do edital (mesma extração do `analisa_edital.py`) prazo de entrega, recebimento definitivo e prazo de pagamento; grava "Data estimada de pagamento" = encerramento + 5 dias úteis (empenho, premissa) + entrega + recebimento + pagamento. Prazo que o edital não diz vira premissa escrita na célula. 1ª rodada: pagamentos entre 31/12/2026 e 26/02/2027 |
| `ficha_proposta.py <spreadsheet_id> [--margem-minima 0.20] [--dry-run]` · `--aprovar <cnpj-ano-seq> [--aceitar-suspeito <item>…]` · `--exportar <cnpj-ano-seq>` | F1 da proposta no Compras.gov.br: lê a aba "Cotação" (colunas do fornecedor + validade da cotação em B6) e grava uma ficha JSON por edital em `dados/fichas/<cnpj>-<ano>-<seq>.json` com valor inicial, **valor mínimo** (piso do robô nativo), marca, fabricante, modelo e checklist F0. Status do item: PRONTO / PENDENTE / BLOQUEADO / INVIAVEL / DUPLICADO; bloqueios da ficha: expirada, validade da cotação. Aprovação humana grava hash em `dados/fichas/aprovacoes.json` (mudança na planilha revoga); `verificar_ficha()` é a trava pro consumidor. `--exportar` (só ficha aprovada) consulta o PNCP (`api/consulta/v1`, grátis) pra UASG / nº da compra / id do Compras.gov.br e grava `dados/fichas/pacote_<chave>.json` com checksum SHA-256 do texto canônico (`canonico_pacote()`, mesma fórmula de `extensao_compras/lib.js`) — custo do fornecedor não vai no pacote. Escrita atômica. Regras, margens e limiares: CLAUDE.md §19. Testes: `python -m pytest -p no:dash test_ficha_proposta.py` (56 casos; checagem de mutação 20/nov/2026: desligar cada trava derruba ≥1 teste). 1ª rodada 20/nov/2026: 40 editais, 71 itens, todos PENDENTE (colunas do fornecedor e validade ainda vazias) |

Saída em `cotacao_informatica/dados/` (gitignorado). Pausa de 1s entre requisições.

## Extensão de proposta — `extensao_compras/` (F2, v0.1, 20/nov/2026)

Extensão Chrome (Manifest V3) que preenche a proposta no Compras.gov.br a partir do `pacote_<chave>.json`.
Regras de uso e travas: CLAUDE.md §19.

| Arquivo | O que faz |
|---|---|
| `manifest.json` | Permissões mínimas: `activeTab`, `scripting`, `storage`; hosts `cnetmobile.estaleiro.serpro.gov.br`, `*.compras.gov.br`, `www.comprasnet.gov.br`. Sem content script automático — só injeta quando você clica |
| `lib.js` | Funções puras (sem DOM): verificação do pacote (checksum, expiração, consistência), identificação da página (id da compra na URL ou UASG + nº/ano no texto), rótulo → campo, plano de preenchimento, conferência de leitura de volta |
| `content.js` | Acha os campos primeiro por `data-test` da tela real (`input-valor-proposta`, `input-marca-fabricante`, `input-modelo-versao`), depois por rótulo (label/span/placeholder); liga cada um ao item pelo menor bloco com um único `<app-identificacao-item>` (fallback: texto "Item N"). Ações: Diagnosticar e Simular (só leem), Preencher (digita via `insertText`, cai pro setter nativo se a máscara não aceitar, lê de volta, contorna verde/vermelho). Não contém nenhum clique |
| `popup.html` / `popup.js` | Carrega o pacote, mostra itens/valores, botões, checkbox "Conferi" obrigatório pra liberar Preencher, botão "Copiar diagnóstico" |

Instalar: `chrome://extensions` → Modo do desenvolvedor → Carregar sem compactação → pasta `extensao_compras/`.

`tools/sondar_compras.js`: snippet de console que testa o caminho busca → "Acompanhar compra" → tela de proposta
(sem aceitar termo nem preencher). Travas do caminho: CLAUDE.md §19.

Testes: `node --test extensao_compras/test/lib.test.js` (17 — inclui checksum calculado pelo Python batendo
com o JS) e `python -m pytest -p no:dash extensao_compras/test/test_content_fixture.py` (18, incluindo a estrutura
da tela real com `data-test` — Chromium real
contra `test/fixture_proposta.html`, layout **simulado** com máscara de moeda e botões Salvar/Enviar-armadilha;
prova que não clica, não chuta campo sem vínculo forte, recusa maior desconto / valor total / página com
várias compras / reinjeção). Checagem de mutação 20/nov/2026: cada trava desligada derruba ≥1 teste (a de
"bloco com 2 campos" é redundante com o limite de 2 níveis — mutação equivalente). Caminho de fallback
"setter" (quando a máscara rejeita `insertText`) não tem teste. **Não testada no DOM real do Compras.gov.br** — calibrar com "Diagnosticar" antes do 1º uso.

Ranqueamento: menos FALHA → menos "?" → mais OK → sem linha gamer (se o item não pede) → mais perto do mínimo pedido.
Faixa CATMAT tipo "SSD 110 a 300" / "RAM 4 a 8": produto acima do teto vira "?" (superior, confirmar no TR), não
FALHA; tela "até 14" continua rígida. Nobreak "saída 110/220" é ambíguo no CATMAT → "?" (conferir se exige bivolt).

Bugs pegos testando contra os itens reais antes de escrever (19/nov/2026): "Altura (bruto)" (caixa) lido como
ajuste de altura do monitor; polegada com ´´/’’ sumia no NFKD; "mini nobreak p/ roteador" e mini PC sem RAM/SSD
ganhando por ficha incompleta; "tomadas saída: 4" lido como tensão de saída; núcleos de CPU lidos de "6P+4E" /
"2NU" (nunca pelo nome i5/i7); Chromebook passando em item que pede Windows.

1ª rodada (71 itens, 40 dispensas): melhor fornecedor por item → ✅ 32 · ⚠️ 24 · ❌ 4 · ⛔ 11 (fora de escopo).

## Robô de lances — `extensao_lances/` (v0.3, 18/dez/2026)

Extensão Chrome (Manifest V3) na sala de disputa do Compras.gov.br. Padrão **modo sombra** (lê e registra o lance
que daria); compra **ARMADA** no popup → envia até o piso. Regra de lance e travas: CLAUDE.md §19.

| Arquivo | O que faz |
|---|---|
| `manifest.json` | `storage`, `identity`, `alarms`, `notifications`; content script em todo `comprasnet-web/*` (pra ver a página de "acesso não autorizado"); hosts `cnetmobile.estaleiro.serpro.gov.br` e `sheets.googleapis.com`; `key` fixa o ID `aoiccgagoahgakmnhmboimpjgmicfpkb` (a credencial OAuth "Extensão do Chrome" do projeto Google depende dele); `oauth2.client_id` + escopo `spreadsheets.readonly` |
| `lib.js` | Funções puras: `estadoItem` (intervalo em R$ ou %), `decidir` (centavos inteiros), `pisosDaPlanilha` (port de `pisos_lances.py`), `travaEnvio` (todas as travas do envio), CSV |
| `background.js` | Login Google (`chrome.identity`) e leitura da aba Cotação a cada 5 min → `pisos_planilha` no storage |
| `content.js` | A cada 1 s lê cada `.cp-itens-disputa` (`data-test`: `situacao-item`, `valor-geral`, `valor-fornec`, `lance`, `btn-enviar-lance`; `i[title]` Ganhando/Perdendo), selo no item, log; `enviar()` é o único caminho que preenche/clica (insertText → relê → clica → trata diálogo → confere "meu valor") |
| `popup.html` / `popup.js` | Conectar Google / atualizar pisos, ARMAR/Desarmar por compra, DESARMAR TUDO, opção do aviso de 50%, log CSV |

Instalar: `chrome://extensions` → Modo do desenvolvedor → Carregar sem compactação → pasta `extensao_lances/`.
Precisa da aba da sala de disputa aberta e visível (aba de fundo é estrangulada pelo Chrome) e do PC acordado.
Conferência no terminal: `python cotacao_informatica/pisos_lances.py <spreadsheet_id> --data dd/mm/aaaa`.

Testes: `node --test extensao_lances/test/lib.test.js` (44 — inclui casos reais de 18/dez, sessão (queda, rearme, contador), cada trava de
`travaEnvio`, os mesmos casos de pisos do Python e checagem estática de que `enviar()` tem uma única chamada, logo
após `if (!trava.ok) continue`, que não há clique/preenchimento fora dela e que não há reload/evento sintético/fetch ao portal) e
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest cotacao_informatica/test_pisos_lances.py` (5).
**1º teste armado (18/dez, Dispensa 321 item 8):** `insertText` escreveu 19,97 mas o campo (PrimeNG InputNumber) ficou
`ng-pristine` — portal não registrou, nada foi enviado e o robô desarmou sozinho (trava "meu valor em 6 s"). Corrigido:
digitação tecla a tecla (keydown/keypress/keyup), validada na tela real ("19,9700" + `ng-dirty`), e trava nova: só clica
com o campo `ng-dirty`. 2º/3º/4º testes (12:18–12:39): campo ficou vazio — `keyCode` via `defineProperty` só existe no
mundo isolado do content script, a página recebia keyCode 0. Corrigido: `keyCode/which/charCode` no construtor do
`KeyboardEvent` (validado na tela real). Envio com o fix ainda não confirmado na tela real.

**Sessão (v0.3):** o portal desloga após tempo parado. O robô **não mantém a sessão viva** (CLAUDE.md §19). Ele
mede (log `log_sessao`: cada carregamento da sala — `reload` = F5 manual —, última interação real do usuário e
hora do logout), detecta a queda (página "acesso não autorizado"/login) → desarma todas as compras + notificação
do Windows + título piscando, e **rearma sozinho** as compras que estavam armadas quando você loga de novo e abre
a sala (pisos com < 15 min, até 12 h depois da queda). O selo mostra quanto falta pro fim do período de lances
(dispensa) ou o "tempo restante" (pregão).

### Histórico e pendências

- **18/dez/2026 — PENDENTE: logout por inatividade do Compras.gov durante disputa longa** (dispensa 08h–14h). Tempo
  de logout não é publicado (manuais e comunicados do Compras.gov não informam). Usuário pediu F5 automático a cada
  5 min, nunca nos 5 min finais da fase; **não implementado** — manter a sessão viva automaticamente (reload, ping,
  atividade simulada, "continuar" automático) burla o controle de inatividade do portal. Caminhos em aberto:
  (1) medir o tempo real com o `log_sessao` (2–3 quedas); (2) perguntar à Central de Atendimento Compras.gov
  (0800 978 9001) se há sessão estendida/regra oficial pra fornecedor em disputa; (3) F5 manual do usuário,
  sempre antes dos 5 min finais. Retomar quando houver a medição ou a resposta da Central.
- **18/dez/2026 — PENDENTE (desenho, não programado): "janela de ataque" por compra.** Origem: Dispensa 321/2026
  (UASG 986969) item 8 — outro robô cobre cada lance em ~1 s com −R$ 0,01 (19,99→19,80 em minutos); duelar cedo só
  derruba o preço antes da hora. Pedido do usuário: compra armada só lança **no último 1 min** antes do fim do período
  (dispensa = encerramento fixo, lido do cabeçalho "Período para envio de lances"). Conflito a resolver no desenho: com
  as travas atuais (≥3 s entre lances do item, ≤10/min) o robô desce no máximo ~R$ 0,10 em 1 min — contra robô que
  cobre na hora, não alcança. Opções: (a) janela maior (ex. 10 min); (b) degrau maior dentro da janela (ex. dividir
  melhor−piso pelos lances que cabem no tempo restante); (c) afrouxar as travas só dentro da janela. Pregão (modo
  aberto com prorrogação/aleatório) não tem fim fixo — janela não se aplica igual; definir antes de programar.
