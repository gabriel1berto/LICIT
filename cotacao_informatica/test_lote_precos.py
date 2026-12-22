"""Testes de lote_precos.resumo (puro)."""
from lote_precos import LOTE, resumo

PAD = dict((n, p) for n, _, p in LOTE)


def test_resumo_ok():
    s = "catálogo atualizado: 1879 produtos, 452 com preço (resto esgotado)"
    assert resumo("Mazer", 0, s, PAD["Mazer"]) == "Mazer ✅ 452 c/ preço"
    s = "catálogo Hayamax: 208 produtos, 120 disponíveis c/ preço"
    assert resumo("Hayamax", 0, s, PAD["Hayamax"]) == "Hayamax ✅ 120 c/ preço"


def test_resumo_login_expirado():
    assert resumo("Mazer", 1, "Sessão Mazer expirada — rode: python precos_mazer.py --login", PAD["Mazer"]) \
        == "Mazer ⚠️ login expirou"
    assert resumo("Hayamax", 1, "Sem sessão Hayamax — rode: ...", PAD["Hayamax"]) == "Hayamax ⚠️ login expirou"


def test_resumo_erro():
    assert resumo("Mazer", 1, "Traceback ...", PAD["Mazer"]).startswith("Mazer ❌")
