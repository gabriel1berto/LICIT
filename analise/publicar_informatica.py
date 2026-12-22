#!/usr/bin/env python3
"""
publicar_informatica.py — Publica o recorte do Coletor na aba "Editais" da planilha de
cotação de informática (spec docs/specs/2026-12-16-coletor-informatica-design.md §4.1).

Regras de escrita (spec §2.1): linha achada só pelo ID (coluna "ID"), coluna achada só
pelo nome do cabeçalho (linha 2), edital novo entra depois da última linha, existente só
tem as colunas do robô atualizadas, nada é apagado. "Obs", "▶ Ler TR" e "▶ Cotar" são do usuário: o
robô nunca escreve nelas.

Uso:
    python publicar_informatica.py            # publica (precisa DATABASE_URL, PLANILHA_COLETOR_ID
                                              #  e GOOGLE_SA_JSON ou GOOGLE_SA_FILE)
    python publicar_informatica.py --simular  # só lê e mostra contagens (editais, novos, células); não escreve
"""

import re

ABA = "Editais"
LINHA_CABECALHO = 2          # linha 1 = regras, linha 2 = cabeçalho, dados da linha 3
PRIMEIRA_LINHA_DADOS = 3

LINHA1 = ("REGRAS DA LISTA: PNCP, proposta aberta · Dispensa + Pregão eletrônico · Só não-SRP · "
          "Item de: SSD, RAM, Teclado/Mouse, Headset, Webcam, Nobreak, Monitor, Pen drive · "
          "Portal e CAPAG só informam")

CABECALHO = ("ID", "Edital", "CNPJ", "UASG", "Encerra", "Modalidade", "Modo de disputa",
             "Portal", "Esfera / CAPAG", "ME/EPP", "Itens de interesse", "Valor ref.",
             "Julgamento item/lote", "Entrega · Pagamento", "Habilitação",
             "Tipo de precificação", "Obs", "▶ Ler TR", "▶ Cotar")
COLS_ROBO = CABECALHO[:16]
COLS_USUARIO = ("Obs", "▶ Ler TR", "▶ Cotar")   # coluna Decisão removida pelo usuário em 22/dez/2026
# Leitura do TR que não terminou em "lido" (leitor_tr.py): aviso na coluna Habilitação (spec §5.1).
AVISO_TR = {
    "ilegível": "⚠️ TR ilegível — conferir",
    "sem TR": "⚠️ sem TR no PNCP — pedir ao órgão",
    "rejeitado": "⚠️ leitura rejeitada — conferir",
}

_RE_NUMERO = re.compile(r"n[º°o]\s*(\S+)", re.IGNORECASE)
_RE_HYPERLINK = re.compile(r'^=\s*H[YI]PERLINK\(\s*"(.*)"\s*[;,]\s*"(.*)"\s*\)\s*$',
                           re.IGNORECASE | re.DOTALL)


def _txt(v) -> str:
    return "" if v is None else str(v)


def _norm_cel(v) -> str:
    """Célula da planilha como texto limpo (a API pode devolver número onde o usuário digitou número)."""
    return "" if v is None else str(v).strip()


def posicoes(cabecalho: list) -> dict[str, int]:
    """Nome da coluna (normalizado) -> posição 0-based; em nome repetido vale a primeira."""
    pos: dict[str, int] = {}
    for i, c in enumerate(cabecalho):
        nome = _norm_cel(c)
        if nome and nome not in pos:
            pos[nome] = i
    return pos


def _canon_hyperlink(s) -> tuple[str, str] | None:
    """(url, rótulo) de uma fórmula =HYPERLINK("url";"rótulo") — aceita ';' ou ',', espaços e caixa
    qualquer; aspas dobradas viram aspas. None se não for HYPERLINK."""
    m = _RE_HYPERLINK.match(str(s))
    if not m:
        return None
    return m.group(1).replace('""', '"'), m.group(2).replace('""', '"')


