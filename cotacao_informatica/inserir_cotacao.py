#!/usr/bin/env python3
"""
inserir_cotacao.py — Leva um edital com TR lido (leitor_tr.py) pra planilha de cotação de informática:
1 linha por item de interesse na aba "Cotação" + 1 linha por item na aba de cada fornecedor com
catálogo (GET, TS Shara, Mazer, Hayamax), com o produto que atende e, havendo preço, SEMPRE o mais barato
entre os que atendem (casar.melhor / duas_etapas, CLAUDE.md §19 "busca em 2 etapas").

Disparo: caixinha "▶ Cotar nos fornecedores" da aba Editais (leitor_tr.py), só com tr_status = 'lido'.

Regras de escrita (mesmas do publicar_informatica):
- coluna achada pelo NOME do cabeçalho, nunca pela letra; linha nova só depois da última ocupada;
- edital que já tem linha na Cotação (mesmo Link PNCP + Item) não entra de novo; nada é apagado;
- na Cotação, as fórmulas da última linha (XLOOKUP dos fornecedores, COGS, margens…) são copiadas
  pra linha nova antes de escrever os dados — o resto da linha fica vazio pro usuário.
- abas GET / TS Shara / Mazer moram em planilhas próprias (compartilhadas com o vendedor) e chegam à
  Cotação por IMPORTRANGE: escreve na ÚLTIMA aba citada no IMPORTRANGE da aba "Cotação - <fornecedor>",
  pra linha voltar sozinha. Hayamax é aba da própria planilha. Colunas do vendedor nunca são escritas.
- a chave do XLOOKUP da Cotação é a especificação (col. "Especificação técnica…" = col. D da aba do
  fornecedor): o mesmo texto vai nos dois lugares.

Oderço, Multilaser, Coletek, Concórdia: sem catálogo/scraper — ficam como estão (manual).
"""

import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

# fornecedor -> (arquivo do catálogo, aba na planilha mestre)
FORNECEDORES = [("GET", "get", "Cotação - GET"), ("TS Shara", "tsshara", "Cotação - TS Shara"),
                ("Mazer", "mazer", "Cotação - Mazer"), ("Hayamax", "hayamax", "Cotação - Hayamax"),
                ("Oderço", "oderco", "Cotação - Oderço"), ("Concórdia", "concordia", "Cotação - Concórdia"),
                # 23/dez/2026: Whale e CR Energia (catálogo sem preço, cota com o vendedor) e JBR (preço varejo KaBuM)
                ("Whale", "whale", "Cotação - Whale"), ("CR Energia", "crenergia", "Cotação - CR Energia"),
                ("JBR", "jbr", "Cotação - JBR")]
# blocos da Cotação preenchidos por fórmula a partir da aba do fornecedor: nome = Flag (J), R$ = Preço (K), Link (I)
BLOCOS_ABA = ("Concórdia", "Whale", "CR Energia", "JBR")
ABA_COTACAO = "Cotação"
# categoria do radar (filtro_informatica) -> categoria dos catálogos/criterios
CAT_CATALOGO = {"SSD": "Armazenamento", "RAM": "Armazenamento", "Pen drive": "Armazenamento",
                "Headset": "Headset/Fone"}
SEM_PRECO = "sem preço no site — cotar com o vendedor"
# nome que a fórmula de COGS da Cotação reconhece na coluna "Fornecedor Escolhido"
NOME_ESCOLHIDO = {"GET": "Get", "TS Shara": "TS"}


# ---- Casamento (puro, sobre o catálogo local) ----

def categoria_catalogo(cat: str) -> str:
    return CAT_CATALOGO.get(cat, cat)


