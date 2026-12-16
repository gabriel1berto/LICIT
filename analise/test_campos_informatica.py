"""Testes de campos_informatica.py — JSON no formato real da API do PNCP (reduzido)."""
import pytest

from campos_informatica import campos_edital, campos_item, capag_de, me_epp_resumo, portal_de

CAPAG_MUN = {3550308: "A", 2304400: "C"}
CAPAG_UF = {"SP": "A", "CE": "B+"}


@pytest.mark.parametrize("link,usuario,esperado", [
    ("https://cnetmobile.estaleiro.serpro.gov.br/comprasnet-web/public/compras/acompanhamento-compra?compra=92649505002642026",
     None, "Compras.gov.br"),
    ("https://www.gov.br/compras/pt-br", None, "Compras.gov.br"),
    (None, "Compras.gov.br", "Compras.gov.br"),
    ("https://www.portaldecompraspublicas.com.br/processos/123", "ECustomize Consultoria em Software", "Portal de Compras Públicas"),
    ("https://bllcompras.com/Process/ProcessView?param1=1", "BLL Compras", "BLL"),
    ("https://www.licitanet.com.br/x", None, "Licitanet"),
    ("https://pregaobanrisul.com.br/x", None, "Pregão Banrisul"),
    ("https://bnc.org.br/x", None, "BNC"),
    (None, "Município de X", "Município de X"),
    (None, None, "Não identificado"),
])
def test_portal_de(link, usuario, esperado):
    assert portal_de(link, usuario) == esperado


@pytest.mark.parametrize("esfera,uf,ibge,esperado", [
    ("F", "DF", 5300108, "Federal"),
    ("E", "SP", 3550308, "Estado A"),
    ("D", "CE", None, "Estado B+"),
    ("M", "SP", 3550308, "Mun A"),
    ("M", "CE", "2304400", "Mun C"),
    ("M", "CE", 9999999, "Mun n.d."),
    (None, "SP", None, None),
])
def test_capag_de(esfera, uf, ibge, esperado):
    assert capag_de(esfera, uf, ibge, CAPAG_MUN, CAPAG_UF) == esperado


@pytest.mark.parametrize("beneficios,esperado", [
    (["Participação exclusiva para ME/EPP", "Participação exclusiva para ME/EPP"], "todos"),
    (["Participação exclusiva para ME/EPP", "Sem benefício"], "alguns"),
    (["Sem benefício", None], "nenhum"),
    ([], None),
])
def test_me_epp_resumo(beneficios, esperado):
    assert me_epp_resumo(beneficios) == esperado


def test_campos_edital_api_consulta():
    c = {
        "orgaoEntidade": {"cnpj": "51174001000193", "esferaId": "E"},
        "unidadeOrgao": {"codigoUnidade": "926495", "ufSigla": "SP", "codigoIbge": "3550308"},
        "modoDisputaNome": "Aberto", "srp": False, "usuarioNome": "Compras.gov.br",
        "linkSistemaOrigem": "https://cnetmobile.estaleiro.serpro.gov.br/comprasnet-web/public/compras/acompanhamento-compra?compra=92649505002642026",
    }
    assert campos_edital(c, CAPAG_MUN, CAPAG_UF) == {
        "uasg": "926495", "esfera": "E", "capag": "Estado A", "portal": "Compras.gov.br",
        "modo_disputa": "Aberto", "srp": False,
    }


def test_campos_edital_uasg_so_no_compras_gov():
    c = {
        "orgaoEntidade": {"cnpj": "46634101000138", "esferaId": "M"},
        "unidadeOrgao": {"codigoUnidade": "1", "ufSigla": "SP", "codigoIbge": "3550308"},
        "modoDisputaNome": "Aberto", "srp": False, "usuarioNome": "BLL Compras",
        "linkSistemaOrigem": "https://bllcompras.com/Process/ProcessView?param1=1",
    }
    r = campos_edital(c, CAPAG_MUN, CAPAG_UF)
    assert r["uasg"] is None
    assert r["portal"] == "BLL"


def test_campos_item_api_itens():
    x = {"descricao": "HEADSET USB COM MICROFONE", "ncmNbsCodigo": "85183000",
         "catalogoCodigoItem": "461395", "criterioJulgamentoNome": "Menor preço", "temResultado": False}
    assert campos_item(x) == {"ncm": "85183000", "catmat": "461395", "categoria": "Headset",
                              "criterio": "Menor preço", "tem_resultado": False}


def test_campos_item_sem_campos_opcionais():
    assert campos_item({"descricao": "Arroz tipo 1"}) == {
        "ncm": None, "catmat": None, "categoria": None, "criterio": None, "tem_resultado": None}


class _CurFalso:
    def __init__(self, respostas):
        self.respostas, self.sql = list(respostas), []
    def execute(self, sql, params=None):
        self.sql.append((sql, params))
    def fetchall(self):
        return self.respostas.pop(0)