def _modalidade_curta(modalidade: str | None) -> str:
    m = (modalidade or "").lower()
    if m.startswith("dispensa"):
        return "Dispensa"
    if m.startswith("preg"):
        return "Pregão"
    return modalidade or ""


def _encerra(fim: str | None) -> str:
    # "2026-12-17T08:00" -> "17/12 08:00"
    if not fim or len(fim) < 16:
        return _txt(fim)
    return f"{fim[8:10]}/{fim[5:7]} {fim[11:16]}"


def _qtd(q) -> str:
    if q is None:
        return "?"
    q = float(q)
    return str(int(q)) if q.is_integer() else str(q).replace(".", ",")


def _valor_ref(itens: list[dict]):
    total, tem_valor, sigiloso, faltou = 0.0, False, False, False
    for x in itens:
        if x.get("orcamento_sigiloso"):
            sigiloso = True
        q, vu = x.get("quantidade"), x.get("valor_unitario_estimado")
        if q is not None and vu is not None:
            total += float(q) * float(vu)
            tem_valor = True
        elif not x.get("orcamento_sigiloso"):
            faltou = True
    if tem_valor:
        # Total parcial (algum item sem qtde ou valor): "≥ X" pra não passar por total completo.
        return f"≥ {total:.2f}" if faltou else round(total, 2)
    return "sigiloso" if sigiloso else ""


def linha_edital(e: dict, itens: list[dict]) -> dict:
    """Linha da aba (só colunas do robô) a partir do edital e dos itens com categoria-foco."""
    m = _RE_NUMERO.search(e.get("titulo") or "")
    rotulo = (f"{e.get('orgao_nome') or ''} – {e.get('municipio_nome') or ''}/{e.get('uf') or ''} · "
              f"{_modalidade_curta(e.get('modalidade_licitacao_nome'))} {m.group(1) if m else ''}").strip()
    if e.get("cancelado"):
        rotulo = f"❌ cancelado · {rotulo}"
    def dig(v) -> str:
        return re.sub(r"\D", "", _txt(v))
    link = (f"https://pncp.gov.br/app/editais/{dig(e.get('orgao_cnpj'))}/{dig(e.get('ano'))}/"
            f"{dig(e.get('numero_sequencial'))}")
    edital = f'=HYPERLINK("{link}";"{rotulo.replace(chr(34), chr(34) * 2)}")'

    itens = sorted(itens, key=lambda x: x.get("numero_item") or 0)
    lido = e.get("tr_status") == "lido"
    flags = e.get("habilitacao_flags") or []
    julg = sorted({x["julgamento"] for x in itens if x.get("julgamento")})
    entrega_pag = " · ".join(v for v in (e.get("entrega"), e.get("pagamento")) if v)
    return {
        "ID": e["numero_controle_pncp"],
        "Edital": edital,
        "CNPJ": _txt(e.get("orgao_cnpj")),
        "UASG": _txt(e.get("uasg")),
        "Encerra": _encerra(e.get("data_fim_vigencia")),
        "Modalidade": _modalidade_curta(e.get("modalidade_licitacao_nome")),
        "Modo de disputa": _txt(e.get("modo_disputa")),
        "Portal": _txt(e.get("portal")),
        "Esfera / CAPAG": _txt(e.get("capag")),
        "ME/EPP": _txt(e.get("me_epp_resumo")),
        "Itens de interesse": "\n".join(
            f"it {x.get('numero_item')}: {x.get('categoria')} ({_qtd(x.get('quantidade'))}×)" for x in itens),
        "Valor ref.": _valor_ref(itens),
        "Julgamento item/lote": ", ".join(julg),
        "Entrega · Pagamento": entrega_pag,
        "Habilitação": (AVISO_TR[e["tr_status"]] if e.get("tr_status") in AVISO_TR
                        else "\n".join(["⚠️"] + flags) if e.get("tr_status") == "incompleto"
                        else "\n".join(flags) if flags else ("—" if lido else "")),
        "Tipo de precificação": "Modelo de proposta" if e.get("modelo_proposta") else "",
    }


