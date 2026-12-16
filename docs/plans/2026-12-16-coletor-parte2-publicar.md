# Coletor Informática — Parte 2 (Publicar) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A aba `Editais` da planilha de cotação de informática passa a ser preenchida sozinha (diariamente, GitHub Actions) com os editais do recorte, sem nunca tocar nas colunas do usuário.

**Architecture:** `analise/publicar_informatica.py` tem 3 camadas: (1) puro — monta a linha de cada edital (`linha_edital`) e o plano de escrita a partir do que já está na aba (`plano_escrita`: acha linha pelo ID, coluna pelo cabeçalho, nunca escreve em Decisão/Obs); (2) leitura do banco (`carregar_recorte`); (3) Google Sheets via conta de serviço (`abrir_planilha`, `garantir_aba`, `publicar`). Roda depois do enriquecer e da varredura.

**Tech Stack:** Python 3.11, psycopg2, gspread 6.x + google-auth (conta de serviço), pytest, GitHub Actions.

**Spec:** `docs/specs/2026-12-16-coletor-informatica-design.md` (§2.1 regras de escrita, §4.1 aba Editais, §8 fatia 2)

## Global Constraints

- Planilha: id `19gwI3KxjlIaUOWwq77DgxfWoSPixPJ0e4B_EMybeLh0` (decisão do usuário 16/12/2026: aba nova `Editais` na planilha existente, não planilha nova). Id vem do env `PLANILHA_COLETOR_ID` (GitHub Secret; repo é público).
- Credencial: conta de serviço `licit-publicar` (projeto `mindful-hall-501916-s4`), JSON no env `GOOGLE_SA_JSON` (Actions) ou arquivo em `GOOGLE_SA_FILE` (local, `C:\Users\ghumb\code\licit\sa-publicar.json`, gitignorado). Nunca imprimir a chave.
- Linha 1 (texto exato): `REGRAS DA LISTA: PNCP, proposta aberta · Dispensa + Pregão eletrônico · Só não-SRP · Item de: SSD, RAM, Teclado/Mouse, Headset, Webcam, Nobreak, Monitor, Pen drive · Portal e CAPAG só informam`
- Cabeçalho (linha 2), nesta ordem, nomes exatos: `ID`, `Edital`, `CNPJ`, `UASG`, `Encerra`, `Modalidade`, `Modo de disputa`, `Portal`, `Esfera / CAPAG`, `ME/EPP`, `Itens de interesse`, `Valor ref.`, `Julgamento item/lote`, `Entrega · Pagamento`, `Habilitação`, `Tipo de precificação`, `Decisão`, `Obs`.
- Colunas do robô = as 16 primeiras. `Decisão` (lista: `Ler TR`, `SIM`, `NÃO`) e `Obs` são do usuário: o robô **nunca** escreve nelas.
- Regras de escrita (spec §2.1): linha achada só pelo ID; coluna achada só pelo nome do cabeçalho; edital novo = linha depois da última; existente = atualiza só colunas do robô; robô nunca apaga linha. Cancelado depois de publicado: linha fica, `Edital` ganha prefixo `❌ cancelado · `.
- Recorte: proposta aberta + modalidade Dispensa ou Pregão eletrônico + `srp = false` + ≥1 item com `categoria` não nula. Editais já publicados continuam sendo atualizados (ex.: cancelamento) mesmo fora do recorte.
- M–P (`Julgamento item/lote`, `Entrega · Pagamento`, `Habilitação`, `Tipo de precificação`) vazias até a leitura do TR (parte 3); `julgamento` NULL = não verificado → célula vazia nesta parte.
- Nada escreve na planilha real sem aprovação do usuário (Task 4 Step 4). Subagentes nunca usam `DATABASE_URL` nem a credencial.
- pytest: `cd analise && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest test_publicar_informatica.py -v`.
- Commits terminam com `Co-Authored-By:` + modelo real.

---

## File Structure

| Arquivo | Ação | Responsabilidade |
|---|---|---|
| `analise/publicar_informatica.py` | Criar | constantes da aba; `linha_edital`, `plano_escrita` (puros); `carregar_recorte` (banco); `abrir_planilha`, `garantir_aba`, `publicar` (Sheets) |
| `analise/test_publicar_informatica.py` | Criar | testes das funções puras |
| `analise/requirements.txt` | Modificar | `gspread>=6.1`, `google-auth>=2.29` |
| `.github/workflows/informatica_coletor.yml` | Modificar | passo Publicar depois do enriquecer |
| `.github/workflows/informatica_varredura.yml` | Modificar | passo Publicar depois da varredura |
| `README.md` Parte 4 | Modificar | seção "Publicar (aba Editais)" |
| `docs/specs/2026-12-16-coletor-informatica-design.md` | Modificar | planilha existente + conta de serviço |

---