def casar_item(desc: str, categoria: str, catalogos: dict[str, list[dict]]) -> dict[str, dict]:
    """Por fornecedor: status (✅/⚠️/❌/—), produto, link, preço (ou None), o que conferir."""
    from casar import _preco, _so_duvida_leve, melhor
    from requisitos import faltando
    item = {"desc": desc, "categoria": categoria}
    out = {}
    for nome, cat in catalogos.items():
        esc, _ = melhor(item, cat)
        if esc is None:
            out[nome] = {"status": "—", "produto": "", "link": "", "preco": None, "nivel": 9,
                         "conferir": f"{nome} não tem essa linha"}
            continue
        nf, _, nd, p, c = esc
        status = "✅" if nf == 0 and nd == 0 and c.res else ("⚠️" if nf == 0 else "❌")
        duv = "; ".join(f"{k}: {d}" for s, k, d in c.res if s == "?")
        fal = "; ".join(f"{k}: {d}" for s, k, d in c.res if s == "FALHA")
        # TRAVA do ✅ (22/dez/2026): todo requisito mensurável/técnico do TR precisa de comprovação no produto
        falta = faltando(desc, p, [f"{k}: {d}" for s, k, d in c.res if s == "OK"]) if not nf else []
        conferir = " · ".join(x for x in (f"NÃO conferido no produto: {', '.join(falta)}" if falta else "",
                                          f"Confirmar: {duv}" if duv else "", f"NÃO atende: {fal}" if fal else "") if x)
        preco = _preco(p)
        # nível de desempate (casar.duas_etapas): 0 = ✅ ou só dúvida leve (cor, garantia…), 1 = ⚠️, 9 = ❌
        nivel = 9 if nf else (0 if c.res and _so_duvida_leve(c) and not falta else 1)
        if falta and status == "✅":
            status = "⚠️"
        out[nome] = {"status": status, "produto": p["nome"], "link": p["link"], "preco": preco, "nivel": nivel,
                     "conferir": conferir if preco else " · ".join(x for x in (conferir, SEM_PRECO) if x)}
    return out


def mais_barato(res: dict[str, dict], ref: float | None = None) -> str | None:
    """Fornecedor Escolhido automático: menor preço entre os que ATENDEM CONFIRMADO (✅ ou só dúvida leve: cor,
    garantia…) e não passam do preço de referência do edital (ref > 0). ⚠️ (critério não conferido — comum em
    fornecedor só com nome, sem ficha: Oderço/Concórdia/Hayamax) nunca é escolhido sozinho; fica como sugestão
    na aba do fornecedor (decisão do usuário 22/dez/2026, após teste: 600 VA escolhido p/ item de 100 kW).
    None = nenhum elegível, usuário decide."""
    ok = [(r["preco"], n) for n, r in res.items()
          if r["nivel"] == 0 and r["preco"] and not (ref and ref > 0 and r["preco"] > ref)]
    return min(ok)[1] if ok else None


# ---- Linhas (puro) ----

def _cnpj(c: str) -> str:
    d = re.sub(r"\D", "", c or "")
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else (c or "")


def _data(fim: str | None) -> str:
    # "2026-12-17T08:00" -> "17/12/2026 08:00"
    if not fim or len(fim) < 10:
        return fim or ""
    return f"{fim[8:10]}/{fim[5:7]}/{fim[:4]}" + (f" {fim[11:16]}" if len(fim) >= 16 else "")


def link_pncp(e: dict) -> str:
    dig = lambda v: re.sub(r"\D", "", str(v or ""))  # noqa: E731
    return (f"https://pncp.gov.br/app/editais/{dig(e['orgao_cnpj'])}/{dig(e['ano'])}/"
            f"{int(dig(e['numero_sequencial']) or 0)}")


def ref_edital(e: dict) -> str:
    return f"{e['orgao_nome']} - {e['uasg']}" if e.get("uasg") else e["orgao_nome"]


