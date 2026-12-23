"""Testes de inserir_cotacao.py — funções puras (sem Google)."""
from inserir_cotacao import (_achar, casar_item, ja_na_cotacao, linha_cabecalho, linha_cotacao, linha_fornecedor,
                             link_pncp, mais_barato, montar_linha, ultima_aba_importrange, ultima_ocupada)

E = {"numero_controle_pncp": "10763998000130-1-000188/2026", "orgao_nome": "IF X", "uasg": "158403",
     "orgao_cnpj": "10763998000130", "ano": "2026", "numero_sequencial": "188",
     "data_fim_vigencia": "2026-12-28T08:00", "link_sistema_origem": "https://cnetmobile/x",
     "entrega": "30 dias", "pagamento": "10 dias úteis"}
IT = {"numero_item": 3, "categoria": "Headset", "quantidade": 6.0, "unidade_medida": "Unidade",
      "valor_unitario_estimado": 120.5, "spec_tr": "Headset USB com microfone"}


def test_link_e_linha_cotacao():
    assert link_pncp(E) == "https://pncp.gov.br/app/editais/10763998000130/2026/188"
    l = linha_cotacao(E, IT, "TS Shara")
    assert l["Ref. edital"] == "IF X - 158403" and l["CNPJ"] == "10.763.998/0001-30"
    assert l["Encerramento"] == "28/12/2026" and l["Produto"] == "Headset/Fone" and l["CEP de entrega"] == "CONFERIR"
    assert l["Qtde"] == 6 and l["Item"] == 3 and l["Fornecedor Escolhido"] == "TS"
    assert l["Especificação técnica"] == "Headset USB com microfone"


def test_mais_barato_so_confirmado_e_dentro_da_referencia():
    res = {"Mazer": {"nivel": 1, "preco": 50.0}, "Hayamax": {"nivel": 9, "preco": 10.0},
           "GET": {"nivel": 0, "preco": None}, "TS Shara": {"nivel": 0, "preco": 40.0}, "Oderço": {"nivel": 0, "preco": 30.0}}
    assert mais_barato(res) == "Oderço"
    assert mais_barato(res, ref=35) == "Oderço" and mais_barato(res, ref=25) is None
    assert mais_barato({"Mazer": {"nivel": 1, "preco": 5.0}}) is None          # ⚠️ nunca é escolhido sozinho
    assert mais_barato({"GET": {"nivel": 0, "preco": None}}) is None


def test_mais_barato_atende_antes_de_confirmar():
    # caso real 22/12: kit teclado+mouse — Hayamax ⚠️ (só teclado) R$ 24,52 x Mazer ✅ R$ 26,10
    res = {"Hayamax": {"nivel": 1, "preco": 24.52}, "Mazer": {"nivel": 0, "preco": 26.10}}
    assert mais_barato(res) == "Mazer"


def test_achar_e_montar_linha_por_nome():
    cab = ["UASG", "CNPJ", "Produto", "Especificação técnica (descr)", "Qtde", "Unid.", "Data do edital",
           "CEP de entrega", "Sugestão Automatica", "", "Preço antigo", "Sugestão do Vendedor", "Preço atual", "",
           "O que o vendedor precisa conferir"]
    r = {"status": "⚠️", "produto": "Fone X", "link": "http://m/x", "preco": 49.9, "conferir": "Confirmar: cor"}
    m = montar_linha(cab, linha_fornecedor(E, IT, r))
    assert m[0] == "IF X - 158403" and m[3] == "Headset USB com microfone"
    assert m[8] == "Fone X - http://m/x" and m[9] == "⚠️" and m[10] == 49.9
    assert m[14] == "Confirmar: cor" and 11 not in m and 12 not in m   # colunas do vendedor intocadas


def test_preco_exato_nao_pega_preco_do_produto():
    cab = ["Ref. edital (órgão — UASG)", "CNPJ", "Sugestão Automatica", "", "Preço", "Preço do produto", "Preço Final"]
    m = montar_linha(cab, {"Preço": 10, "Preço antigo": 10})
    assert m == {4: 10}


def test_flag_coluna_nomeada():
    assert _achar(["Referência Hayamax (produto - link)", "Flag", "Preço Hayamax (R$)"], "Flag") == 1


def test_cabecalho_e_ultima_ocupada():
    linhas = [[""], ["DADOS"], ["Ref", "CNPJ"], ["a", "b"], ["c"], [""], []]
    assert linha_cabecalho(linhas) == 2 and ultima_ocupada(linhas) == 4


def test_ultima_aba_importrange():
    f = ('={IMPORTRANGE("https://docs.google.com/spreadsheets/d/AAA";"S1/26!A1:S653");'
         'IMPORTRANGE("https://docs.google.com/spreadsheets/d/AAA";"S4/DEZ!A1:S300")}')
    assert ultima_aba_importrange(f) == ("AAA", "S4/DEZ")
    assert ultima_aba_importrange("") is None