### Task 1: `linha_edital` — edital do banco → linha da aba

**Files:**
- Create: `analise/publicar_informatica.py`
- Test: `analise/test_publicar_informatica.py`

**Interfaces:**
- Produces: `LINHA1: str`, `CABECALHO: tuple[str, ...]` (18 nomes), `COLS_ROBO: tuple[str, ...]` (16 primeiros), `COLS_USUARIO = ("Decisão", "Obs")`, `linha_edital(e: dict, itens: list[dict]) -> dict[str, object]` — chaves = `COLS_ROBO`. `e` tem as colunas de `informatica.editais`; `itens` = itens do edital com `categoria` não nula (dicts com `numero_item`, `categoria`, `quantidade`, `valor_unitario_estimado`, `orcamento_sigiloso`, `julgamento`).

- [ ] **Step 1: Write the failing tests**

Criar `analise/test_publicar_informatica.py`:

```python
"""Testes de publicar_informatica.py — funções puras (sem banco, sem Google)."""
import pytest

from publicar_informatica import CABECALHO, COLS_ROBO, COLS_USUARIO, LINHA1, linha_edital

EDITAL = {
    "numero_controle_pncp": "01377215000199-1-000026/2026",
    "orgao_nome": "CONSELHO REGIONAL DE PSICOLOGIA DE MS - 14 REGIAO",
    "orgao_cnpj": "01377215000199", "ano": "2026", "numero_sequencial": "26",
    "municipio_nome": "Campo Grande", "uf": "MS",
    "modalidade_licitacao_nome": "Dispensa", "titulo": "Aviso de Contratação Direta nº 26/2026",
    "data_fim_vigencia": "2026-12-17T08:00", "uasg": "928062", "modo_disputa": "Dispensa Com Disputa",
    "portal": "Compras.gov.br", "capag": "Federal", "me_epp_resumo": "todos", "cancelado": False,
    "habilitacao_flags": None, "entrega": None, "pagamento": None, "modelo_proposta": None,
    "tr_status": "pendente",
}
ITENS = [
    {"numero_item": 1, "categoria": "Headset", "quantidade": 4, "valor_unitario_estimado": 120.5,
     "orcamento_sigiloso": False, "julgamento": None},
    {"numero_item": 3, "categoria": "Nobreak", "quantidade": 2.0, "valor_unitario_estimado": 800,
     "orcamento_sigiloso": False, "julgamento": None},
]


def test_cabecalho_e_colunas():
    assert CABECALHO == ("ID", "Edital", "CNPJ", "UASG", "Encerra", "Modalidade", "Modo de disputa",
                         "Portal", "Esfera / CAPAG", "ME/EPP", "Itens de interesse", "Valor ref.",
                         "Julgamento item/lote", "Entrega · Pagamento", "Habilitação",
                         "Tipo de precificação", "Decisão", "Obs")
    assert COLS_ROBO == CABECALHO[:16] and COLS_USUARIO == ("Decisão", "Obs")
    assert LINHA1.startswith("REGRAS DA LISTA: PNCP, proposta aberta")


def test_linha_edital_basico():
    l = linha_edital(EDITAL, ITENS)
    assert set(l) == set(COLS_ROBO)
    assert l["ID"] == "01377215000199-1-000026/2026"
    assert l["Edital"] == ('=HYPERLINK("https://pncp.gov.br/app/editais/01377215000199/2026/26";'
                           '"CONSELHO REGIONAL DE PSICOLOGIA DE MS - 14 REGIAO – Campo Grande/MS · Dispensa 26/2026")')
    assert l["CNPJ"] == "01377215000199"
    assert l["UASG"] == "928062"
    assert l["Encerra"] == "17/12 08:00"
    assert l["Modalidade"] == "Dispensa"
    assert l["Modo de disputa"] == "Dispensa Com Disputa"
    assert l["Portal"] == "Compras.gov.br"
    assert l["Esfera / CAPAG"] == "Federal"
    assert l["ME/EPP"] == "todos"
    assert l["Itens de interesse"] == "it 1: Headset (4×)\nit 3: Nobreak (2×)"
    assert l["Valor ref."] == pytest.approx(4 * 120.5 + 2 * 800)
    for c in ("Julgamento item/lote", "Entrega · Pagamento", "Habilitação", "Tipo de precificação"):
        assert l[c] == ""


def test_linha_edital_pregao_titulo_edital():
    e = dict(EDITAL, modalidade_licitacao_nome="Pregão - Eletrônico", titulo="Edital nº 90012/2026")
    assert linha_edital(e, ITENS)["Edital"].endswith('· Pregão 90012/2026")')


def test_linha_edital_aspas_no_nome_escapadas():
    e = dict(EDITAL, orgao_nome='ESCOLA "MODELO"')
    assert 'ESCOLA ""MODELO""' in linha_edital(e, ITENS)["Edital"]


def test_linha_edital_cancelado():
    l = linha_edital(dict(EDITAL, cancelado=True), ITENS)
    assert ';"❌ cancelado · CONSELHO' in l["Edital"]


def test_linha_edital_sigiloso_e_sem_valor():
    itens = [dict(ITENS[0], orcamento_sigiloso=True, valor_unitario_estimado=None)]
    assert linha_edital(EDITAL, itens)["Valor ref."] == "sigiloso"
    itens = [dict(ITENS[0], valor_unitario_estimado=None)]
    assert linha_edital(EDITAL, itens)["Valor ref."] == ""


def test_linha_edital_campos_do_tr():
    e = dict(EDITAL, tr_status="lido", habilitacao_flags=["⛔ Atestado", "⚠️ Lote? conferir"],
             entrega="30 dias", pagamento="30 dias", modelo_proposta=True)
    itens = [dict(ITENS[0], julgamento="item"), dict(ITENS[1], julgamento="lote")]
    l = linha_edital(e, itens)
    assert l["Habilitação"] == "⛔ Atestado\n⚠️ Lote? conferir"
    assert l["Entrega · Pagamento"] == "30 dias · 30 dias"
    assert l["Tipo de precificação"] == "Modelo de proposta"
    assert l["Julgamento item/lote"] == "item, lote"


def test_linha_edital_tr_lido_sem_pontos():
    e = dict(EDITAL, tr_status="lido", habilitacao_flags=[])
    assert linha_edital(e, ITENS)["Habilitação"] == "—"


def test_linha_edital_campos_nulos_viram_vazio():
    e = dict(EDITAL, uasg=None, capag=None, me_epp_resumo=None, modo_disputa=None)
    l = linha_edital(e, ITENS)
    assert (l["UASG"], l["Esfera / CAPAG"], l["ME/EPP"], l["Modo de disputa"]) == ("", "", "", "")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd analise && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest test_publicar_informatica.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'publicar_informatica'`