def linha_cotacao(e: dict, it: dict, escolhido: str | None) -> dict:
    """Valores da Cotação, por nome de coluna (prefixo — ver _achar)."""
    return {
        "Ref. edital": ref_edital(e), "CNPJ": _cnpj(e["orgao_cnpj"]), "Encerramento": _data(e["data_fim_vigencia"])[:10],
        "Link PNCP": link_pncp(e), "Link Portal": e.get("link_sistema_origem") or "",
        "Produto": categoria_catalogo(it["categoria"]), "Item": it["numero_item"],
        "Especificação técnica": it["spec_tr"],
        "Qtde": _num(it["quantidade"]), "Unid.": it.get("unidade_medida") or "",
        "Preço referência do edital": _num(it.get("valor_unitario_estimado")),
        "CEP de entrega": "CONFERIR",
        "Prazo de entrega exigido": e.get("entrega") or "", "Prazo previsto p/ pagamento": e.get("pagamento") or "",
        "Fornecedor Escolhido": NOME_ESCOLHIDO.get(escolhido, escolhido) if escolhido else "",
    }


def linha_fornecedor(e: dict, it: dict, r: dict) -> dict:
    sugestao = f"{r['produto']} - {r['link']}" if r["produto"] else ""
    return {
        "Ref. edital": ref_edital(e), "UASG": ref_edital(e), "CNPJ": _cnpj(e["orgao_cnpj"]),
        "Produto": categoria_catalogo(it["categoria"]), "Especificação técnica": it["spec_tr"],
        "Qtde": _num(it["quantidade"]), "Unid.": it.get("unidade_medida") or "",
        "Data do edital": _data(e["data_fim_vigencia"])[:10], "CEP de entrega": "CONFERIR",
        "Sugestão": sugestao, "Referência": sugestao, "Flag": r["status"],
        "Preço antigo": r["preco"] or "", "Preço Hayamax": r["preco"] or "", "Preço Oderço": r["preco"] or "",
        "Preço Concórdia": r["preco"] or "", "Preço Multilaser": r["preco"] or "", "Preço": r["preco"] or "",
        "O que": r["conferir"],
    }


def _num(v):
    if v is None or v == "":
        return ""
    f = float(v)
    return int(f) if f.is_integer() else f


def _achar(cabecalho: list[str], chave: str) -> int | None:
    """Coluna cujo cabeçalho começa com `chave` (1ª ocorrência). Coluna 'Flag' sem nome: a vazia logo
    depois da Sugestão (padrão das abas GET/TS/Mazer)."""
    for i, c in enumerate(cabecalho):
        if str(c).strip().startswith(chave):
            return i
    if chave == "Flag":
        j = next((i for i, c in enumerate(cabecalho) if str(c).strip().startswith(("Sugestão Autom", "Referência"))), None)
        if j is not None and j + 1 < len(cabecalho) and not str(cabecalho[j + 1]).strip():
            return j + 1
    return None


def montar_linha(cabecalho: list[str], valores: dict) -> dict[int, object]:
    """{índice de coluna: valor} — só chaves que acharam coluna; 'Preço' exato não pega 'Preço antigo'."""
    out = {}
    for chave, v in valores.items():
        if chave == "Preço":
            i = next((k for k, c in enumerate(cabecalho) if str(c).strip() == "Preço"), None)
        else:
            i = _achar(cabecalho, chave)
        if i is not None and i not in out:
            out[i] = v
    return out


def linha_cabecalho(linhas: list[list], marcador: str = "CNPJ") -> int:
    """Índice 0-based da linha de cabeçalho (a 1ª, nas 10 primeiras, que tem a coluna `marcador`)."""
    for i, r in enumerate(linhas[:10]):
        if any(str(c).strip() == marcador for c in r):
            return i
    raise ValueError(f"cabeçalho com '{marcador}' não encontrado nas 10 primeiras linhas")


def ultima_ocupada(linhas: list[list]) -> int:
    """Índice 0-based da última linha com algo na coluna A (−1 se nenhuma)."""
    return max((i for i, r in enumerate(linhas) if r and str(r[0]).strip()), default=-1)


