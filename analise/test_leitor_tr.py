"""Testes de leitor_tr.py — funções puras (sem banco, sem Google, sem Claude)."""
import copy

import pytest

from leitor_tr import NAO_CONFIRMADO, Rejeitado, extrair_json, parse_id, pedidos_da_aba, validar

TEXTO = """=== TR.pdf ===
[TR.pdf p.3]
5.1 O prazo de entrega será de até 30 (trinta) dias corridos, contados do recebimento da
Ordem de Fornecimento, em remessa única.
[TR.pdf p.4]
8.2 O pagamento será efetuado em até 10 dias úteis após o atesto da nota fiscal.
9.1 A licitante deverá apresentar atestado de capacidade técnica compatível com o objeto.
ITEM 3 - NOBREAK 1200VA bivolt automático, 6 tomadas padrão NBR 14136, autonomia mínima 15 min.
O julgamento será por menor preço por item.
ANEXO II - MODELO DE PROPOSTA DE PREÇOS
"""

OK = {
    "entrega": {"valor": "até 30 dias corridos da Ordem de Fornecimento, remessa única",
                "trecho": "O prazo de entrega será de até 30 (trinta) dias corridos, contados do recebimento da Ordem",
                "fonte": "TR.pdf p.3"},
    "pagamento": {"valor": "até 10 dias úteis após o atesto da nota fiscal",
                  "trecho": "O pagamento será efetuado em até 10 dias úteis após o atesto", "fonte": "TR.pdf p.4"},
    "modelo_proposta": {"valor": True, "trecho": "ANEXO II - MODELO DE PROPOSTA DE PREÇOS", "fonte": "TR.pdf p.4"},
    "habilitacao_flags": [{"rotulo": "⛔ Atestado",
                           "trecho": "deverá apresentar atestado de capacidade técnica", "fonte": "TR.pdf p.4"}],
    "itens": [{"numero_item": 3, "julgamento": "item", "numero_lote": None,
               "trecho_julgamento": "O julgamento será por menor preço por item",
               "spec_tr": "NOBREAK 1200VA bivolt automático, 6 tomadas NBR 14136, autonomia mínima 15 min",
               "trecho_spec": "NOBREAK 1200VA bivolt automático, 6 tomadas padrão NBR 14136",
               "spec_fonte": "TR.pdf p.4 item 3"}],
}


def _r(**mud):
    r = copy.deepcopy(OK)
    for k, v in mud.items():
        r[k] = v
    return r


def test_valida_resposta_completa():
    d = validar(OK, TEXTO, [3])
    assert d["entrega"].startswith("até 30 dias")
    assert d["habilitacao_flags"] == ["⛔ Atestado"]
    assert d["modelo_proposta"] is True
    assert d["itens"][3]["julgamento"] == "item" and d["itens"][3]["spec_fonte"] == "TR.pdf p.4 item 3"
    assert d["avisos"] == []


def test_trecho_com_quebra_de_linha_diferente_passa():
    # "da\nOrdem" no texto, "da Ordem" no trecho: normalização ignora espaço/quebra
    assert validar(OK, TEXTO, [3])


def test_trecho_inventado_derruba_so_o_campo():
    r = _r(pagamento={"valor": "30 dias", "trecho": "o pagamento ocorrerá em 30 dias corridos", "fonte": "x"})
    d = validar(r, TEXTO, [3])
    assert d["pagamento"] == NAO_CONFIRMADO and "30 dias" not in d["pagamento"]
    assert d["entrega"].startswith("até 30 dias")          # o resto da leitura fica
    assert len(d["avisos"]) == 1 and "não existe" in d["avisos"][0]


def test_valor_sem_trecho_derruba_so_o_campo():
    r = _r(entrega={"valor": "30 dias", "trecho": None, "fonte": None})
    d = validar(r, TEXTO, [3])
    assert d["entrega"] == NAO_CONFIRMADO and "trecho ausente" in d["avisos"][0]


