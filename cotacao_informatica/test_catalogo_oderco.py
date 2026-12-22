"""Testes de catalogo_oderco.ler_card (puro)."""
from catalogo_oderco import categoria, ler_card


def test_card_disponivel():
    t = ("-8,00% SKU: CP210586 NOBREAK SMS TECH 1200VA ENT BIVOLT / 115V 8 TOMADAS - 29304 SMS R$ 899,90 PR "
         "Valores com IPI + ST (Caso Houver) Item Caixa mãe (1 itens) Adicionar")
    p = ler_card(t, "https://x/cp210586.html")
    assert p["sku"] == "CP210586" and p["preco"] == 899.90 and p["estoque"] == "PR"
    assert p["nome"].startswith("NOBREAK SMS TECH 1200VA") and p["categoria"] == "Nobreak"


def test_card_indisponivel_sem_preco():
    p = ler_card("SKU: CP1 MOUSE USB X R$ 19,95 ES Valores com IPI Avise-me", "l")
    assert p["preco"] is None and p["categoria"] == "Teclado/Mouse"


def test_card_sem_login_ver_preco():
    p = ler_card("SKU: CP2 MONITOR 24 POL X Ver Preço", "l")
    assert p["preco"] is None and p["nome"] == "MONITOR 24 POL X"


def test_categoria_exclui_acessorio():
    assert categoria("SUPORTE MONITOR ARTICULADO") is None and categoria("SSD 480GB KINGSTON") == "Armazenamento"


def test_card_promocao_com_cronometro_tem_preco():
    t = ("-8,00% SKU: CP210586 NOBREAK SMS TECH 1200VA R$ 899,90 PR Valores com IPI + ST (Caso Houver) "
         "Item Caixa mãe (1 itens) 9 dias 8:20:15")
    assert ler_card(t, "l")["preco"] == 899.90


def test_kit_so_e_teclado_mouse_com_teclado_ou_mouse_no_nome():
    assert categoria("KIT 4 PANOS DE LIMPEZA TOALHAS MICROFIBRA") is None
    assert categoria("KIT TECLADO E MOUSE SEM FIO LOGITECH MK270") == "Teclado/Mouse"