def ultima_aba_importrange(formula: str) -> tuple[str, str] | None:
    """('spreadsheet_id', 'aba') do ÚLTIMO IMPORTRANGE da fórmula (a semana mais nova)."""
    achados = re.findall(r'IMPORTRANGE\("[^"]*/d/([\w-]+)[^"]*";\s*"([^"!]+)!', formula or "")
    return achados[-1] if achados else None


def ja_na_cotacao(cabecalho: list, linhas: list[list], link: str) -> set[str]:
    """Itens (texto) desse edital que já têm linha na Cotação."""
    i_link, i_item = _achar(cabecalho, "Link PNCP"), _achar(cabecalho, "Item")
    if i_link is None or i_item is None:
        return set()
    return {str(r[i_item]).strip() for r in linhas
            if len(r) > max(i_link, i_item) and str(r[i_link]).strip().rstrip("/") == link}


# ---- Planilha ----

def _letra(i0: int) -> str:
    s, n = "", i0 + 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _escrever(ws, linha1: int, linhas_idx: list[dict[int, object]], como_data: set[int] = frozenset()) -> None:
    """Escreve {coluna: valor} a partir da linha `linha1` (1-based). RAW (texto fica texto: CNPJ, spec…),
    exceto as colunas `como_data`, USER_ENTERED pra virar data de verdade (formato da coluna)."""
    grupos: dict[str, list] = {}
    for k, vals in enumerate(linhas_idx):
        for i, v in vals.items():
            modo = "USER_ENTERED" if i in como_data else "RAW"
            grupos.setdefault(modo, []).append({"range": f"'{ws.title}'!{_letra(i)}{linha1 + k}", "values": [[v]]})
    for modo, data in grupos.items():
        ws.spreadsheet.values_batch_update({"valueInputOption": modo, "data": data})


def _garantir_linhas(ws, ate: int) -> None:
    if ate > ws.row_count:
        ws.add_rows(ate - ws.row_count + 50)


def _copiar_formato(ws, origem1: int, destino1: int, n: int) -> None:
    """Formatação + validações das 2 últimas linhas (origem1-1, origem1) repetidas nas n linhas novas: mantém o
    zebrado, formato de data/moeda e listas da linha digitada (o Sheets repete a origem até encher o destino)."""
    a = max(origem1 - 2, 0)
    reqs = [{"copyPaste": {
        "source": {"sheetId": ws.id, "startRowIndex": a, "endRowIndex": origem1},
        "destination": {"sheetId": ws.id, "startRowIndex": destino1 - 1, "endRowIndex": destino1 - 1 + n},
        "pasteType": tipo}} for tipo in ("PASTE_FORMAT", "PASTE_DATA_VALIDATION")]
    ws.spreadsheet.batch_update({"requests": reqs})


def _copiar_formulas(ws, origem1: int, destino1: int, n: int, template: list) -> None:
    """Copia (PASTE_FORMULA) as colunas que têm fórmula na linha `origem1` pras n linhas a partir de
    `destino1` — referências relativas (DG6 -> DG7…) ajustam sozinhas, como no arrastar do Sheets."""
    runs, ini = [], None
    for i, c in enumerate(template + [""]):
        f = str(c).startswith("=")
        if f and ini is None:
            ini = i
        if not f and ini is not None:
            runs.append((ini, i))
            ini = None
    reqs = [{"copyPaste": {
        "source": {"sheetId": ws.id, "startRowIndex": origem1 - 1, "endRowIndex": origem1,
                   "startColumnIndex": a, "endColumnIndex": b},
        "destination": {"sheetId": ws.id, "startRowIndex": destino1 - 1, "endRowIndex": destino1 - 1 + n,
                        "startColumnIndex": a, "endColumnIndex": b},
        "pasteType": "PASTE_FORMULA"}} for a, b in runs]
    if reqs:
        ws.spreadsheet.batch_update({"requests": reqs})


