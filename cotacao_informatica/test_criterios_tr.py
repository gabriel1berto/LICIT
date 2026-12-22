"""Regressão: veredito do comparador (spec do TR x ficha do produto) tem que bater com a
conferência manual de 23/nov/2026 (test_dados/casos_tr_23nov.json).

OK  -> ✅ (0 falha, 0 dúvida) · NAO -> ❌ (≥1 falha) · DUV -> ⚠️ (0 falha, ≥1 dúvida).
O erro que mais custa é cotar o que não atende: um caso NAO/DUV que sai OK reprova o teste.

Rodar: python -m pytest -p no:dash test_criterios_tr.py
"""
import json
import os

import pytest

from casar import categoria_efetiva
from criterios import comparar

AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS = json.load(open(os.path.join(AQUI, "test_dados", "casos_tr_23nov.json"), encoding="utf-8"))
PRODUTOS = json.load(open(os.path.join(AQUI, "test_dados", "produtos_23nov.json"), encoding="utf-8"))


def veredito(c) -> str:
    if c.n_falha:
        return "NAO"
    return "DUV" if c.n_duv or not c.res else "OK"


@pytest.mark.parametrize("forn,linha,sku,esperado,motivo", DADOS["casos"],
                         ids=[f"{c[0]}-L{c[1]}" for c in DADOS["casos"]])
def test_veredito_igual_conferencia_manual(forn, linha, sku, esperado, motivo):
    cat, tr = DADOS["tr"][linha]
    prod = PRODUTOS[forn][sku]
    cat = categoria_efetiva({"categoria": cat, "desc": tr})
    c = comparar(cat, tr, prod)
    obtido = veredito(c)
    assert obtido == esperado, f"{prod['nome'][:60]} | esperado {esperado} ({motivo}) | obtido {obtido}: {c.res}"


@pytest.mark.parametrize("tr,sem_tr", [
    ("", True),
    ("TR ilegível no PNCP (PDF escaneado, sem texto).", True),
    ("TR com texto corrompido no PDF (ilegível).", True),
    ("Par de caixas acústicas passivas de sobrepor, 2 vias. Detalhe técnico no Caderno de Especificações, que não está publicado no PNCP. 1 par.", True),
    ("Nobreak conforme CATMAT 395552 e requisitos complementares do TR (bivolt automático, saída 120/220 V). TR não detalha potência. 1 un.", False),
    ("SSD 240 GB interno, SATA III. 10 un.", False),
])
def test_red_flag_sem_tr(tr, sem_tr):
    from casar import TR_INVALIDO
    assert bool(TR_INVALIDO.search(tr)) is sem_tr


# Furos achados na 1ª rodada dos itens de 25/nov (produtos do catálogo, ficha resumida)
@pytest.mark.parametrize("cat,tr,prod,esperado", [
    ("Tablet", "Tablet mín. 11\" WUXGA, RAM mín. 6 GB, 4G/LTE com chip, bateria mín. 7.000 mAh.",
     {"nome": "TABLET LENOVO IDEA TAB PLUS 8GB 128GB 12.1", "specs": {"Tela": "12,1\"", "Memória": "8GB", "Conexão 4G": "Não", "Bateria": "10200mAh"}}, "NAO"),
    ("Notebook", "Notebook Intel Core i5, 8 GB RAM, SSD 256 GB, 15,6\" Full HD, Windows 11.",
     {"nome": "NOTEBOOK ACER A515 AMD RYZEN 5 5500U 8GB SSD 256GB 15,6 FHD WINDOWS 11", "specs": {"Processador": "AMD Ryzen 5 5500U"}}, "NAO"),
    ("Notebook", "Notebook Core i5-13420H ou superior, 16 GB DDR5, SSD NVMe 512 GB.",
     {"nome": "NOTEBOOK X AMD RYZEN 7 16GB SSD 512GB", "specs": {"Processador": "AMD Ryzen 7 7735HS"}}, "DUV"),
    ("Nobreak", "Nobreak senoidal pura, mín. 2.000 VA, mín. 8 tomadas, baterias seladas internas.",
     {"nome": "NOBREAK UPS GATE 2200VA BIV/BIV 2EXP24V SEM BATERIA", "specs": {"Forma de onda": "Senoidal pura", "Tomadas": "8 tomadas"}}, "NAO"),
])
def test_furos_rodada_25nov(cat, tr, prod, esperado):
    assert veredito(comparar(cat, tr, prod)) == esperado


@pytest.mark.parametrize("tr,garantia_prod,esperado", [
    ("Notebook acima de 14\". Garantia on-site acima de 36 meses.", "3 anos on-site", "NAO"),   # 36 não é "acima de 36"
    ("Notebook acima de 14\". Garantia on-site acima de 36 meses.", "48 meses on-site", "OK"),
    ("Notebook acima de 14\". Garantia on-site acima de 36 meses.", "1 ano", "NAO"),
])
def test_garantia_acima_de(tr, garantia_prod, esperado):
    prod = {"nome": "NOTEBOOK X 15,6\" WINDOWS 11", "specs": {"Garantia": garantia_prod}}
    assert veredito(comparar("Notebook", tr, prod)) == esperado