# ---- Plano de escrita (puro) ----

class CabecalhoInvalido(Exception):
    """Aba fora do padrão: falta ou repete coluna do robô, ou ID repetido — não escreve nada."""


def _letra(idx0: int) -> str:
    s, n = "", idx0 + 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _igual(atual: str, novo) -> bool:
    ca, cn = _canon_hyperlink(atual), _canon_hyperlink(novo)
    if ca is not None and cn is not None:
        return ca == cn
    if isinstance(novo, (int, float)):
        try:
            return float(str(atual).replace(",", ".")) == float(novo)
        except ValueError:
            return False
    return str(atual) == str(novo)


def plano_escrita(cabecalho: list[str], dados: list[list[str]], linhas: list[dict]) -> list[dict]:
    """Células a escrever. Linha pelo ID, coluna pelo cabeçalho, só colunas do robô, só o que mudou.

    Cada entrada traz "entrada": USER_ENTERED só para a coluna Edital (fórmula HYPERLINK);
    todas as outras são RAW, pra Sheets não converter CNPJ/datas.
    """
    pos = posicoes(cabecalho)
    nomes = [n for n in (_norm_cel(c) for c in cabecalho) if n]
    faltando = [c for c in COLS_ROBO if c not in nomes]
    if faltando:
        raise CabecalhoInvalido(f"aba {ABA} sem coluna(s) do robô: {faltando}")
    repetidos = [c for c in COLS_ROBO if nomes.count(c) > 1]
    if repetidos:
        raise CabecalhoInvalido(f"aba {ABA} com coluna(s) do robô repetida(s): {repetidos}")
    i_id = pos["ID"]
    linha_do_id: dict[str, int] = {}
    ultima_ocupada = LINHA_CABECALHO
    for k, row in enumerate(dados):
        n = PRIMEIRA_LINHA_DADOS + k
        if any(_norm_cel(v) for v in row):
            ultima_ocupada = n
        id_ = _norm_cel(row[i_id]) if i_id < len(row) else ""
        if id_:
            if id_ in linha_do_id:
                raise CabecalhoInvalido(f"ID repetido na aba {ABA}: {id_} (linhas {linha_do_id[id_]} e {n})")
            linha_do_id[id_] = n

    # Mesmo ID duas vezes na lista do robô: vale a última ocorrência.
    unicas = list({l["ID"]: l for l in linhas}.values())

    plano, proxima = [], ultima_ocupada + 1
    for l in unicas:
        n = linha_do_id.get(l["ID"])
        atual = dados[n - PRIMEIRA_LINHA_DADOS] if n else []
        if not n:
            n, proxima = proxima, proxima + 1
        for col in COLS_ROBO:
            j = pos[col]
            velho = atual[j] if j < len(atual) else ""
            if atual and _igual(velho, l[col]):
                continue
            # Sobrescrever célula de coluna do robô editada pelo usuário (mesmo com "") é intencional: essas colunas são do robô.
            plano.append({
                "range": f"{ABA}!{_letra(j)}{n}",
                "values": [[l[col]]],
                "entrada": "USER_ENTERED" if col == "Edital" else "RAW",
            })
    return plano


# ---- Banco ----

def sql_recorte() -> str:
    """Editais do recorte (linha 1) + os já publicados (pra atualizar cancelamento etc.)."""
    return """
        SELECT e.* FROM informatica.editais e
        WHERE (
            e.data_fim_vigencia > to_char(now() AT TIME ZONE 'America/Sao_Paulo', 'YYYY-MM-DD"T"HH24:MI')
            AND COALESCE(e.cancelado, FALSE) = FALSE
            AND COALESCE(e.srp, FALSE) = FALSE
            AND (e.modalidade_licitacao_nome ILIKE 'Dispensa%%' OR e.modalidade_licitacao_nome ILIKE 'Preg%%Eletr%%')
            AND EXISTS (SELECT 1 FROM informatica.itens i
                        WHERE i.numero_controle_pncp = e.numero_controle_pncp AND i.categoria IS NOT NULL)
        ) OR e.numero_controle_pncp = ANY(%(ids)s)
        ORDER BY e.data_fim_vigencia, e.numero_controle_pncp
    """