- [ ] **Step 3: Write the implementation**

Criar `analise/publicar_informatica.py`:

```python
#!/usr/bin/env python3
"""
publicar_informatica.py — Publica o recorte do Coletor na aba "Editais" da planilha de
cotação de informática (spec docs/specs/2026-12-16-coletor-informatica-design.md §4.1).

Regras de escrita (spec §2.1): linha achada só pelo ID (coluna "ID"), coluna achada só
pelo nome do cabeçalho (linha 2), edital novo entra depois da última linha, existente só
tem as colunas do robô atualizadas, nada é apagado. "Decisão" e "Obs" são do usuário: o
robô nunca escreve nelas.

Uso:
    python publicar_informatica.py            # publica (precisa DATABASE_URL, PLANILHA_COLETOR_ID
                                              #  e GOOGLE_SA_JSON ou GOOGLE_SA_FILE)
    python publicar_informatica.py --simular  # só imprime o plano (não escreve na planilha)
"""

import re

ABA = "Editais"
LINHA_CABECALHO = 2          # linha 1 = regras, linha 2 = cabeçalho, dados da linha 3
PRIMEIRA_LINHA_DADOS = 3

LINHA1 = ("REGRAS DA LISTA: PNCP, proposta aberta · Dispensa + Pregão eletrônico · Só não-SRP · "
          "Item de: SSD, RAM, Teclado/Mouse, Headset, Webcam, Nobreak, Monitor, Pen drive · "
          "Portal e CAPAG só informam")

CABECALHO = ("ID", "Edital", "CNPJ", "UASG", "Encerra", "Modalidade", "Modo de disputa",
             "Portal", "Esfera / CAPAG", "ME/EPP", "Itens de interesse", "Valor ref.",
             "Julgamento item/lote", "Entrega · Pagamento", "Habilitação",
             "Tipo de precificação", "Decisão", "Obs")
COLS_ROBO = CABECALHO[:16]
COLS_USUARIO = ("Decisão", "Obs")
DECISOES = ("Ler TR", "SIM", "NÃO")

_RE_NUMERO = re.compile(r"n[º°o]\s*(\S+)", re.IGNORECASE)


def _txt(v) -> str:
    return "" if v is None else str(v)


def _modalidade_curta(modalidade: str | None) -> str:
    m = (modalidade or "").lower()
    if m.startswith("dispensa"):
        return "Dispensa"
    if m.startswith("preg"):
        return "Pregão"
    return modalidade or ""


def _encerra(fim: str | None) -> str:
    # "2026-12-17T08:00" -> "17/12 08:00"
    if not fim or len(fim) < 16:
        return _txt(fim)
    return f"{fim[8:10]}/{fim[5:7]} {fim[11:16]}"


def _qtd(q) -> str:
    if q is None:
        return "?"
    q = float(q)
    return str(int(q)) if q.is_integer() else str(q).replace(".", ",")


def _valor_ref(itens: list[dict]):
    total, tem_valor, sigiloso = 0.0, False, False
    for x in itens:
        if x.get("orcamento_sigiloso"):
            sigiloso = True
        q, vu = x.get("quantidade"), x.get("valor_unitario_estimado")
        if q is not None and vu is not None:
            total += float(q) * float(vu)
            tem_valor = True
    if tem_valor:
        return round(total, 2)
    return "sigiloso" if sigiloso else ""


def linha_edital(e: dict, itens: list[dict]) -> dict:
    """Linha da aba (só colunas do robô) a partir do edital e dos itens com categoria-foco."""
    m = _RE_NUMERO.search(e.get("titulo") or "")
    rotulo = (f"{e.get('orgao_nome') or ''} – {e.get('municipio_nome') or ''}/{e.get('uf') or ''} · "
              f"{_modalidade_curta(e.get('modalidade_licitacao_nome'))} {m.group(1) if m else ''}").strip()
    if e.get("cancelado"):
        rotulo = f"❌ cancelado · {rotulo}"
    link = (f"https://pncp.gov.br/app/editais/{e.get('orgao_cnpj')}/{e.get('ano')}/"
            f"{e.get('numero_sequencial')}")
    edital = f'=HYPERLINK("{link}";"{rotulo.replace(chr(34), chr(34) * 2)}")'

    itens = sorted(itens, key=lambda x: x.get("numero_item") or 0)
    lido = e.get("tr_status") == "lido"
    flags = e.get("habilitacao_flags") or []
    julg = sorted({x["julgamento"] for x in itens if x.get("julgamento")})
    entrega_pag = " · ".join(v for v in (e.get("entrega"), e.get("pagamento")) if v)
    return {
        "ID": e["numero_controle_pncp"],
        "Edital": edital,
        "CNPJ": _txt(e.get("orgao_cnpj")),
        "UASG": _txt(e.get("uasg")),
        "Encerra": _encerra(e.get("data_fim_vigencia")),
        "Modalidade": _modalidade_curta(e.get("modalidade_licitacao_nome")),
        "Modo de disputa": _txt(e.get("modo_disputa")),
        "Portal": _txt(e.get("portal")),
        "Esfera / CAPAG": _txt(e.get("capag")),
        "ME/EPP": _txt(e.get("me_epp_resumo")),
        "Itens de interesse": "\n".join(
            f"it {x.get('numero_item')}: {x.get('categoria')} ({_qtd(x.get('quantidade'))}×)" for x in itens),
        "Valor ref.": _valor_ref(itens),
        "Julgamento item/lote": ", ".join(julg),
        "Entrega · Pagamento": entrega_pag,
        "Habilitação": "\n".join(flags) if flags else ("—" if lido else ""),
        "Tipo de precificação": "Modelo de proposta" if e.get("modelo_proposta") else "",
    }
```

