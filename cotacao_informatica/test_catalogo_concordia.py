"""Testes de catalogo_concordia.ler_card (puro)."""
from catalogo_concordia import ler_card


def test_card_preco_a_vista():
    t = ("-25% Off Nobreak Nhs Mini 4 600VA De: R$ 799,00 Por:R$ 539,10 à vista no boleto ou Pix "
         "R$ 569,04 em 3x de R$ 189,68 Sem juros")
    p = ler_card(t, "Nobreak Nhs Mini 4 600VA", "https://x/nobreak")
    assert p["preco"] == 539.10 and p["categoria"] == "Nobreak"


def test_card_indisponivel():
    assert ler_card("Monitor X Indisponível De: R$ 900,00", "Monitor X 24", "l")["preco"] is None


def test_card_acessorio_sem_categoria():
    assert ler_card("Bateria Para Nobreak 12V 9Ah Por:R$ 99,00", "Bateria Para Nobreak 12V 9Ah", "l")["categoria"] is None
