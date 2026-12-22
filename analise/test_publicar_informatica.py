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
                         "Tipo de precificação", "Obs", "▶ Ler TR", "▶ Cotar")
    assert COLS_ROBO == CABECALHO[:16] and COLS_USUARIO == ("Obs", "▶ Ler TR", "▶ Cotar")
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


from publicar_informatica import CABECALHO, CabecalhoInvalido, plano_escrita  # noqa: E402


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
    assert "Editais!Q5" not in plano and "Editais!R5" not in plano   # colunas do usuário nunca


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


def test_plano_edital_usa_user_entered_e_resto_raw():
    plano = plano_escrita(list(CABECALHO), [], [_linha("N")])
    entradas = {p["range"]: p["entrada"] for p in plano}
    assert entradas["Editais!B3"] == "USER_ENTERED"
    assert entradas["Editais!C3"] == "RAW"
    assert entradas["Editais!E3"] == "RAW"
    assert entradas["Editais!L3"] == "RAW"


def test_plano_cnpj_texto_ja_gravado_nao_regrava():
    linha_atual = [f"{c}:x" for c in CABECALHO]
    linha_atual[0], linha_atual[2] = "ID1", "01377215000199"
    nova = _linha("ID1")
    nova["CNPJ"] = "01377215000199"
    assert "Editais!C3" not in _alvos(plano_escrita(list(CABECALHO), [linha_atual], [nova]))


def test_plano_id_novo_repetido_na_lista_vale_a_ultima():
    plano = _alvos(plano_escrita(list(CABECALHO), [], [_linha("N", "a"), _linha("N", "b")]))
    assert plano["Editais!B3"] == "Edital:b"
    assert not any(r.startswith("Editais!") and r.endswith("4") for r in plano)


def test_plano_coluna_do_robo_repetida_no_cabecalho_falha():
    cab = list(CABECALHO) + ["Portal"]
    with pytest.raises(CabecalhoInvalido):
        plano_escrita(cab, [], [_linha("N")])


def test_plano_coluna_de_usuario_repetida_no_cabecalho_passa():
    cab = list(CABECALHO) + ["Obs"]
    plano = _alvos(plano_escrita(cab, [], [_linha("N")]))
    assert plano["Editais!B3"] == "Edital:x"


def test_plano_linha_curta_e_cabecalho_com_celulas_vazias_no_fim():
    cab = list(CABECALHO) + ["", ""]
    dados = [["ID1", "Edital:x"]]          # Sheets corta as células vazias do fim da linha
    plano = _alvos(plano_escrita(cab, dados, [_linha("ID1")]))
    assert plano["Editais!C3"] == "CNPJ:x"
    assert "Editais!A3" not in plano


from publicar_informatica import separar_por_entrada, sql_recorte


def test_sql_recorte_condicoes():
    s = sql_recorte()
    for trecho in ("COALESCE(e.srp, FALSE) = FALSE", "ILIKE 'Dispensa%%'", "ILIKE 'Preg%%Eletr%%'",
                   "i.categoria IS NOT NULL", "data_fim_vigencia >",
                   "e.numero_controle_pncp = ANY(%(ids)s)"):
        assert trecho in s


def test_separar_por_entrada_agrupa_remove_chave_e_mantem_ordem():
    plano = [
        {"range": "Editais!B3", "values": [["=X"]], "entrada": "USER_ENTERED"},
        {"range": "Editais!C3", "values": [["01"]], "entrada": "RAW"},
        {"range": "Editais!E3", "values": [["17/12 08:00"]], "entrada": "RAW"},
        {"range": "Editais!B4", "values": [["=Y"]], "entrada": "USER_ENTERED"},
    ]
    g = separar_por_entrada(plano)
    assert g == {
        "USER_ENTERED": [{"range": "Editais!B3", "values": [["=X"]]},
                         {"range": "Editais!B4", "values": [["=Y"]]}],
        "RAW": [{"range": "Editais!C3", "values": [["01"]]},
                {"range": "Editais!E3", "values": [["17/12 08:00"]]}],
    }
    assert "entrada" in plano[0]          # não muta a entrada