- [ ] **Step 4: Run tests**

Run: `cd analise && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest test_publicar_informatica.py -v`
Expected: todos PASS

- [ ] **Step 5: Commit**

```bash
git add analise/publicar_informatica.py analise/test_publicar_informatica.py
git commit -m "feat(informatica): publicar — linha da aba Editais a partir do banco"
```

---

### Task 2: `plano_escrita` — achar linha por ID, coluna por cabeçalho

**Files:**
- Modify: `analise/publicar_informatica.py` (adicionar no fim)
- Test: `analise/test_publicar_informatica.py` (adicionar no fim)

**Interfaces:**
- Consumes: `COLS_ROBO`, `COLS_USUARIO`, `LINHA_CABECALHO`, `PRIMEIRA_LINHA_DADOS`, `ABA` (Task 1)
- Produces: `class CabecalhoInvalido(Exception)`; `plano_escrita(cabecalho: list[str], dados: list[list[str]], linhas: list[dict]) -> list[dict]` — retorna lista de `{"range": "Editais!C5", "values": [[valor]]}` pronta para `values_batch_update` (USER_ENTERED). `cabecalho` = linha 2 lida da aba; `dados` = linhas 3+ lidas com render FORMULA; `linhas` = saídas de `linha_edital`.

- [ ] **Step 1: Write the failing tests**

Adicionar ao fim de `analise/test_publicar_informatica.py`:

```python
from publicar_informatica import CABECALHO, CabecalhoInvalido, plano_escrita


def _linha(id_, valor="x"):
    l = {c: f"{c}:{valor}" for c in COLS_ROBO}
    l["ID"] = id_
    return l


def _alvos(plano):
    return {p["range"]: p["values"][0][0] for p in plano}


def test_plano_novo_edital_vai_depois_da_ultima_linha():
    dados = [["A1"] + [""] * 17, ["A2"] + [""] * 17]          # linhas 3 e 4 ocupadas
    plano = _alvos(plano_escrita(list(CABECALHO), dados, [_linha("NOVO")]))
    assert plano["Editais!A5"] == "NOVO"
    assert plano["Editais!B5"] == "Edital:x"
    assert "Editais!Q5" not in plano and "Editais!R5" not in plano   # Decisão/Obs nunca


def test_plano_existente_atualiza_so_o_que_mudou_e_so_colunas_do_robo():
    linha_atual = [f"{c}:x" for c in CABECALHO]
    linha_atual[0] = "ID1"
    linha_atual[16], linha_atual[17] = "SIM", "minha nota"
    nova = _linha("ID1")
    nova["Portal"] = "Portal:y"
    plano = _alvos(plano_escrita(list(CABECALHO), [linha_atual], [nova]))
    assert plano == {"Editais!H3": "Portal:y"}


def test_plano_acha_linha_pelo_id_mesmo_com_linhas_reordenadas():
    dados = [["ID2"] + [""] * 17, ["ID1"] + [""] * 17]
    plano = _alvos(plano_escrita(list(CABECALHO), dados, [_linha("ID1")]))
    assert plano["Editais!B4"] == "Edital:x"
    assert not any(r.endswith("3") for r in plano)


def test_plano_acha_coluna_pelo_cabecalho_mesmo_com_coluna_movida():
    cab = list(CABECALHO)
    cab[7], cab[8] = cab[8], cab[7]        # usuário trocou Portal e Esfera / CAPAG de lugar
    plano = _alvos(plano_escrita(cab, [], [_linha("N")]))
    assert plano["Editais!H3"] == "Esfera / CAPAG:x"
    assert plano["Editais!I3"] == "Portal:x"


def test_plano_coluna_extra_do_usuario_e_ignorada():
    cab = list(CABECALHO) + ["Minha coluna"]
    plano = _alvos(plano_escrita(cab, [], [_linha("N")]))
    assert "Editais!S3" not in plano


def test_plano_cabecalho_sem_coluna_do_robo_falha():
    cab = [c for c in CABECALHO if c != "Portal"]
    with pytest.raises(CabecalhoInvalido):
        plano_escrita(cab, [], [_linha("N")])


def test_plano_id_duplicado_na_aba_falha():
    dados = [["ID1"] + [""] * 17, ["ID1"] + [""] * 17]
    with pytest.raises(CabecalhoInvalido):
        plano_escrita(list(CABECALHO), dados, [_linha("ID1")])


def test_plano_linhas_vazias_no_meio_nao_viram_posicao_de_novo():
    dados = [["ID1"] + [""] * 17, [""] * 18, ["ID3"] + [""] * 17]   # linha 4 vazia
    plano = _alvos(plano_escrita(list(CABECALHO), dados, [_linha("NOVO")]))
    assert plano["Editais!A6"] == "NOVO"


def test_plano_valor_numerico_compara_com_texto_da_planilha():
    linha_atual = [f"{c}:x" for c in CABECALHO]
    linha_atual[0], linha_atual[11] = "ID1", "2082"
    nova = _linha("ID1")
    nova["Valor ref."] = 2082.0
    assert "Editais!L3" not in _alvos(plano_escrita(list(CABECALHO), [linha_atual], [nova]))
```

- [ ] **Step 2: Run to verify failure**

Run: `cd analise && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest test_publicar_informatica.py -k plano -v`
Expected: FAIL — `ImportError: cannot import name 'CabecalhoInvalido'`

- [ ] **Step 3: Implement**

Adicionar ao fim de `analise/publicar_informatica.py`:

```python
# ---- Plano de escrita (puro) ----

class CabecalhoInvalido(Exception):
    """Aba fora do padrão: falta coluna do robô ou ID repetido — não escreve nada."""


def _letra(idx0: int) -> str:
    s, n = "", idx0 + 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _igual(atual: str, novo) -> bool:
    if isinstance(novo, (int, float)):
        try:
            return float(str(atual).replace(",", ".")) == float(novo)
        except ValueError:
            return False
    return str(atual) == str(novo)


def plano_escrita(cabecalho: list[str], dados: list[list[str]], linhas: list[dict]) -> list[dict]:
    """Células a escrever. Linha pelo ID, coluna pelo cabeçalho, só colunas do robô, só o que mudou."""
    pos = {nome.strip(): i for i, nome in enumerate(cabecalho) if nome and nome.strip()}
    faltando = [c for c in COLS_ROBO if c not in pos]
    if faltando:
        raise CabecalhoInvalido(f"aba {ABA} sem coluna(s) do robô: {faltando}")
    i_id = pos["ID"]
    linha_do_id: dict[str, int] = {}
    ultima_ocupada = LINHA_CABECALHO
    for k, row in enumerate(dados):
        n = PRIMEIRA_LINHA_DADOS + k
        if any(str(v).strip() for v in row):
            ultima_ocupada = n
        id_ = str(row[i_id]).strip() if i_id < len(row) else ""
        if id_:
            if id_ in linha_do_id:
                raise CabecalhoInvalido(f"ID repetido na aba {ABA}: {id_} (linhas {linha_do_id[id_]} e {n})")
            linha_do_id[id_] = n

    plano, proxima = [], ultima_ocupada + 1
    for l in linhas:
        n = linha_do_id.get(l["ID"])
        atual = dados[n - PRIMEIRA_LINHA_DADOS] if n else []
        if not n:
            n, proxima = proxima, proxima + 1
        for col in COLS_ROBO:
            j = pos[col]
            velho = atual[j] if j < len(atual) else ""
            if atual and _igual(velho, l[col]):
                continue
            plano.append({"range": f"{ABA}!{_letra(j)}{n}", "values": [[l[col]]]})
    return plano
```

