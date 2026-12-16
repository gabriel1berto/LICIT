#!/usr/bin/env python3
"""
publicar_informatica.py — Publica o recorte do Coletor na aba "Editais" da planilha de
cotação de informática (spec docs/specs/2026-12-16-coletor-informatica-design.md §4.1).

Regras de escrita (spec §2.1): linha achada só pelo ID (coluna "ID"), coluna achada só
pelo nome do cabeçalho (linha 2), edital novo entra depois da última linha, existente só
tem as colunas do robô atualizadas, nada é apagado. "Decisão" e "Obs" são do usuário: o
robô nunca escreve nelas.

Uso:
    python publicar_informatica.py            # publica (precisa DATABASE_URL, PLANILHA_COLETOR_ID
                                              #  e GOOGLE_SA_JSON ou GOOGLE_SA_FILE)
    python publicar_informatica.py --simular  # só imprime o plano (não escreve na planilha)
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
             "Tipo de precificação", "Decisão", "Obs")
COLS_ROBO = CABECALHO[:16]
COLS_USUARIO = ("Decisão", "Obs")
DECISOES = ("Ler TR", "SIM", "NÃO")

_RE_NUMERO = re.compile(r"n[º°o]\s*(\S+)", re.IGNORECASE)


def _txt(v) -> str:
    return "" if v is None else str(v)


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
    total, tem_valor, sigiloso = 0.0, False, False
    for x in itens:
        if x.get("orcamento_sigiloso"):
            sigiloso = True
        q, vu = x.get("quantidade"), x.get("valor_unitario_estimado")
        if q is not None and vu is not None:
            total += float(q) * float(vu)
            tem_valor = True
    if tem_valor:
        return round(total, 2)
    return "sigiloso" if sigiloso else ""


def linha_edital(e: dict, itens: list[dict]) -> dict:
    """Linha da aba (só colunas do robô) a partir do edital e dos itens com categoria-foco."""
    m = _RE_NUMERO.search(e.get("titulo") or "")
    rotulo = (f"{e.get('orgao_nome') or ''} – {e.get('municipio_nome') or ''}/{e.get('uf') or ''} · "
              f"{_modalidade_curta(e.get('modalidade_licitacao_nome'))} {m.group(1) if m else ''}").strip()
    if e.get("cancelado"):
        rotulo = f"❌ cancelado · {rotulo}"
    link = (f"https://pncp.gov.br/app/editais/{e.get('orgao_cnpj')}/{e.get('ano')}/"
            f"{e.get('numero_sequencial')}")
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
        "Habilitação": "\n".join(flags) if flags else ("—" if lido else ""),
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
    nomes = [nome.strip() for nome in cabecalho if nome and nome.strip()]
    faltando = [c for c in COLS_ROBO if c not in nomes]
    if faltando:
        raise CabecalhoInvalido(f"aba {ABA} sem coluna(s) do robô: {faltando}")
    repetidos = [c for c in COLS_ROBO if nomes.count(c) > 1]
    if repetidos:
        raise CabecalhoInvalido(f"aba {ABA} com coluna(s) do robô repetida(s): {repetidos}")
    pos = {nome.strip(): i for i, nome in enumerate(cabecalho) if nome and nome.strip()}
    i_id = pos["ID"]
    linha_do_id: dict[str, int] = {}
    ultima_ocupada = LINHA_CABECALHO
    for k, row in enumerate(dados):
        n = PRIMEIRA_LINHA_DADOS + k
        if any(str(v).strip() for v in row):
            ultima_ocupada = n
        id_ = str(row[i_id]).strip() if i_id < len(row) else ""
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
