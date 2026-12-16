# Coletor de Editais de Informática — Design

**Data:** 16/12/2026 · **Status:** aprovado em conversa, aguardando revisão do spec escrito
**Escopo:** ferramenta 1 de 4 da estrutura LICIT informática (Coletor → Recomendação por fornecedor →
Inteligência pós-disputa → Elaboração de documentos). As outras 3 terão spec própria.

## 1. Objetivo

Lista de editais de informática pronta pra decisão, atualizada sozinha, numa planilha Google, sem
depender de sessão com o Claude pra existir. Substitui a aba semanal manual (S3/DEZ e anteriores).

Critérios de "sólido" (definidos pelo usuário):
1. **Roda sem lembrar** — agendado; alerta só quando falha ou tem algo pra decidir.
2. **Não erra spec** — prefere "⚠️ conferir" / "TR não informa" a chutar.
3. **Planilha não quebra** — robô nunca escreve em coluna do usuário nem acha linha por posição.
4. **Usuário entende e mexe** — regras simples, documentadas, visíveis na própria planilha.

## 2. Arquitetura

```
PNCP ──(busca por termo 1x/dia + varredura 2x/dia, já existem)──▶ Postgres schema informatica
                                                                      │  depósito bruto, tudo,
                                                                      │  independente de filtro
                                                                      ▼
                                                     job PUBLICAR (filtro da linha 1)
                                                                      │
                                                                      ▼
                                              Planilha "Coletor Informática" — aba Editais / Itens
                                                                      │  usuário marca "Ler TR"
                                                                      ▼
                                   Camada 2: Claude Code neste PC (agendado) → JSON → validador → banco
```

- **Banco = fonte da verdade bruta.** Guarda todo edital coletado, sem cortar por CAPAG, portal ou SRP.
- **Planilha = recorte de trabalho** (decisão do usuário: planilha como base de trabalho, padrão "A").
  Toda coluna da planilha vem do banco; o banco pode ter mais colunas que a planilha, nunca menos.

### 2.1 Regras de escrita na planilha (fixadas 16/12/2026)

1. Toda linha tem coluna **ID**; robô localiza linha só pelo ID, nunca pelo número da linha.
2. Robô escreve **pelo nome do cabeçalho**, nunca pela letra da coluna.
3. Fórmula, se houver, fica no cabeçalho com `ARRAYFORMULA` (linha nova já nasce com ela).
4. Edital novo = linha inserida depois da última. Edital existente = atualização por ID **só nas colunas
   do robô**. Robô nunca apaga linha.
5. (adiado) Limite de tamanho / catálogo de preços — tratado na ferramenta 2.

## 3. Modelo de dados (Postgres, schema `informatica`)

Tabelas existentes `editais` e `itens`, ligadas por `numero_controle_pncp`. Colunas novas em *itálico*.

**`editais`** — 1 linha por edital
`numero_controle_pncp` (PK) · `orgao_cnpj` · `orgao_nome` · *`uasg`* (`unidadeOrgao.codigoUnidade`) ·
*`esfera`* (F/E/M, API do órgão) · *`capag`* (Tesouro, `dados_capag/`; federal = "Federal") · `uf` ·
`municipio_nome` · `modalidade_licitacao_nome` · *`modo_disputa`* (`modoDisputaNome`) · `srp` ·
*`portal`* (derivado de `link_sistema_origem`) · `link_sistema_origem` · `titulo`/`descricao` ·
`data_inicio_vigencia` · `data_fim_vigencia` · `situacao_nome` · `cancelado` · `valor_total_estimado` ·
*`me_epp_resumo`* (todos/alguns/nenhum, dos itens) · *`habilitacao_flags`* · *`entrega`* · *`pagamento`* ·
*`modelo_proposta`* (bool) · *`tr_status`* (pendente / regra / lido / ilegível / sem TR) · *`tr_lido_em`* ·
`termos` · `coletado_em` · `itens_coletados_em`