(`COLS_USUARIO` não entra em `COLS_ROBO`, então o laço nunca gera célula de Decisão/Obs.)

- [ ] **Step 4: Run all tests**

Run: `cd analise && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest test_publicar_informatica.py -v`
Expected: todos PASS

- [ ] **Step 5: Commit**

```bash
git add analise/publicar_informatica.py analise/test_publicar_informatica.py
git commit -m "feat(informatica): publicar — plano de escrita por ID e cabeçalho"
```

---

### Task 3: Banco + Google Sheets + CLI

**Files:**
- Modify: `analise/publicar_informatica.py`
- Modify: `analise/requirements.txt`
- Test: `analise/test_publicar_informatica.py`

**Interfaces:**
- Consumes: `linha_edital`, `plano_escrita`, constantes (Tasks 1-2)
- Produces: `sql_recorte() -> str`; `carregar_recorte(cur, ids_publicados: list[str]) -> list[dict]` (saídas de `linha_edital`); `abrir_planilha()`; `garantir_aba(sh) -> gspread.Worksheet`; `publicar(simular: bool = False) -> dict` (`{"novos": int, "celulas": int}`); CLI `--simular`.

- [ ] **Step 1: Failing test for the recorte SQL**

Adicionar ao fim de `analise/test_publicar_informatica.py`:

```python
from publicar_informatica import sql_recorte


def test_sql_recorte_condicoes():
    s = sql_recorte()
    for trecho in ("COALESCE(e.srp, FALSE) = FALSE", "ILIKE 'Dispensa%%'", "ILIKE 'Preg%%Eletr%%'",
                   "i.categoria IS NOT NULL", "data_fim_vigencia >",
                   "e.numero_controle_pncp = ANY(%(ids)s)"):
        assert trecho in s
```

Run: `cd analise && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest test_publicar_informatica.py -k sql -v` → FAIL (ImportError).

- [ ] **Step 2: Implement banco + Sheets + CLI**

Adicionar ao fim de `analise/publicar_informatica.py`:

```python
# ---- Banco ----

def sql_recorte() -> str:
    """Editais do recorte (linha 1) + os já publicados (pra atualizar cancelamento etc.)."""
    return """
        SELECT e.* FROM informatica.editais e
        WHERE (
            e.data_fim_vigencia > to_char(now() AT TIME ZONE 'America/Sao_Paulo', 'YYYY-MM-DD"T"HH24:MI')
            AND COALESCE(e.cancelado, FALSE) = FALSE
            AND COALESCE(e.srp, FALSE) = FALSE
            AND (e.modalidade_licitacao_nome ILIKE 'Dispensa%%' OR e.modalidade_licitacao_nome ILIKE 'Preg%%Eletr%%')
            AND EXISTS (SELECT 1 FROM informatica.itens i
                        WHERE i.numero_controle_pncp = e.numero_controle_pncp AND i.categoria IS NOT NULL)
        ) OR e.numero_controle_pncp = ANY(%(ids)s)
        ORDER BY e.data_fim_vigencia, e.numero_controle_pncp
    """


def carregar_recorte(cur, ids_publicados: list[str]) -> list[dict]:
    cur.execute(sql_recorte(), {"ids": ids_publicados})
    cols = [d[0] for d in cur.description]
    editais = [dict(zip(cols, r)) for r in cur.fetchall()]
    if not editais:
        return []
    cur.execute("""
        SELECT numero_controle_pncp, numero_item, categoria, quantidade, valor_unitario_estimado,
               orcamento_sigiloso, julgamento
        FROM informatica.itens WHERE categoria IS NOT NULL AND numero_controle_pncp = ANY(%(ids)s)
    """, {"ids": [e["numero_controle_pncp"] for e in editais]})
    cols = [d[0] for d in cur.description]
    por_edital: dict[str, list[dict]] = {}
    for r in cur.fetchall():
        x = dict(zip(cols, r))
        por_edital.setdefault(x["numero_controle_pncp"], []).append(x)
    return [linha_edital(e, por_edital.get(e["numero_controle_pncp"], [])) for e in editais]


# ---- Google Sheets (conta de serviço) ----

def abrir_planilha():
    import json
    import os

    import gspread
    if os.environ.get("GOOGLE_SA_JSON"):
        gc = gspread.service_account_from_dict(json.loads(os.environ["GOOGLE_SA_JSON"]))
    else:
        gc = gspread.service_account(filename=os.environ["GOOGLE_SA_FILE"])
    return gc.open_by_key(os.environ["PLANILHA_COLETOR_ID"])


def garantir_aba(sh):
    """Cria a aba Editais (linha 1, cabeçalho, congelar, lista de Decisão, proteção com aviso)
    só se ela não existir. Aba existente não é reformatada (usuário pode ter mexido)."""
    import gspread
    try:
        return sh.worksheet(ABA)
    except gspread.WorksheetNotFound:
        pass
    ws = sh.add_worksheet(title=ABA, rows=1000, cols=len(CABECALHO))
    ws.update(range_name="A1", values=[[LINHA1]])
    ws.update(range_name=f"A{LINHA_CABECALHO}", values=[list(CABECALHO)])
    sid = ws.id
    i_dec = CABECALHO.index("Decisão")
    sh.batch_update({"requests": [
        {"updateSheetProperties": {"properties": {"sheetId": sid, "gridProperties": {"frozenRowCount": 2}},
                                   "fields": "gridProperties.frozenRowCount"}},
        {"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 1, "endRowIndex": 2},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                        "fields": "userEnteredFormat.textFormat.bold"}},
        {"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 2},
                        "cell": {"userEnteredFormat": {"wrapStrategy": "WRAP", "verticalAlignment": "TOP"}},
                        "fields": "userEnteredFormat.wrapStrategy,userEnteredFormat.verticalAlignment"}},
        {"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 2,
                                  "startColumnIndex": CABECALHO.index("Valor ref."),
                                  "endColumnIndex": CABECALHO.index("Valor ref.") + 1},
                        "cell": {"userEnteredFormat": {"numberFormat": {"type": "CURRENCY",
                                                                        "pattern": "R$ #,##0.00"}}},
                        "fields": "userEnteredFormat.numberFormat"}},
        {"setDataValidation": {"range": {"sheetId": sid, "startRowIndex": 2,
                                         "startColumnIndex": i_dec, "endColumnIndex": i_dec + 1},
                               "rule": {"condition": {"type": "ONE_OF_LIST",
                                                      "values": [{"userEnteredValue": d} for d in DECISOES]},
                                        "showCustomUi": True, "strict": False}}},
        {"addProtectedRange": {"protectedRange": {
            "range": {"sheetId": sid, "startColumnIndex": 0, "endColumnIndex": len(COLS_ROBO)},
            "description": "Colunas do robô (Coletor) — editar pode ser sobrescrito", "warningOnly": True}}},
    ]})
    return ws


def publicar(simular: bool = False) -> dict:
    import os

    import psycopg2
    sh = abrir_planilha()
    ws = garantir_aba(sh)
    todas = ws.get_all_values(value_render_option="FORMULA")
    cabecalho = todas[LINHA_CABECALHO - 1] if len(todas) >= LINHA_CABECALHO else []
    dados = todas[LINHA_CABECALHO:]
    i_id = cabecalho.index("ID") if "ID" in cabecalho else None
    ids = [r[i_id] for r in dados if i_id is not None and i_id < len(r) and r[i_id]]

    con = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        linhas = carregar_recorte(con.cursor(), ids)
    finally:
        con.close()

    plano = plano_escrita(cabecalho, dados, linhas)
    novos = len({l["ID"] for l in linhas} - set(ids))
    print(f"publicar: {len(linhas)} editais no recorte, {novos} novos, {len(plano)} células a escrever", flush=True)
    if plano and not simular:
        ws.spreadsheet.values_batch_update({"valueInputOption": "USER_ENTERED", "data": plano})
    return {"novos": novos, "celulas": len(plano)}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--simular", action="store_true", help="só mostra o plano, não escreve")
    args = ap.parse_args()
    publicar(simular=args.simular)


if __name__ == "__main__":
    main()
```

Em `analise/requirements.txt`, adicionar duas linhas (depois de `python-dotenv>=1.0`):

```
gspread>=6.1
google-auth>=2.29
```

- [ ] **Step 3: Run all tests + CLI help**

Run: `cd analise && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest test_publicar_informatica.py -v` → todos PASS.
Run: `cd analise && python publicar_informatica.py --help` → mostra `--simular` (não conecta em nada).

- [ ] **Step 4: Commit**

