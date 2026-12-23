"""Testes de cadastro_compras.py — seleção e travas (sem portal, sem Google)."""
import datetime as dt

from cadastro_compras import item_repetido, parse_compra, por_compra, selecionar, texto_resumo, valor_reais

HOJE = dt.date(2026, 12, 23)
LINK = "https://cnetmobile.estaleiro.serpro.gov.br/comprasnet-web/public/compras/acompanhamento-compra?compra="
CAB = ["Ref. edital", "Encerramento", "Link PNCP", "Link Portal", "Item", "Preço referência do edital",
       "Mazer", "R$", "Link", "CR Energia", "R$", "Link", "Fornecedor Escolhido", "Status do processo"]


def _l(**m):
    base = {"Ref. edital": "ÓRGÃO", "Encerramento": "28/12/2026", "Link PNCP": "pncp/1", "Link Portal": LINK + "09002006002062026",
            "Item": "3", "Preço referência do edital": "R$ 1.520", "Mazer": "✅", "CR Energia": "⚠️",
            "Fornecedor Escolhido": "Mazer", "Status do processo": "Cotado"}
    base.update(m)
    return [base.get(c, "") if c not in ("R$", "Link") else "" for c in CAB]


def test_parse_compra():
    c = parse_compra(LINK + "53210105018202026")
    assert c["uasg"] == "532101" and c["pregao"] and c["busca"] == "018202026" and c["rotulo"] == "1820/2026"
    d = parse_compra(LINK + "09002006002062026")
    assert d["uasg"] == "090020" and not d["pregao"] and d["rotulo"] == "206/2026"
    assert parse_compra("https://compras.barueri.sp.gov.br/Default.aspx") is None
    assert parse_compra("") is None


def test_valor_reais():
    assert valor_reais("R$ 1.520") == 1520 and valor_reais("1.520,50") == 1520.5 and valor_reais("519") == 519
    assert valor_reais("R$ 0") is None and valor_reais("") is None and valor_reais("abc") is None
    assert valor_reais("349.9") == 349.9


def test_seleciona_item_pronto():
    prontos, barrados = selecionar(CAB, [_l()], 6, HOJE)
    assert barrados == [] and len(prontos) == 1
    p = prontos[0]
    assert p["linha"] == 6 and p["item"] == 3 and p["valor"] == 1520 and p["marca"] == p["modelo"] == "Conforme TR"


def test_so_status_cotado():
    prontos, barrados = selecionar(CAB, [_l(**{"Status do processo": "Cadastrado"}), _l(**{"Status do processo": "N - Preço"})],
                                   6, HOJE)
    assert prontos == [] and barrados == []


def test_travas():
    casos = {
        "Link Portal": ("https://compras.barueri.sp.gov.br/Default.aspx", "Link Portal"),
        "Item": ("", "nº do item"),
        "Preço referência do edital": ("R$ 0", "preço de referência"),
        "Fornecedor Escolhido": ("", "sem Fornecedor Escolhido"),
        "Encerramento": ("22/12/2026", "encerramento"),
    }
    for col, (val, motivo) in casos.items():
        prontos, barrados = selecionar(CAB, [_l(**{col: val})], 6, HOJE)
        assert prontos == [] and motivo in barrados[0][1], (col, barrados)


def test_so_sobe_com_ok_do_escolhido():
    # caso Lagoa do Carro (22/dez/2026): fornecedor sem ✅ nunca vai ao portal
    prontos, barrados = selecionar(CAB, [_l(**{"Fornecedor Escolhido": "CR Energia"})], 6, HOJE)
    assert prontos == [] and "só sobe com ✅" in barrados[0][1]
    prontos, barrados = selecionar(CAB, [_l(**{"Fornecedor Escolhido": "Fornecedor X"})], 6, HOJE)
    assert prontos == [] and "sem bloco" in barrados[0][1]


def test_edital_em_lote_nao_sobe():
    prontos, barrados = selecionar(CAB, [_l()], 6, HOJE, lotes={"pncp/1"})
    assert prontos == [] and "lote" in barrados[0][1]


def test_encerramento_hoje_sobe():
    prontos, _ = selecionar(CAB, [_l(Encerramento="23/12/2026")], 6, HOJE)
    assert len(prontos) == 1


def test_agrupa_por_compra_e_item_repetido():
    a = _l(Item="2")
    b = _l(Item="1")
    c = _l(**{"Link Portal": LINK + "53210105018202026", "Item": "1"})
    prontos, _ = selecionar(CAB, [a, b, c], 6, HOJE)
    g = por_compra(prontos)
    assert list(g) == ["09002006002062026", "53210105018202026"]
    assert [p["item"] for p in g["09002006002062026"]] == [1, 2]
    rep, _ = selecionar(CAB, [a, _l(Item="2")], 6, HOJE)
    assert item_repetido(rep) == [(6, "item repetido na Cotação (mesma compra) — conferir"),
                                  (7, "item repetido na Cotação (mesma compra) — conferir")]


def test_texto_resumo():
    t = texto_resumo(dt.datetime(2026, 12, 23, 14, 5), [1, 2], [(6, "x")], [(9, "captcha")])
    assert t == "cadastro 23/12 14:05 · ✅ 2 cadastrado(s) · ⏭ 1 barrado(s) (ver nota) · ⚠️ 1 erro(s): L9 captcha"
