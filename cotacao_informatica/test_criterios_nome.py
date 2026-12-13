"""Regressão: produto sem ficha (só nome — Oderço/Multilaser) não pode passar como "atende"
quando o nome já mostra tensão ou subtipo incompatível (achado 13/dez/2026: busca por preço
escolhia nobreak 220V mono p/ item bivolt/115V e teclado numérico p/ item teclado comum).

Rodar: python -m pytest -p no:dash test_criterios_nome.py
"""
import pytest

from criterios import comparar


def falhas(cat, item, nome):
    c = comparar(cat, item, {"nome": nome, "specs": {}})
    return [k for s, k, _ in c.res if s == "FALHA"]


@pytest.mark.parametrize("item,nome", [
    # item bivolt/115V x produto 220V mono
    ("Nobreak 700VA/500W bivolt; saída 115V; line-interactive", "NOBREAK M1 720VA 220V - EN081"),
    ("Nobreak 1200VA bivolt 127/220V; todas tomadas NBR 14136", "Nobreak Multi 1440va 220v/220v M1 1440va - EN087"),
    # item bivolt x produto 127V/127V (entrada monovolt)
    ("Nobreak 1,2 kVA mín, 600 W real mín, entrada 115/127/220 V automática", "Nobreak Multi 1440 Va 127v/127v M1 1440va - EN086"),
    # item saída 115V x produto saída 220V
    ("Nobreak 700VA bivolt; saída 115V", "NOBREAK SMS 700VA BIVOLT / 220V 6 TOMADAS"),
])
def test_nobreak_tensao_pelo_nome_falha(item, nome):
    assert falhas("Nobreak", item, nome), f"devia falhar tensão: {nome}"


@pytest.mark.parametrize("item,nome", [
    ("Nobreak 700VA/500W bivolt; saída 115V; line-interactive", "NOBREAK SMS TECH 700VA ENT BIVOLT / 115V 6 TOMADAS - 29301"),
    ("Nobreak 1200VA bivolt; FP 0,7; senoidal pura", "NOBREAK SMS CLASS 1200VA BIVOLT / 115V 6 TOMADAS"),
    ("Nobreak 1200VA bivolt; 6 tomadas", "NOBREAK SMS LITE 1200VA BIVOLT / 115V 6 TOMADAS - 29205"),
])
def test_nobreak_tensao_pelo_nome_ok(item, nome):
    assert not any("tensão" in f for f in falhas("Nobreak", item, nome)), f"não devia falhar tensão: {nome}"


def test_teclado_numerico_nao_e_teclado_comum():
    assert falhas("Teclado/Mouse", "Teclado básico slim preto USB", "TECLADO NUMÉRICO USB DYNAMIC 20 TECLAS CABO 1.8M")


def test_teclado_numerico_quando_pedido():
    assert not falhas("Teclado/Mouse", "Teclado numérico USB", "TECLADO NUMÉRICO USB DYNAMIC 20 TECLAS CABO 1.8M")


def test_teclado_comum_continua_ok():
    assert not falhas("Teclado/Mouse", "Teclado básico slim preto USB", "TECLADO USB COMPACTO DYNAMIC ABNT2 CABO 1.8M PRETO")


def test_ram_servidor_nao_atende_item_desktop():
    item = "RAM DDR5 32GB (1x32) UDIMM 288 pinos; 5600 MT/s; desktop"
    assert falhas("Armazenamento", item, "MEMORIA 64GB DDR5 ECC 5600MHZ 1.1V KINGSTON - SERVIDOR - KSM56R46BD4-64HA")
    assert not falhas("Armazenamento", item, "MEMORIA 32GB DDR5 5600MHZ 1.1V ADATA - DESKTOP - AD5U560032G-S")


def test_ssd_sem_case_nao_atende_item_com_case():
    item = "SSD 1TB M.2 NVMe c/ case externo USB-A e USB-C; leitura até 2.400MB/s"
    assert falhas("Armazenamento", item, "SSD LEXAR 1TB NM610 M.2 2280 NVME PCIE GEN 3 X4 LEITURA 3300MB/S GRAVACAO 2600MB/S")


def test_spec_ram_ddr_curta_reconhecida_como_ram():
    # "RAM DDR4 8GB…" tem que passar pelas checagens de RAM (antes caía fora: DDR5/SODIMM passavam)
    assert falhas("Armazenamento", "RAM DDR4 8GB 3200MHz; U-DIMM desktop", "MEMORIA 8GB DDR5 4800MHZ NOTEBOOK SODIMM")