def carregar_recorte(cur, ids_publicados: list[str]) -> list[dict]:
    cur.execute(sql_recorte(), {"ids": ids_publicados})
    cols = [d[0] for d in cur.description]
    editais = [dict(zip(cols, r)) for r in cur.fetchall()]
    if not editais:
        return []
    cur.execute("""
        SELECT numero_controle_pncp, numero_item, categoria, quantidade, valor_unitario_estimado,
               orcamento_sigiloso, julgamento
        FROM informatica.itens WHERE categoria IS NOT NULL AND numero_controle_pncp = ANY(%(ids)s)
    """, {"ids": [e["numero_controle_pncp"] for e in editais]})
    cols = [d[0] for d in cur.description]
    por_edital: dict[str, list[dict]] = {}
    for r in cur.fetchall():
        x = dict(zip(cols, r))
        por_edital.setdefault(x["numero_controle_pncp"], []).append(x)
    return [linha_edital(e, por_edital.get(e["numero_controle_pncp"], [])) for e in editais]


# ---- Google Sheets (conta de serviço) ----

def abrir_planilha():
    import json
    import os

    import gspread
    if os.environ.get("GOOGLE_SA_JSON"):
        gc = gspread.service_account_from_dict(json.loads(os.environ["GOOGLE_SA_JSON"]),
                                               http_client=gspread.BackOffHTTPClient)
    else:
        gc = gspread.service_account(filename=os.environ["GOOGLE_SA_FILE"], http_client=gspread.BackOffHTTPClient)
    return gc.open_by_key(os.environ["PLANILHA_COLETOR_ID"])


def garantir_aba(sh):
    """Cria a aba Editais (linha 1, cabeçalho, congelar, caixinha ▶ Ler TR, lista ▶ Cotar, proteção com aviso)
    só se ela não existir. Aba existente não é reformatada (usuário pode ter mexido)."""
    import gspread
    try:
        return sh.worksheet(ABA)
    except gspread.WorksheetNotFound:
        pass
    ws = sh.add_worksheet(title=ABA, rows=1000, cols=len(CABECALHO))
    ws.update(range_name="A1", values=[[LINHA1]])
    ws.update(range_name=f"A{LINHA_CABECALHO}", values=[list(CABECALHO)])
    sid = ws.id
    i_cot = CABECALHO.index("▶ Cotar")
    i_ler = CABECALHO.index("▶ Ler TR")
    sh.batch_update({"requests": [
        {"updateSheetProperties": {"properties": {"sheetId": sid, "gridProperties": {"frozenRowCount": 2}},
                                   "fields": "gridProperties.frozenRowCount"}},
        {"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 1, "endRowIndex": 2},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                        "fields": "userEnteredFormat.textFormat.bold"}},
        {"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 2},
                        "cell": {"userEnteredFormat": {"wrapStrategy": "WRAP", "verticalAlignment": "TOP"}},
                        "fields": "userEnteredFormat.wrapStrategy,userEnteredFormat.verticalAlignment"}},
        *[{"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 2,
                                    "startColumnIndex": CABECALHO.index(c),
                                    "endColumnIndex": CABECALHO.index(c) + 1},
                          "cell": {"userEnteredFormat": {"numberFormat": {"type": "TEXT"}}},
                          "fields": "userEnteredFormat.numberFormat"}}
          for c in ("CNPJ", "UASG", "Encerra")],
        {"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 2,
                                  "startColumnIndex": CABECALHO.index("Valor ref."),
                                  "endColumnIndex": CABECALHO.index("Valor ref.") + 1},
                        "cell": {"userEnteredFormat": {"numberFormat": {"type": "CURRENCY",
                                                                        "pattern": "R$ #,##0.00"}}},
                        "fields": "userEnteredFormat.numberFormat"}},
        {"setDataValidation": {"range": {"sheetId": sid, "startRowIndex": 2,
                                         "startColumnIndex": i_cot, "endColumnIndex": i_cot + 1},
                               "rule": {"condition": {"type": "ONE_OF_LIST",
                                                      "values": [{"userEnteredValue": "▶ Cotar"}]},
                                        "showCustomUi": True, "strict": False}}},
        {"setDataValidation": {"range": {"sheetId": sid, "startRowIndex": 2,
                                         "startColumnIndex": i_ler, "endColumnIndex": i_ler + 1},
                               "rule": {"condition": {"type": "BOOLEAN"}}}},
        {"addProtectedRange": {"protectedRange": {
            "range": {"sheetId": sid, "startColumnIndex": 0, "endColumnIndex": len(COLS_ROBO)},
            "description": "Colunas do robô (Coletor) — editar pode ser sobrescrito", "warningOnly": True}}},
    ]})
    return ws