def test_ja_na_cotacao_pelo_link_e_item():
    cab = ["Ref. edital", "Link PNCP", "Item"]
    linhas = [["x", "https://pncp.gov.br/app/editais/10763998000130/2026/188", "3"],
              ["y", "https://pncp.gov.br/app/editais/999/2026/1", "3"]]
    assert ja_na_cotacao(cab, linhas, link_pncp(E)) == {"3"}


def test_casar_item_fornecedor_sem_linha_e_sem_preco():
    cat_ok = [{"categoria": "Headset/Fone", "nome": "Headset USB Y", "link": "l", "sku": "1", "specs": {},
               "texto": "headset usb com microfone"}]
    res = casar_item("Headset USB com microfone", "Headset/Fone", {"A": cat_ok, "B": []})
    assert res["B"]["status"] == "—"
    assert res["A"]["produto"] == "Headset USB Y" and res["A"]["preco"] is None
    assert "sem preço" in res["A"]["conferir"]


def test_ja_no_fornecedor_por_cnpj_e_spec():
    from inserir_cotacao import ja_no_fornecedor
    linhas = [["DADOS"], ["Ref. edital", "CNPJ", "Produto", "Especificação técnica (descr)"],
              ["x", "10.763.998/0001-30", "Mouse", "Mouse USB"], ["y", "99.999.999/0001-99", "Mouse", "Teclado"]]
    assert ja_no_fornecedor(linhas, "10.763.998/0001-30", {"Mouse USB", "Teclado"}) == {"Mouse USB"}


def test_texto_u1_lista_ok_problemas_e_preco_velho():
    import datetime as dt
    from inserir_cotacao import texto_u1
    cats = {"GET": [{"preco_data": None}], "Mazer": [{"preco_data": "2026-12-17T10:00"}],
            "Hayamax": [{"preco_data": "2026-12-22"}], "TS Shara": [{}]}
    t = texto_u1(dt.datetime(2026, 12, 22, 12, 10), ["A", "B"], ["C"], {"GET": set(), "TS Shara": {"APIError: 403"}},
                 cats, "2026-12-22")
    assert t.startswith("cotação 22/12 12:10 · 2 edital(is) cotado(s) · 1 sem TR lido")
    assert "✅ GET (sem preço no site), Hayamax" in t
    assert "⚠️ TS Shara: APIError: 403; Mazer: preço de 17/12" in t


def test_formulas_fixas_concordia_e_cogs():
    from inserir_cotacao import formulas_fixas
    cab = (["Ref. edital"] + [""] * 7 + ["Especificação técnica"] + [""] * 77
           + ["GET", "R$", "Link", "TS", "R$", "Link", "Mazer", "R$", "Link", "Oderco", "R$", "Link",
              "Hayamax / Hynix", "R$", "Link", "Multilaser", "R$", "Link", "Coletek", "R$", "Link",
              "Concórdia", "R$", "Link", "Whale", "R$", "Link", "CR Energia", "R$", "Link", "JBR", "R$", "Link",
              "Fornecedor Escolhido", "COGS UN (R$)"])
    f = formulas_fixas(cab, 600)
    i = cab.index("Concórdia")
    assert f[i] == "=IFERROR(XLOOKUP($I600;'Cotação - Concórdia'!$D:$D;'Cotação - Concórdia'!$J:$J;\"\");\"\")"
    assert "'Cotação - Concórdia'!$K:$K" in f[i + 1] and "HYPERLINK" in f[i + 2]
    for forn in ("Whale", "CR Energia", "JBR"):         # blocos novos (23/dez/2026), mesma regra da Concórdia
        j = cab.index(forn)
        assert f"'Cotação - {forn}'!$J:$J" in f[j] and f"'Cotação - {forn}'!$K:$K" in f[j + 1] and "HYPERLINK" in f[j + 2]
    cogs = f[cab.index("COGS UN (R$)")]
    assert cogs.startswith('=IF(DP600="";"";IF(DP600="Mazer";')
    assert 'IF(DP600="Concórdia";DE600;IF(DP600="Whale";DH600;IF(DP600="CR Energia";DK600;IF(DP600="JBR";DN600;""' \
        in cogs and 'IF(DP600="Get";CJ600' in cogs


def test_col_alertas_e_texto():
    from inserir_cotacao import col_alertas, texto_alertas
    cab = ["Dá pra ganhar?", "Preço médio vencedor", "Custo máx. de compra p/ margem 30%", "", "Status do processo"]
    assert col_alertas(cab) == 3
    assert texto_alertas({"habilitacao_flags": ["⛔ Lote/global", "⚠️ TR ≠ PNCP"]}, {"julgamento": "lote"}) == \
        "⛔ Lote/global; ⚠️ TR ≠ PNCP; julgamento: lote"