def anexar(ws, valores: list[dict], marcador: str = "CNPJ", formulas: bool = False, todas: list | None = None) -> int:
    """Acrescenta linhas depois da última ocupada; devolve a 1ª linha escrita (1-based). `todas` = valores já
    lidos (FORMULA) da aba, pra não ler de novo (cota de leitura do Sheets: 60/min)."""
    todas = todas if todas is not None else ws.get_all_values(value_render_option="FORMULA")
    h = linha_cabecalho(todas, marcador)
    cab = todas[h]
    ult = max(ultima_ocupada(todas), h)
    ini = ult + 2
    _garantir_linhas(ws, ini + len(valores))
    if ult > h:
        _copiar_formato(ws, ult + 1, ini, len(valores))
        if formulas:
            _copiar_formulas(ws, ult + 1, ini, len(valores), todas[ult])
    datas = {i for i, c in enumerate(cab) if str(c).strip().startswith(("Encerramento", "Data do edital", "Link PNCP",
                                                                          "Link Portal"))}
    _escrever(ws, ini, [montar_linha(cab, v) for v in valores], datas)
    if formulas:   # Cotação: fórmulas fixas por cima das copiadas (USER_ENTERED, pra virar fórmula)
        _escrever(ws, ini, [formulas_fixas(cab, ini + k) for k in range(len(valores))],
                  set(range(len(cab))))
    ajustar_formato(ws, cab, ini, len(valores))
    return ini


FMT_DATA = {"type": "DATE", "pattern": "dd/mm/yyyy"}
FMT_MOEDA = {"type": "CURRENCY", "pattern": '"R$" #,##0'}

# Fórmulas que o robô escreve em toda linha nova da Cotação (não dependem da linha de cima, que pode não ter):
# bloco Concórdia (mesmo molde do Hayamax: flag J, preço K, sugestão I da aba do fornecedor) e COGS com Concórdia.
_LINK = ('=LET(x;IFERROR(XLOOKUP($I{n};\'{aba}\'!$D:$D;\'{aba}\'!$I:$I;"");"");u;IFERROR(REGEXEXTRACT(x;'
         '"https?://\\S+");"");IF(u="";x;HYPERLINK(u;TRIM(REGEXREPLACE(x;"\\s*-\\s*https?://\\S+";"")))))')


def col_alertas(cab: list) -> int | None:
    """Coluna dos alertas do TR na Cotação: a sem título logo após "Custo máx. de compra p/ margem 30%" (DZ) —
    a fórmula de "Dá pra ganhar?" (DW) marca ⛔ quando ela cita ⛔/atestado/amostra."""
    i = _achar(cab, "Custo máx. de compra")
    return i + 1 if i is not None and i + 1 < len(cab) and not str(cab[i + 1]).strip() else None


def texto_alertas(edital: dict, it: dict) -> str:
    flags = list(edital.get("habilitacao_flags") or [])
    julg = it.get("julgamento")
    return "; ".join(flags + ([f"julgamento: {julg}"] if julg else []))


def formulas_fixas(cab: list, n: int) -> dict[int, str]:
    """{coluna: fórmula} pra linha n (1-based) da Cotação. Colunas achadas pelo cabeçalho; R$/Link = as 2 seguintes."""
    nomes = [str(c).strip() for c in cab]
    out = {}
    for forn in BLOCOS_ABA:
        if forn in nomes:
            i = nomes.index(forn)
            aba = f"Cotação - {forn}"
            out[i] = f'=IFERROR(XLOOKUP($I{n};\'{aba}\'!$D:$D;\'{aba}\'!$J:$J;"");"")'
            out[i + 1] = f'=IFERROR(XLOOKUP($I{n};\'{aba}\'!$D:$D;\'{aba}\'!$K:$K;"");"")'
            out[i + 2] = _LINK.format(n=n, aba=aba)
    col = {nm: k for k, nm in reversed(list(enumerate(nomes)))}
    precos = {"Mazer": "Mazer", "Get": "GET", "TS": "TS", "Oderço": "Oderco", "Hayamax": "Hayamax / Hynix",
              "Multilaser": "Multilaser", "Coletek": "Coletek", "Concórdia": "Concórdia", "Whale": "Whale",
              "CR Energia": "CR Energia", "JBR": "JBR"}
    if "COGS UN (R$)" in col and "Fornecedor Escolhido" in col and all(v in col for v in precos.values()):
        dg = _letra(col["Fornecedor Escolhido"]) + str(n)
        f = '""'
        for nome, cab_forn in reversed(list(precos.items())):
            f = f'IF({dg}="{nome}";{_letra(col[cab_forn] + 1)}{n};{f})'   # R$ = coluna logo após o nome
        out[col["COGS UN (R$)"]] = f'=IF({dg}="";"";{f})'
    return out