def test_modelo_proposta_sem_prova_fica_nulo():
    r = _r(modelo_proposta={"valor": True, "trecho": "Valor da Proposta: Validade Proposta: 90 dias", "fonte": "x"})
    d = validar(r, TEXTO, [3])
    assert d["modelo_proposta"] is None and d["avisos"]


def test_spec_sem_prova_fica_vazia():
    it = dict(OK["itens"][0], trecho_spec="NOBREAK 3000VA senoidal online dupla conversão")
    d = validar(_r(itens=[it]), TEXTO, [3])
    assert d["itens"][3]["spec_tr"] is None and d["itens"][3]["spec_fonte"] == "TR não informa" and d["avisos"]


def test_julgamento_item_sem_prova_vira_nulo_mas_lote_sem_prova_fica():
    it = dict(OK["itens"][0], trecho_julgamento="O julgamento será por menor preço global do lote")
    assert validar(_r(itens=[it]), TEXTO, [3])["itens"][3]["julgamento"] is None
    it = dict(it, julgamento="lote", numero_lote="1")
    d = validar(_r(itens=[it]), TEXTO, [3])
    assert d["itens"][3]["julgamento"] == "lote" and "⛔ Lote/global" in d["habilitacao_flags"]


def test_flag_sem_prova_fica_com_aviso():
    r = _r(habilitacao_flags=[{"rotulo": "⛔ Amostra", "trecho": "será exigida amostra de todos os itens",
                               "fonte": "x"}])
    d = validar(r, TEXTO, [3])
    assert "⛔ Amostra" in d["habilitacao_flags"] and "flag mantida" in d["avisos"][0]


def test_nulo_vira_tr_nao_informa():
    r = _r(entrega={"valor": None, "trecho": None, "fonte": None})
    assert validar(r, TEXTO, [3])["entrega"] == "TR não informa"


def test_rotulo_fora_da_lista_rejeita():
    r = _r(habilitacao_flags=[{"rotulo": "⛔ Balanço", "trecho": "deverá apresentar atestado de capacidade técnica",
                               "fonte": "x"}])
    with pytest.raises(Rejeitado, match="fora da lista"):
        validar(r, TEXTO, [3])


def test_campo_extra_e_ignorado():
    r = _r(observacao="algo")
    r["itens"][0]["fonte"] = "TR.pdf p.4"                 # caso 31846900000188-1-000019, 22/dez/2026
    d = validar(r, TEXTO, [3])
    assert "observacao" not in d and "fonte" not in d["itens"][3] and d["avisos"] == []


def test_campo_faltando_rejeita():
    r = _r()
    del r["itens"][0]["spec_fonte"]
    with pytest.raises(Rejeitado, match="faltam campos"):
        validar(r, TEXTO, [3])


def test_item_faltando_ou_sobrando_rejeita():
    with pytest.raises(Rejeitado, match="faltam"):
        validar(OK, TEXTO, [3, 4])
    with pytest.raises(Rejeitado, match="sobram"):
        validar(OK, TEXTO, [])


def test_spec_sem_fonte_rejeita():
    it = dict(OK["itens"][0], spec_fonte=None)
    with pytest.raises(Rejeitado, match="spec_fonte"):
        validar(_r(itens=[it]), TEXTO, [3])


def test_numero_lote_com_julgamento_item_vira_lote():
    # casos 47784477000179-1-000130 e 01594522000121-1-000035, 22/dez/2026: vale o mais restritivo
    it = dict(OK["itens"][0], numero_lote="1")
    d = validar(_r(itens=[it]), TEXTO, [3])
    assert d["itens"][3]["julgamento"] == "lote" and "⛔ Lote/global" in d["habilitacao_flags"]


def test_julgamento_nulo_nao_exige_trecho():
    it = dict(OK["itens"][0], julgamento=None, trecho_julgamento=None)
    assert validar(_r(itens=[it]), TEXTO, [3])["itens"][3]["julgamento"] is None


def test_modelo_proposta_nao_booleano_rejeita():
    r = _r(modelo_proposta={"valor": "sim", "trecho": None, "fonte": None})
    with pytest.raises(Rejeitado, match="true/false"):
        validar(r, TEXTO, [3])