**`itens`** — 1 linha por item
(`numero_controle_pncp`, `numero_item`) (PK) · `descricao` · *`ncm`* (`ncmNbsCodigo`) ·
*`catmat`* (`catalogoCodigoItem`) · *`categoria`* (uma das 8 abaixo ou nula) · *`criterio`*
(`criterioJulgamentoNome`: menor preço / maior desconto) · *`julgamento`* (item / lote / global /
não verificado) · *`numero_lote`* · `quantidade` · `unidade_medida` · `valor_unitario_estimado` ·
`orcamento_sigiloso` · `beneficio_nome` (ME/EPP) · *`spec_tr`* · *`spec_fonte`* ("TR p.36" ou
"TR não informa") · *`tem_resultado`*

Fontes: API PNCP `api/consulta/v1/orgaos/{cnpj}/compras/{ano}/{seq}` (edital) e
`api/pncp/v1/.../itens` (itens). **A API não informa lote/grupo** — `julgamento` só vem do TR; até lá
fica `não verificado` (nunca assumir "por item").

**Categorias (8, vigentes desde 10/12/2026):** SSD · RAM · Teclado/Mouse · Headset · Webcam ·
Nobreak (inclui estabilizador tipo nobreak) · Monitor · Pen drive. Categoria passa a ser **gravada**
(hoje é calculada na leitura). Corrigir junto: falso negativo do `_EXCLUI` na descrição inteira (ex.
"cabo" derrubando teclado) e falsos positivos conhecidos (protetor auricular, tablete, projetor de
iluminação). NCM/CATMAT entram como sinal adicional.

## 4. Planilha

Planilha nova "Coletor Informática". Abas do robô protegidas (aviso ao editar, não bloqueio).

### 4.1 Aba `Editais`

**Linha 1 — fixa** (muda só quando a regra muda):

> **REGRAS DA LISTA:** PNCP, proposta aberta · Dispensa + Pregão eletrônico · Só não-SRP · Item de:
> SSD, RAM, Teclado/Mouse, Headset, Webcam, Nobreak, Monitor, Pen drive · Portal e CAPAG só informam

Linha 2 cabeçalho; dados da linha 3. Uma aba contínua (sem aba por semana); semana = filtro em Encerra.
Edital entra na lista se: proposta aberta + modalidade Dispensa ou Pregão eletrônico + `srp = false` +
ao menos 1 item com categoria.

| Col | Campo | Quem | Fonte |
|---|---|---|---|
| A | ID (`numero_controle_pncp`) | robô | API |
| B | Edital — órgão · cidade/UF · modalidade nº (link) | robô | API |
| C | CNPJ | robô | API |
| D | UASG | robô | API |
| E | Encerra | robô | API |
| F | Modalidade | robô | API |
| G | Modo de disputa | robô | API |
| H | Portal | robô | regra |
| I | Esfera / CAPAG | robô | API + Tesouro |
| J | ME/EPP | robô | API |
| K | Itens de interesse (ex. "it 12: Nobreak (1×)") | robô | API + categoria |
| L | Valor ref. (só itens de interesse) | robô | API |
| M | Julgamento item/lote | robô | TR |
| N | Entrega · Pagamento | robô | TR |
| O | Habilitação (bullets) | robô | TR |
| P | Tipo de precificação ("Modelo de proposta" ou vazio) | robô | TR |
| Q | **Decisão** — lista: `Ler TR` · `SIM` · `NÃO` | usuário | — |
| R | **Obs** | usuário | — |

Robô nunca escreve em Q e R. Cancelado depois de publicado: linha fica, B ganha prefixo "❌ cancelado".

**Coluna O — Habilitação:** só pontos de atenção, um por linha. Rótulos da lista fechada:

| Camada 1 (regra) | Camada 2 (Claude Code) |
|---|---|
| só ⚠️: `⚠️ Atestado?` · `⚠️ Amostra?` · `⚠️ Lote?` · `⚠️ Instalação/serviço?` | ⛔/⚠️ confirmados: `⛔ Atestado` · `⛔ Amostra` · `⛔ Lote/global` · `⛔ Instalação/serviço` · `⚠️ Amostra opcional` · `⚠️ Lote? conferir` · `⚠️ TR ≠ PNCP` |

Nada a atentar = `—`. Detalhe (cláusula, divergência) vai na **nota da célula**, não no texto.
Balanço, CNDs, catálogo, INMETRO **não aparecem** (rotina, não ponto de atenção).

### 4.2 Aba `Itens`