def test_separar_por_entrada_omite_grupo_vazio():
    assert separar_por_entrada([{"range": "A1", "values": [["x"]], "entrada": "RAW"}]) == {
        "RAW": [{"range": "A1", "values": [["x"]]}]}
    assert separar_por_entrada([]) == {}


def test_ultima_linha_do_plano():
    from publicar_informatica import ultima_linha_do_plano
    assert ultima_linha_do_plano([]) == 0
    assert ultima_linha_do_plano([{"range": "Editais!B3"}, {"range": "Editais!AB1234"},
                                  {"range": "Editais!C999"}]) == 1234


# ---- Revisão final: B (HYPERLINK canônico), C (normalização), D (parcial), E (URL) ----
from publicar_informatica import _canon_hyperlink, _igual, _norm_cel, _valor_ref, posicoes  # noqa: E402


def test_canon_hyperlink_virgula_e_ponto_e_virgula_iguais():
    assert _igual('=HYPERLINK("http://a";"X")', '=HYPERLINK("http://a","X")')
    assert _igual('=HYPERLINK("http://a"; "X" )', '=HYPERLINK("http://a";"X")')


def test_canon_hyperlink_label_diferente_nao_igual():
    assert not _igual('=HYPERLINK("http://a";"X")', '=HYPERLINK("http://a";"Y")')


def test_canon_hyperlink_minusculo_igual():
    assert _igual('=hyperlink("http://a";"X")', '=HYPERLINK("http://a";"X")')


def test_canon_hyperlink_aspas_escapadas():
    assert _canon_hyperlink('=HYPERLINK("http://a";"Ele ""disse""")') == ("http://a", 'Ele "disse"')
    assert _canon_hyperlink("texto") is None


def test_plano_numerico_no_id_e_no_cabecalho_nao_quebra():
    cab = list(CABECALHO) + [2026]
    linha = [""] * len(cab)
    linha[0] = 12345
    nova = _linha("12345")
    plano = plano_escrita(cab, [linha], [nova])
    assert "Editais!B3" in _alvos(plano)


def test_plano_cabecalho_com_espaco_no_id_e_achado():
    cab = list(CABECALHO)
    cab[0] = "ID "
    assert posicoes(cab)["ID"] == 0
    assert _norm_cel(7) == "7" and _norm_cel(None) == ""
    plano = plano_escrita(cab, [], [_linha("N")])
    assert "Editais!A3" in _alvos(plano)


def test_valor_ref_parcial():
    itens = [{"quantidade": 2, "valor_unitario_estimado": 241.0},
             {"quantidade": 3, "valor_unitario_estimado": None}]
    assert _valor_ref(itens) == "≥ 482.00"
    assert _valor_ref(itens[:1]) == 482.0
    assert _valor_ref([itens[1]]) == ""


def test_linha_edital_url_so_digitos():
    e = dict(EDITAL, orgao_cnpj="01.377.215/0001-99", ano=" 2026", numero_sequencial="26/")
    assert "/01377215000199/2026/26" in linha_edital(e, ITENS)["Edital"]


@pytest.mark.parametrize("status,aviso", [
    ("ilegível", "⚠️ TR ilegível — conferir"),
    ("sem TR", "⚠️ sem TR no PNCP — pedir ao órgão"),
    ("rejeitado", "⚠️ leitura rejeitada — conferir"),
])
def test_linha_edital_aviso_de_leitura_do_tr(status, aviso):
    e = dict(EDITAL, tr_status=status, habilitacao_flags=["⛔ Atestado"])
    assert linha_edital(e, ITENS)["Habilitação"] == aviso


def test_linha_edital_tr_incompleto_mostra_so_o_simbolo():
    e = dict(EDITAL, tr_status="incompleto", habilitacao_flags=["⛔ Atestado"])
    assert linha_edital(e, ITENS)["Habilitação"] == "⚠️\n⛔ Atestado"
    assert linha_edital(dict(e, habilitacao_flags=[]), ITENS)["Habilitação"] == "⚠️"