def test_trecho_curto_demais_derruba_so_o_campo():
    r = _r(pagamento={"valor": "10 dias", "trecho": "10 dias", "fonte": "x"})
    d = validar(r, TEXTO, [3])
    assert d["pagamento"] == NAO_CONFIRMADO and "caracteres" in d["avisos"][0]


def test_extrair_json_com_cerca_e_texto():
    assert extrair_json('aqui:\n```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(Rejeitado):
        extrair_json("sem json")
    with pytest.raises(Rejeitado, match="inválido"):
        extrair_json("{a: 1}")


def test_parse_id():
    assert parse_id("16782211000163-1-000074/2026") == ("16782211000163", 2026, 74)
    with pytest.raises(ValueError):
        parse_id("lixo")


def test_pedidos_caixinha_pelo_nome_da_coluna():
    cab = ["ID", "Edital", "Obs", "▶ Ler TR"]
    dados = [["A", "", "", "TRUE"],
             ["B", "", "", "TRUE"],
             ["C", "", "", "FALSE"],
             ["", "", "", "TRUE"],      # sem ID: ignora
             ["A", "", "", "TRUE"],     # repetido: 1 vez só
             ["D"]]                     # linha curta
    assert pedidos_da_aba(cab, dados) == ["A", "B"]


def test_julgamento_por_lote_acrescenta_flag():
    it = dict(OK["itens"][0], julgamento="lote", numero_lote="2")
    assert validar(_r(itens=[it]), TEXTO, [3])["habilitacao_flags"] == ["⛔ Atestado", "⛔ Lote/global"]


from leitor_tr import prioridade, selecionar  # noqa: E402


def test_prioridade_por_nome():
    assert prioridade("TERMO DE REFERENCIA ATUALIZADO.pdf") == 0
    assert prioridade("ANEXOS_III_A_V__EDITAVEIS_.docx") == 1
    assert prioridade("AVISO_DE_DISPENSA_041.pdf") == 2
    assert prioridade("MINUTA - CONTRATO.pdf") == 3
    assert prioridade("Mapa_de_Riscos_Fase_50.pdf") == 9
    assert prioridade("qualquer.pdf") == 5


def test_selecionar_tudo_cabe():
    texto, nota = selecionar([("a.pdf", "x" * 10), ("b.pdf", "y" * 10)], [], limite=100)
    assert nota == "" and "x" * 10 in texto and "y" * 10 in texto


def test_selecionar_prioriza_tr_e_corta_paginas_irrelevantes():
    tr = "=== TR.pdf ===\n[TR.pdf p.1]\n" + "spec " * 10
    paginas = [f"[AVISO.pdf p.{k}]\n" + ("lista de jogos " * 20) for k in range(1, 30)]
    paginas[10] = "[AVISO.pdf p.11]\nO pagamento será em 30 dias " + "z" * 200
    paginas[20] = "[AVISO.pdf p.21]\nItem 5 MONITOR 24 polegadas " + "w" * 200
    aviso = "=== AVISO.pdf ===\n" + "\n".join(paginas)
    estudo = "=== ETP.pdf ===\n" + "e" * 500
    texto, nota = selecionar([("ETP.pdf", estudo), ("AVISO.pdf", aviso), ("TR.pdf", tr)], ["monitor"], limite=2000)
    assert texto.index("spec") < texto.index("[AVISO.pdf p.1]")         # TR primeiro
    assert "[AVISO.pdf p.11]" in texto and "[AVISO.pdf p.21]" in texto   # pagamento e item de interesse
    assert "[AVISO.pdf p.15]" not in texto                               # página sem termo-chave sai
    assert "e" * 500 not in texto                                        # ETP (prioridade 9) não coube
    assert "AVISO.pdf: 5 de 29 página(s)" in nota and "ETP.pdf: fora" in nota
    assert len(texto) <= 2000 + len(nota) + 10



def test_pedidos_cotar_ignora_decisao():
    cab = ["ID", "▶ Ler TR", "▶ Cotar nos fornecedores"]
    dados = [["A", "FALSE", "FALSE"], ["B", "TRUE", "TRUE"]]
    assert pedidos_da_aba(cab, dados, "▶ Cotar") == ["B"]
    assert pedidos_da_aba(["ID", "▶ Cotar"], [["C", "TRUE"]], "▶ Cotar") == ["C"]


def test_col_cotar_nao_pega_cotado():
    from leitor_tr import _col
    cab = ["ID", "▶ Ler TR", "▶ Cotar", "▶ Cotado"]
    assert _col(cab, "▶ Cotar") == 2 and _col(cab, "▶ Cotado") == 3
    assert _col(["ID", "▶ Cotado", "▶ Cotar nos fornecedores"], "▶ Cotar") == 2


from leitor_tr import AGUARDANDO, FILA, LENDO, ColunaCotar, estado_cotar  # noqa: E402


def test_estado_cotar():
    assert estado_cotar("▶ Cotar", "lido") == FILA
    assert estado_cotar("▶ Cotar", "pendente") == AGUARDANDO
    assert estado_cotar(LENDO, None) == AGUARDANDO
    assert estado_cotar("▶ Cotar", "incompleto") == "⚠️ erro: TR incompleto"


class _Sh:
    def __init__(self):
        self.escritas = []

    def values_batch_update(self, corpo):
        self.escritas += [(d["range"], d["values"][0][0]) for d in corpo["data"]]


def test_coluna_cotar_le_pedidos_e_escreve_pelo_id():
    todas = [["regras"], ["ID", "Obs", "▶ Ler TR", "▶ Cotar"],
             ["A", "", "FALSE", "▶ Cotar"], ["B", "", "FALSE", "✅ cotado 22/12"], ["C", "", "FALSE", "⏳ na fila"],
             ["D", "", "FALSE", ""]]
    sh = _Sh()
    col = ColunaCotar(sh, todas)
    assert col.ids() == ["A", "C"] and col.ids(FILA) == ["C"]
    col.escrever({"A": AGUARDANDO, "C": FILA, "B": "x"})       # C não mudou; B não está em andamento
    assert sh.escritas == [("Editais!D3", AGUARDANDO)]
    col.escrever({"C": "✅ cotado 22/12 13:00"})
    assert col.ids() == ["A"]                                    # concluído sai do acompanhamento


def test_escaneado():
    from leitor_tr import escaneado
    imagem = "=== TR.pdf ===\n[TR.pdf p.1]\n[TR.pdf p.2]\n12\n[TR.pdf p.3]"
    texto = "=== TR.pdf ===\n[TR.pdf p.1]\n" + "O prazo de entrega será de 30 dias corridos. " * 3
    assert escaneado(imagem) is True
    assert escaneado(texto) is False
    assert escaneado("=== x.docx ===\ntexto sem marcador") is False


def test_extrator_pymupdf_marca_paginas():
    import pymupdf
    from leitor_tr import _extrair_pdf_paginado
    doc = pymupdf.open()
    for t in ("Pagina um prazo de entrega 30 dias", "Pagina dois pagamento em 10 dias"):
        doc.new_page().insert_text((72, 72), t)
    ok, txt = _extrair_pdf_paginado("TR.pdf", doc.tobytes())
    assert ok and "[TR.pdf p.1]" in txt and "[TR.pdf p.2]" in txt and "pagamento em 10 dias" in txt


def test_lote_global_no_edital_nao_deixa_item_como_item():
    # caso Dispensa 490/2026 INPE (22/dez): flag ⛔ Lote/global + julgamento "item" -> robô cotou item de grupo
    r = _r(habilitacao_flags=[{"rotulo": "⛔ Lote/global", "trecho": "O julgamento será por menor preço por item",
                               "fonte": "TR.pdf p.4"}])
    assert validar(r, TEXTO, [3])["itens"][3]["julgamento"] == "lote"