1 linha por item de interesse (categoria não nula) dos editais da aba `Editais`:
ID item · ID edital · nº · categoria · descrição PNCP · NCM · qtde · unidade · valor unitário ·
critério · ME/EPP · spec do TR · fonte da spec. Mesmas regras de escrita (§2.1). Alimenta a Cotação
(ferramenta 2).

## 5. Execução

| Etapa | Onde | Quando | Faz |
|---|---|---|---|
| Coleta | GitHub Actions (existe) | termo 1x/dia 02h30 · varredura 06h e 15h | grava editais/itens + campos novos da API |
| Publicar | GitHub Actions (novo) | depois de cada coleta | filtro da linha 1 → insere novos / atualiza A–P por ID |
| Camada 1 — regra | GitHub Actions (novo) | junto com Publicar, editais com `tr_status = pendente` | baixa TR, extrai texto, marca só ⚠️ por palavra-chave; preenche M–P com ⚠️/"pendente" |
| Camada 2 — Claude Code | este PC, Agendador do Windows (`claude -p`) | periódico; editais com Decisão = `Ler TR` e `tr_status ≠ lido` | lê TR → grava JSON → validador → banco → Publicar atualiza M–P e `spec_tr` |
| Alertas | Telegram | por evento | ver §6 |

### 5.1 Camada 2 — regras duras

- Claude Code **só lê PDF e grava JSON**. Não escreve na planilha nem no banco (incidente 23/jul,
  CLAUDE.md §7.16).
- Script determinístico valida o JSON: campos obrigatórios, rótulos só da lista fechada, toda spec com
  fonte (página/cláusula), nada além do schema. Inválido = rejeita e alerta; nunca grava parcial.
- Texto extraído abaixo de `LIMIAR_CHARS_CONFIAVEIS` ou PDF escaneado → `⚠️ TR ilegível — conferir`
  (CLAUDE.md §7.7). Sem TR no PNCP → `⚠️ sem TR no PNCP — pedir ao órgão`.
- Roda com a assinatura do usuário (sem API paga). PC desligado → Agendador roda na próxima vez que ligar.
- Leitura concluída não altera a Decisão do usuário; grava "TR lido em dd/mm" na nota da coluna O.

## 6. Alertas (Telegram)

- Job de coleta/publicação/camada falhou → alerta + link do log.
- Edital novo na lista encerrando em < 48 h → alerta (nome, encerra, itens).
- `Ler TR` sem TR disponível ou JSON rejeitado → alerta.

## 7. Testes

- **Categoria:** suíte atual de `filtro_informatica` + regressão dos casos reais (cabo/teclado, toner,
  controle remoto, protetor auricular, tablete, projetor de iluminação).
- **Camada 1:** gabarito = ~100 editais da S3/DEZ já classificados à mão (coluna Habilitação).
  Medir acerto/erro antes de ligar; regra nova só entra com caso de teste.
- **Publicar:** planilha cópia; ordenar linhas, mover coluna, editar Q/R → provar que robô acha a linha
  certa, escreve pela coluna certa e nunca toca Q/R.
- **Validador camada 2:** rejeita rótulo fora da lista, spec sem fonte, campo extra, JSON truncado.

## 8. Ordem de construção

Uma fatia por vez; cada uma testada e aprovada pelo usuário antes da próxima (CLAUDE.md §7.8).

1. **Banco:** colunas novas + preenchimento das que vêm da API (UASG, modo de disputa, esfera, CAPAG,
   portal, NCM, CATMAT, critério, categoria gravada + fixes do filtro).
2. **Publicar:** planilha nova, linha 1, abas `Editais`/`Itens` (A–L; M–P "pendente").
3. **Camada 1:** regra ⚠️.
4. **Camada 2:** Claude Code local com `Ler TR`.
5. **Alertas** Telegram.

## 9. Fora de escopo

- Catálogo/preço de fornecedor, recomendação de produto (ferramenta 2).
- Resultado de disputa, vencedor, marca (ferramenta 3).
- Proposta, declarações, pacote de habilitação (ferramenta 4).
- Coleta de pregão SRP na planilha (banco continua guardando).
- Credenciais de fornecedor (ferramenta 2 roda em repositório privado separado — repo `licit` é público).
