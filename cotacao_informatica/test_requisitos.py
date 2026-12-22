"""Testes da trava do ✅ (requisitos.py) — casos reais de 22/dez/2026."""
from requisitos import exigidos, faltando

TR_LAGOA = ("Nobreak online, dupla conversão; • Potência preliminar: 3 kVA por unidade; • Tensão de entrada e "
            "saída: compatível com a instalação de 220 V; • Forma de onda: senoidal pura; • Banco de baterias: "
            "externo, com capacidade para autonomia mínima de 24 horas; • Tecnologia preferencial: lítio-ferro-"
            "fosfato (LiFePO4), com sistema de gerenciamento BMS")
COLETEK = {"nome": "NOBREAK 3KVA UPS ONLINE 115V PSO-3K-E1S1 PRETO COLETEK 337120070100", "specs": {}, "texto": ""}


def test_lagoa_do_carro_nao_pode_ser_ok():
    f = faltando(TR_LAGOA, COLETEK, [])
    assert "tensão 220 V" in f and "autonomia ≥ 1440" in f
    assert "lítio/LiFePO4" in f and "banco de baterias externo" in f and "senoidal" in f


def test_produto_que_comprova_tudo_passa():
    tr = "Nobreak 1200 VA, bivolt automático, senoidal, autonomia mínima 10 min"
    prod = {"nome": "NOBREAK SENOIDAL 1200VA BIVOLT AUTONOMIA 15 MIN", "specs": {}, "texto": ""}
    assert faltando(tr, prod, []) == []


def test_potencia_menor_falta():
    tr = "Nobreak 1.400 VA"
    assert faltando(tr, {"nome": "NOBREAK 1200VA", "specs": {}, "texto": ""}, []) == ["potência (VA) ≥ 1400"]


def test_comprovacao_por_criterio_ok():
    tr = "Nobreak com autonomia mínima de 15 min"
    prod = {"nome": "NOBREAK 1200VA", "specs": {}, "texto": ""}
    assert faltando(tr, prod, ["autonomia: pede ≥ 15 min, produto 20 min"]) == []


def test_tensao_bivolt_no_tr_nao_exige():
    assert not any(n == "tensão" for n, _ in exigidos("entrada bivolt 110/220 V automática"))


def test_capacidade_e_tela():
    assert faltando("SSD 480 GB", {"nome": "SSD KINGSTON 240GB", "specs": {}, "texto": ""}, []) == ["capacidade ≥ 480"]
    assert faltando('Monitor 24"', {"nome": 'MONITOR 23.8" IPS', "specs": {}, "texto": ""}, []) == []
    assert faltando('Monitor 24"', {"nome": 'MONITOR 27" IPS', "specs": {}, "texto": ""}, []) == ["tela ≥ 24"]


def test_termo_ndi():
    assert "NDI" in faltando("Câmera com suporte nativo a NDI", {"nome": "WEBCAM FULL HD 1080P", "specs": {}, "texto": ""}, [])