```bash
git add analise/publicar_informatica.py analise/test_publicar_informatica.py analise/requirements.txt
git commit -m "feat(informatica): publicar — recorte do banco, aba Editais via conta de serviço, CLI"
```

---

### Task 4: Workflows, docs e 1ª publicação (gate)

**Files:**
- Modify: `.github/workflows/informatica_coletor.yml`, `.github/workflows/informatica_varredura.yml`
- Modify: `README.md` (Parte 4), `docs/specs/2026-12-16-coletor-informatica-design.md`

- [ ] **Step 1: Workflow steps**

Em `.github/workflows/informatica_coletor.yml`, depois do passo do enriquecer, e em `.github/workflows/informatica_varredura.yml`, depois do passo da varredura, adicionar (mesma indentação dos passos vizinhos):

```yaml
      - name: Publicar na aba Editais (planilha de cotação)
        env:
          DATABASE_URL: ${{ secrets.DATABASE_URL }}
          GOOGLE_SA_JSON: ${{ secrets.GOOGLE_SA_JSON }}
          PLANILHA_COLETOR_ID: ${{ secrets.PLANILHA_COLETOR_ID }}
        working-directory: analise
        run: python publicar_informatica.py
```

- [ ] **Step 2: Docs**

README Parte 4, depois da seção "Campos do Coletor", adicionar:

```markdown
## Publicar — aba Editais (`publicar_informatica.py`, 16/dez/2026)

Escreve o recorte do Coletor na aba **Editais** da planilha de cotação de informática (id no secret
`PLANILHA_COLETOR_ID`). Roda depois do enriquecer (`informatica_coletor.yml`) e da varredura
(`informatica_varredura.yml`). Credencial: conta de serviço `licit-publicar` (projeto mindful-hall),
JSON no secret `GOOGLE_SA_JSON`; local, `GOOGLE_SA_FILE=<caminho do .json>`. A planilha precisa estar
compartilhada com o e-mail da conta (Editor).
- Linha 1 = regras, linha 2 = cabeçalho, dados da 3. Linha achada pelo **ID**, coluna pelo **nome do
  cabeçalho** (pode reordenar/mover colunas e ordenar linhas). Só as 16 colunas do robô são escritas, e só
  quando o valor mudou; **Decisão** e **Obs** nunca. Edital novo entra depois da última linha; nada é apagado.
- Aba sem coluna do robô ou com ID repetido → para sem escrever (`CabecalhoInvalido`).
- `python publicar_informatica.py --simular` mostra o plano sem escrever.
```

Spec: em §2 (Arquitetura) e §4 trocar "Planilha nova \"Coletor Informática\"" por "Aba nova `Editais` na planilha de cotação de informática existente (decisão do usuário 16/12/2026)"; em §5 tabela, linha Publicar: "GitHub Actions, conta de serviço `licit-publicar` (secret `GOOGLE_SA_JSON`)".

- [ ] **Step 3: Commit**

```bash
git add .github/workflows/informatica_coletor.yml .github/workflows/informatica_varredura.yml README.md docs/specs/2026-12-16-coletor-informatica-design.md
git commit -m "docs+ci(informatica): publicar na aba Editais depois da coleta"
```

- [ ] **Step 4: GATE — 1ª publicação (controller, com aprovação do usuário)**

Pré-requisito do usuário: conta de serviço criada, JSON em `C:\Users\ghumb\code\licit\sa-publicar.json`, planilha compartilhada com o e-mail da conta.

1. Simular: `cd analise && set -a; . /c/Users/ghumb/code/licit/.env; set +a; GOOGLE_SA_FILE='C:\Users\ghumb\code\licit\sa-publicar.json' PLANILHA_COLETOR_ID=19gwI3KxjlIaUOWwq77DgxfWoSPixPJ0e4B_EMybeLh0 python publicar_informatica.py --simular` — **atenção: a simulação já cria a aba vazia (garantir_aba)**; pedir aprovação antes.
2. Mostrar ao usuário: nº de editais/novos/células. Com aprovação, rodar sem `--simular`.
3. Verificar na planilha (leitura via MCP Google Sheets): A1 = LINHA1, linha 2 = CABECALHO, nº de linhas = nº de editais, Decisão vazia.
4. Teste de não-quebra (só com aprovação): usuário marca uma Decisão, ordena por Encerra; rodar de novo → Decisão preservada, 0 linhas novas, 0 células (nada mudou).
5. Secrets (aprovação explícita): `gh secret set GOOGLE_SA_JSON < "C:\Users\ghumb\code\licit\sa-publicar.json"` e `gh secret set PLANILHA_COLETOR_ID --body 19gwI3KxjlIaUOWwq77DgxfWoSPixPJ0e4B_EMybeLh0` (repo gabriel1berto/LICIT). Nunca ecoar o conteúdo.
6. Merge na main (aprovação) → próxima rodada do cron publica sozinha.