def ajustar_formato(ws, cab: list, ini: int, n: int) -> None:
    """Depois de escrever as n linhas a partir de `ini` (1-based): fixa o que o Sheets muda sozinho ao gravar
    (data vira d/m/aaaa, URL vira link azul) e estende as formatações condicionais da aba até as linhas novas
    — sem isso a formatação deriva a cada rodada (achado 22/dez/2026)."""
    reqs = []
    for i, c in enumerate(cab):
        nome = str(c).strip()
        faixa = {"sheetId": ws.id, "startRowIndex": ini - 1, "endRowIndex": ini - 1 + n,
                 "startColumnIndex": i, "endColumnIndex": i + 1}
        if nome.startswith(("Encerramento", "Data do edital")):
            reqs.append({"repeatCell": {"range": faixa, "cell": {"userEnteredFormat": {"numberFormat": FMT_DATA}},
                                        "fields": "userEnteredFormat.numberFormat"}})
        elif nome == "R$":   # preço de cada fornecedor (a coluna da Concórdia nunca teve formato de moeda)
            reqs.append({"repeatCell": {"range": faixa, "cell": {"userEnteredFormat": {"numberFormat": FMT_MOEDA}},
                                        "fields": "userEnteredFormat.numberFormat"}})
    meta = ws.spreadsheet.fetch_sheet_metadata({"fields": "sheets(properties(sheetId),conditionalFormats)"})
    regras = next((x.get("conditionalFormats", []) for x in meta["sheets"] if x["properties"]["sheetId"] == ws.id), [])
    fim = ini - 1 + n
    for k, regra in enumerate(regras):
        faixas = regra.get("ranges", [])
        # regra que cobre a coluna "até a última linha antiga" (termina perto do bloco novo) cresce até o fim dele
        if faixas and all(f.get("endRowIndex", 0) >= ini - 30 for f in faixas) and any(f.get("endRowIndex", 0) < fim for f in faixas):
            for f in faixas:
                f["endRowIndex"] = max(f.get("endRowIndex", 0), fim)
            reqs.append({"updateConditionalFormatRule": {"index": k, "sheetId": ws.id, "rule": regra}})
    if reqs:
        ws.spreadsheet.batch_update({"requests": reqs})


def ja_no_fornecedor(linhas: list[list], cnpj: str, specs: set[str]) -> set[str]:
    """Especificações desse órgão que já estão na aba do fornecedor (chave = CNPJ + especificação)."""
    h = linha_cabecalho(linhas)
    i_cnpj, i_spec = _achar(linhas[h], "CNPJ"), _achar(linhas[h], "Especificação técnica")
    if i_cnpj is None or i_spec is None:
        return set()
    return {str(r[i_spec]).strip() for r in linhas[h + 1:]
            if len(r) > max(i_cnpj, i_spec) and str(r[i_cnpj]).strip() == cnpj and str(r[i_spec]).strip() in specs}


_DESTINOS: dict = {}