def separar_por_entrada(plano: list[dict]) -> dict[str, list[dict]]:
    """Agrupa o plano por valueInputOption e remove a chave "entrada" (a API do Sheets rejeita campo extra)."""
    grupos: dict[str, list[dict]] = {}
    for e in plano:
        grupos.setdefault(e["entrada"], []).append({"range": e["range"], "values": e["values"]})
    return grupos


def ultima_linha_do_plano(plano: list[dict]) -> int:
    """Maior número de linha citado nos ranges do plano ("Editais!B1234" -> 1234); 0 se vazio."""
    return max((int(re.search(r"(\d+)$", e["range"]).group(1)) for e in plano), default=0)


def _carregar(ids: list[str]) -> list[dict]:
    import os

    import psycopg2
    con = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        return carregar_recorte(con.cursor(), ids)
    finally:
        con.close()


def publicar(simular: bool = False) -> dict:
    import gspread
    sh = abrir_planilha()
    if simular:
        # Somente leitura: não cria a aba nem formata nada.
        try:
            ws = sh.worksheet(ABA)
        except gspread.WorksheetNotFound:
            n = len(_carregar([]))
            print(f"publicar (simulação): aba {ABA} não existe — seria criada; "
                  f"{n} editais no recorte entrariam", flush=True)
            return {"novos": n, "celulas": 0}
    else:
        ws = garantir_aba(sh)
    todas = ws.get_all_values(value_render_option="FORMULA")
    cabecalho = todas[LINHA_CABECALHO - 1] if len(todas) >= LINHA_CABECALHO else []
    dados = todas[LINHA_CABECALHO:]
    i_id = posicoes(cabecalho).get("ID")
    ids = [_norm_cel(r[i_id]) for r in dados if i_id is not None and i_id < len(r) and _norm_cel(r[i_id])]

    linhas = _carregar(ids)

    plano = plano_escrita(cabecalho, dados, linhas)
    novos = len({l["ID"] for l in linhas} - set(ids))
    print(f"publicar: {len(linhas)} editais no recorte, {novos} novos, {len(plano)} células a escrever", flush=True)
    if plano and not simular:
        ultima = ultima_linha_do_plano(plano)
        if ultima > ws.row_count:
            ws.add_rows(ultima - ws.row_count + 100)
        for modo, data in separar_por_entrada(plano).items():
            ws.spreadsheet.values_batch_update({"valueInputOption": modo, "data": data})
    return {"novos": novos, "celulas": len(plano)}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--simular", action="store_true", help="só mostra o plano, não escreve")
    args = ap.parse_args()
    publicar(simular=args.simular)


if __name__ == "__main__":
    main()
