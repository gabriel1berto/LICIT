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