def _destino(sh, gc, nome: str, aba: str):
    """Aba onde escrever o fornecedor (cache por rodada). Aba espelho (IMPORTRANGE em A1, ex.: GET/TS/Mazer):
    escreve na última aba citada da planilha do vendedor; senão (Hayamax, Oderço…): na própria aba."""
    if (sh.id, nome) not in _DESTINOS:
        alvo = sh.worksheet(aba)
        a1 = alvo.acell("A1", value_render_option="FORMULA").value or ""
        if "IMPORTRANGE" in a1.upper():
            dest = ultima_aba_importrange(a1)
            alvo = gc.open_by_key(dest[0]).worksheet(dest[1]) if dest else None
        _DESTINOS[(sh.id, nome)] = alvo
    return _DESTINOS[(sh.id, nome)]


def _ref(it: dict) -> float | None:
    v = it.get("valor_unitario_estimado")
    return float(v) if v else None


def revisar_escolha(ws, todas: list, h: int, edital: dict, itens: list[dict], res: dict, log=print) -> None:
    """Linha já na Cotação: troca o Fornecedor Escolhido se houver ✅ elegível mais barato que o atual (atual sem
    preço/fora do casamento conta como mais caro). Nunca apaga escolha — sem elegível, fica como está."""
    cab = todas[h]
    i_link, i_item, i_esc = _achar(cab, "Link PNCP"), _achar(cab, "Item"), _achar(cab, "Fornecedor Escolhido")
    if None in (i_link, i_item, i_esc):
        return
    link = link_pncp(edital)
    inverso = {v: k for k, v in NOME_ESCOLHIDO.items()}
    dados = []
    for it in itens:
        novo = mais_barato(res[it["numero_item"]], _ref(it))
        if not novo:
            continue
        for k, r in enumerate(todas[h + 1:], h + 2):
            if len(r) > max(i_link, i_item, i_esc) and str(r[i_link]).strip().rstrip("/") == link \
                    and str(r[i_item]).strip() == str(it["numero_item"]):
                atual = inverso.get(str(r[i_esc]).strip(), str(r[i_esc]).strip())
                p_atual = (res[it["numero_item"]].get(atual) or {}).get("preco") \
                    if (res[it["numero_item"]].get(atual) or {}).get("nivel") == 0 else None
                if atual != novo and (p_atual is None or res[it["numero_item"]][novo]["preco"] < p_atual):
                    dados.append({"range": f"'{ws.title}'!{_letra(i_esc)}{k}",
                                  "values": [[NOME_ESCOLHIDO.get(novo, novo)]]})
                    log(f"revisão linha {k} it {it['numero_item']}: {atual or '(vazio)'} -> {novo} "
                        f"R$ {res[it['numero_item']][novo]['preco']}")
    if dados:
        ws.spreadsheet.values_batch_update({"valueInputOption": "RAW", "data": dados})