def test_carregar_capag_monta_mapas():
    from coletor_informatica import carregar_capag
    cur = _CurFalso([[(3550308, "A"), ("2304400", "C")], [("SP", "A"), ("CE", "B+")]])
    mun, uf = carregar_capag(cur)
    assert mun == {3550308: "A", 2304400: "C"}
    assert uf == {"SP": "A", "CE": "B+"}


def test_gravar_campos_edital_so_colunas_conhecidas():
    from coletor_informatica import gravar_campos_edital
    cur = _CurFalso([])
    gravar_campos_edital(cur, "X-1", {"uasg": "926495", "esfera": "E", "capag": "Estado A",
                                      "portal": "Compras.gov.br", "modo_disputa": "Aberto",
                                      "srp": False, "me_epp_resumo": "nenhum"})
    sql, params = cur.sql[0]
    assert "UPDATE informatica.editais SET" in sql and "enriquecido_em = now()" in sql
    assert params[-1] == "X-1"


# ---- gravar_itens em lote (1 ida ao banco por edital) ----

import coletor_informatica


def _captura(monkeypatch):
    chamadas = []

    def fake(cur, sql, argslist, template=None, page_size=100, fetch=False):
        chamadas.append((sql, list(argslist), page_size))

    monkeypatch.setattr(coletor_informatica, "execute_values", fake)
    return chamadas


def _item(n, desc="x"):
    return {"numeroItem": n, "descricao": desc, "quantidade": 2, "unidadeMedida": "UN",
            "valorUnitarioEstimado": 10.0, "valorTotal": 20.0,
            "materialOuServicoNome": "Material", "tipoBeneficioNome": "Sem benefício",
            "orcamentoSigiloso": False}


def test_gravar_itens_uma_chamada_em_lote(monkeypatch):
    chamadas = _captura(monkeypatch)
    coletor_informatica.gravar_itens(object(), "NCP1", [_item(1), _item(2), _item(3)])
    assert len(chamadas) == 1
    sql, linhas, page_size = chamadas[0]
    assert len(linhas) == 3
    assert all(len(t) == 15 for t in linhas)
    assert linhas[0][0] == "NCP1" and linhas[0][1] == 1
    assert "ON CONFLICT (numero_controle_pncp, numero_item) DO UPDATE" in sql
    assert page_size >= 1000


def test_gravar_itens_duplicado_fica_com_ultimo(monkeypatch):
    chamadas = _captura(monkeypatch)
    coletor_informatica.gravar_itens(object(), "NCP1", [_item(1, "primeiro"), _item(1, "ultimo")])
    linhas = chamadas[0][1]
    assert len(linhas) == 1
    assert linhas[0][2] == "ultimo"


def test_gravar_itens_pula_numero_nulo(monkeypatch):
    chamadas = _captura(monkeypatch)
    coletor_informatica.gravar_itens(object(), "NCP1", [_item(None), _item(2)])
    assert [t[1] for t in chamadas[0][1]] == [2]


def test_gravar_itens_vazio_nao_chama(monkeypatch):
    chamadas = _captura(monkeypatch)
    coletor_informatica.gravar_itens(object(), "NCP1", [])
    assert chamadas == []


# ---- enriquecer: fila (recorte da planilha) e freios ----

def test_sql_fila_enriquecer_recorte_planilha():
    sql = coletor_informatica._sql_fila_enriquecer(400)
    assert "COALESCE(e.srp, FALSE) = FALSE" in sql
    assert "ILIKE 'Dispensa%%'" in sql and "ILIKE 'Preg%%Eletr%%'" in sql
    assert "Leil" not in sql
    assert "EXISTS" in sql and "i.categoria IS NOT NULL" in sql
    assert "enriquecido_em IS NULL" in sql
    assert sql.rstrip().endswith("LIMIT 400")


def test_sql_fila_enriquecer_sem_teto():
    assert "LIMIT" not in coletor_informatica._sql_fila_enriquecer(None)


def test_deve_parar_disjuntor():
    assert coletor_informatica._deve_parar(19, 0, 10, None) is None
    assert "sem resposta" in coletor_informatica._deve_parar(20, 0, 10, None)


def test_deve_parar_prazo():
    assert coletor_informatica._deve_parar(0, 0, 44 * 60, 45) is None
    assert "prazo" in coletor_informatica._deve_parar(0, 0, 45 * 60, 45)
    assert coletor_informatica._deve_parar(0, 0, 99999, None) is None



@pytest.mark.parametrize("beneficios,esperado", [
    (["Cota reservada para ME/EPP", "Cota reservada para ME/EPP"], "todos"),
    (["Participação exclusiva para ME/EPP", "Sem benefício"], "alguns"),
    (["Subcontratação para ME/EPP", "Não se aplica"], "nenhum"),
])
def test_me_epp_resumo_valores_reais(beneficios, esperado):
    assert me_epp_resumo(beneficios) == esperado


def test_gravar_itens_on_conflict_atualiza_descricao(monkeypatch):
    # retificação: descricao e categoria precisam andar juntas
    chamadas = _captura(monkeypatch)
    coletor_informatica.gravar_itens(object(), "NCP1", [_item(1)])
    assert "descricao = EXCLUDED.descricao" in chamadas[0][0]
