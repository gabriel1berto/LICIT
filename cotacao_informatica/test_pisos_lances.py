"""python -m pytest cotacao_informatica/test_pisos_lances.py"""
from pisos_lances import pisos

CAB = ["Ref. edital", "Encerramento", "Link Portal", "Item", "Outra", "P minimo de edital (15%)"]
LINK = "https://cnetmobile.estaleiro.serpro.gov.br/comprasnet-web/public/compras/acompanhamento-compra?compra=11000106003232026"


def aba(*linhas, cab=CAB):
    return [["titulo"], [], [], [], cab, *linhas]


def test_caso_real_18dez_arredonda_pra_cima():
    # L40 da Cotação em 18/12/2026: (4616,45 + 230,8225 + 18,4658) × 1,15 = 5595,599045
    out, _ = pisos(aba(["Presidência", "18/12/2026 14:00", LINK, "1", "", 5595.599045]))
    assert out == {"11000106003232026|1": 5595.60}


def test_coluna_achada_pelo_nome_mesmo_deslocada():
    cab = ["Ref. edital", "Nova", "Nova2", "Encerramento", "Link Portal", "Item", "P minimo de edital (15%)"]
    out, _ = pisos(aba(["x", "", "", "18/12/2026", LINK, "1", 100.0], cab=cab))
    assert out == {"11000106003232026|1": 100.0}


def test_data_serial_do_sheets_filtra():
    # 46374.5833 = 18/12/2026 14:00 no Sheets
    linhas = aba(["x", 46374.5833, LINK, "1", "", 10.0], ["y", 46375.0, LINK, "2", "", 20.0])
    out, _ = pisos(linhas, data="18/12/2026")
    assert out == {"11000106003232026|1": 10.0}


def test_pula_sem_link_sem_piso():
    out, pulos = pisos(aba(["x", "18/12", "", "1", "", 10.0], ["y", "18/12", LINK, "2", "", 0], ["z", "18/12", LINK, "3", "", ""]))
    assert out == {}
    assert len(pulos) == 3


def test_duplicado_usa_o_maior():
    out, pulos = pisos(aba(["x", "18/12", LINK, "1", "", 10.0], ["x", "18/12", LINK, "1", "", 12.0]))
    assert out == {"11000106003232026|1": 12.0}
    assert any("duplicado" in p for p in pulos)
