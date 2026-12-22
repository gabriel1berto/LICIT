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


def test_texto_final_lista_atualizados_e_problemas():
    import datetime as dt
    from lote_precos import texto_final
    t = texto_final(dt.datetime(2026, 12, 22, 6, 31), ["Mazer ✅ 452 c/ preço", "Hayamax ⚠️ login expirou"])
    assert t.startswith("preços de 22/12 06:31 · ✅ atualizados: Mazer (452 c/ preço)")
    assert "⚠️ com problema: Hayamax — login expirou" in t and "--login" in t
    assert "nenhum" in texto_final(dt.datetime(2026, 12, 22), ["Mazer ❌ erro (ver lote_precos.txt)"])
