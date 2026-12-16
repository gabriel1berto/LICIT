#!/usr/bin/env python3
"""
campos_informatica.py — Converte o JSON da API do PNCP nas colunas novas do schema
`informatica` (spec do Coletor, 16/dez/2026). Funções puras, sem rede nem banco.

Edital (API de consulta, `api/consulta/v1/orgaos/{cnpj}/compras/{ano}/{seq}` ou a lista
`contratacoes/proposta` da varredura — mesmo formato): UASG, esfera, CAPAG, portal,
modo de disputa, SRP. Item (`api/pncp/v1/.../itens`): NCM, CATMAT, categoria-foco,
critério de julgamento, tem resultado.

A API NÃO informa lote/grupo — `julgamento` não sai daqui (vem do TR, parte 3 do spec).
"""

from filtro_informatica import categoria_foco

# Portal identificado pelo link de origem (regra das rodadas 07-18/dez/2026, itens_pregao.py).
_PORTAIS = [
    ("Compras.gov.br", ("comprasnet", "cnetmobile", "gov.br/compras", "compras.gov")),
    ("Portal de Compras Públicas", ("portaldecompraspublicas",)),
    ("BLL", ("bllcompras", "bll.org")),
    ("BNC", ("bnc.org",)),
    ("Licitanet", ("licitanet",)),
    ("Licitar Digital", ("licitardigital",)),
    ("BBMNET", ("bbmnet",)),
    ("Pregão Banrisul", ("pregaobanrisul", "banrisul")),
]

_CAPAG_SEM_DADO = {None, "", "#N/A", "n.d.", "n.e.", "nan"}
# beneficioNome reais: exclusiva e cota reservada contam; "Subcontratação" não (não reserva o item)
_RESERVA_ME_EPP = ("exclusiva", "cota reservada")


def portal_de(link: str | None, usuario_nome: str | None) -> str:
    alvo = f"{link or ''} {usuario_nome or ''}".lower()
    for nome, chaves in _PORTAIS:
        if any(k in alvo for k in chaves):
            return nome
    return usuario_nome or "Não identificado"


def _int_ou_none(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def capag_de(esfera, uf, codigo_ibge, capag_mun: dict, capag_uf: dict) -> str | None:
    """'Federal' | 'Estado <nota>' | 'Mun <nota>' | None (esfera desconhecida).
    Mesma regra das rodadas manuais: federal não usa CAPAG (quem paga é a União);
    estadual/distrital usa a nota da UF; municipal usa a do município."""
    if esfera == "F":
        return "Federal"
    if esfera in ("E", "D"):
        nota = capag_uf.get(uf)
        return f"Estado {nota if nota not in _CAPAG_SEM_DADO else 'n.d.'}"
    if esfera == "M":
        nota = capag_mun.get(_int_ou_none(codigo_ibge))
        return f"Mun {nota if nota not in _CAPAG_SEM_DADO else 'n.d.'}"
    return None


def me_epp_resumo(beneficios: list) -> str | None:
    if not beneficios:
        return None
    excl = [any(t in (b or "").lower() for t in _RESERVA_ME_EPP) for b in beneficios]
    if all(excl):
        return "todos"
    if any(excl):
        return "alguns"
    return "nenhum"


def campos_edital(c: dict, capag_mun: dict, capag_uf: dict) -> dict:
    o, u = c.get("orgaoEntidade") or {}, c.get("unidadeOrgao") or {}
    esfera = o.get("esferaId")
    portal = portal_de(c.get("linkSistemaOrigem"), c.get("usuarioNome"))
    # codigoUnidade só é UASG de verdade quando o pregão roda no Compras.gov.br.
    # Em outros portais (BLL, Abase...) a API manda "1" (achado 16/dez/2026, smoke test).
    uasg = u.get("codigoUnidade") if portal == "Compras.gov.br" else None
    return {
        "uasg": uasg,
        "esfera": esfera,
        "capag": capag_de(esfera, u.get("ufSigla"), u.get("codigoIbge"), capag_mun, capag_uf),
        "portal": portal,
        "modo_disputa": c.get("modoDisputaNome"),
        "srp": c.get("srp"),
    }


def campos_item(x: dict) -> dict:
    return {
        "ncm": x.get("ncmNbsCodigo"),
        "catmat": (str(x["catalogoCodigoItem"]) if x.get("catalogoCodigoItem") is not None else None),
        "categoria": categoria_foco(x.get("descricao")),
        "criterio": x.get("criterioJulgamentoNome"),
        "tem_resultado": x.get("temResultado"),
    }