def inserir(sh, gc, edital: dict, itens: list[dict], catalogos: dict[str, list[dict]], log=print) -> dict[str, str]:
    """Insere o edital na Cotação e nas abas dos fornecedores; cada destino confere sozinho o que já tem
    (falha no meio se completa na rodada seguinte, sem duplicar). Erro num fornecedor não para os outros.
    Devolve {fornecedor: erro} dos que falharam (vazio = tudo certo)."""
    erros: dict[str, str] = {}
    itens = [it for it in itens if it.get("spec_tr")]
    if not itens:
        log(f"cotar {edital['numero_controle_pncp']}: nenhum item com especificação do TR")
        return {"Cotação": "nenhum item com especificação do TR"}
    res = {it["numero_item"]: casar_item(it["spec_tr"], categoria_catalogo(it["categoria"]), catalogos)
           for it in itens}
    escritas, onde = 0, []
    ws = sh.worksheet(ABA_COTACAO)
    todas = ws.get_all_values()
    h = linha_cabecalho(todas)
    ja = ja_na_cotacao(todas[h], todas[h + 1:], link_pncp(edital))
    novos = [it for it in itens if str(it["numero_item"]) not in ja]
    revisar_escolha(ws, todas, h, edital, [it for it in itens if str(it["numero_item"]) in ja], res, log)
    if novos:
        linha1 = anexar(ws, [linha_cotacao(edital, it, mais_barato(res[it["numero_item"]], _ref(it))) for it in novos],
                        formulas=True)
        i_al = col_alertas(todas[h])
        if i_al is not None:
            _escrever(ws, linha1, [{i_al: texto_alertas(edital, it)} for it in novos])
        escritas += len(novos)
        onde.append(f"Cotação {len(novos)} (linha {linha1})")
    cnpj = _cnpj(edital["orgao_cnpj"])
    for nome, _, aba in FORNECEDORES:
        if nome not in catalogos:
            continue
        try:
            alvo = _destino(sh, gc, nome, aba)
            if alvo is None:
                erros[nome] = f"aba '{aba}' sem IMPORTRANGE"
                continue
            vals = alvo.get_all_values(value_render_option="FORMULA")
            tem = ja_no_fornecedor(vals, cnpj, {it["spec_tr"].strip() for it in itens})
            faltam = [it for it in itens if it["spec_tr"].strip() not in tem]
            if faltam:
                anexar(alvo, [linha_fornecedor(edital, it, res[it["numero_item"]][nome]) for it in faltam], todas=vals)
                escritas += len(faltam)
                onde.append(f"{nome} {len(faltam)}")
        except Exception as ex:
            erros[nome] = f"{type(ex).__name__}: {str(ex)[:120]}"
            log(f"cotar {edital['numero_controle_pncp']}: {nome} falhou — {erros[nome]}")
    if escritas:
        log(f"cotar {edital['numero_controle_pncp']}: " + ", ".join(onde) + "; mais barato: "
            + ", ".join(f"it {it['numero_item']}: {mais_barato(res[it['numero_item']], _ref(it)) or '— você decide'}"
                        for it in itens))
    return erros


def data_preco(catalogo: list[dict]) -> str | None:
    """Data do preço mais recente do catálogo (preco_data 'AAAA-MM-DD…'); None = catálogo sem preço."""
    datas = [str(p["preco_data"])[:10] for p in catalogo if p.get("preco_data")]
    return max(datas) if datas else None


def texto_u1(quando, cotados: list[str], aguardando: list[str], erros: dict[str, set], catalogos: dict, hoje: str) -> str:
    """Status da cotação pra célula U1 (puro): editais, fornecedores ok, com problema e a idade do preço."""
    probl = {n: "; ".join(sorted(e)) for n, e in erros.items() if e}
    for nome in catalogos:
        d = data_preco(catalogos[nome])
        if d and d < hoje:
            probl.setdefault(nome, f"preço de {d[8:10]}/{d[5:7]}")
    ok = [n for n in catalogos if n not in probl]
    sem_preco = [n for n in ok if not data_preco(catalogos[n])]
    txt = f"cotação {quando:%d/%m %H:%M} · {len(cotados)} edital(is) cotado(s)"
    if aguardando:
        txt += f" · {len(aguardando)} sem TR lido (marque ▶ Ler TR)"
    txt += " · ✅ " + ", ".join(n + (" (sem preço no site)" if n in sem_preco else "") for n in ok) if ok else " · ✅ nenhum"
    if probl:
        txt += " · ⚠️ " + "; ".join(f"{n}: {m}" for n, m in probl.items())
    return txt


def carregar_catalogos() -> dict[str, list[dict]]:
    """Catálogos locais por fornecedor; fornecedor ainda sem catálogo (arquivo inexistente) fica de fora."""
    from comum import DADOS, carregar
    return {nome: carregar(arq) for nome, arq, _ in FORNECEDORES
            if os.path.exists(os.path.join(DADOS, f"catalogo_{arq}.json"))}
