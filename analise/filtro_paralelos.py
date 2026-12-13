"""filtro_paralelos.py -- Classificacao pra vertical "Editais Paralelos" (produtos
adjacentes a pneu: oleo lubrificante, graxa, filtros, bateria, pastilha/disco de
freio, amortecedor, camara de ar). Comeca so' com Oleo Lubrificante (13/ago/2026,
pedido usuario) -- demais termos entram depois, um de cada vez.

Regex reaproveitado 1:1 do item_canonico ja validado em
market-scan-2026/classificar_categoria.py (mesmo padrao "Oleo Lubrificante",
testado contra 435k+ itens nacionais hoje) -- nao reinventar a regra aqui.
"""
import re

# ---- Nivel PROCESSO (Fase 1, titulo+descricao do edital inteiro) ----
# mais fraco que o filtro de item -- so' pre-filtro pra nao descartar edital
# na coleta, decisao final fica pro filtro de item (Fase 2, quando existir).
RE_OLEO_LUBRIFICANTE = re.compile(r"\b[oó]leo\s+lubrificante\b", re.IGNORECASE)

# servico puro (troca/manutencao) sem mencao de fornecimento/aquisicao do
# produto em si -- mesmo principio do bug corrigido hoje no market-scan
# (Servico_Manutencao nao pode virar item_canonico).
RE_SERVICO_OLEO = re.compile(
    r"\b(troca|manuten[çc][ãa]o)\s+de\s+[oó]leo\b(?!.{0,30}\bfornecimento\b)",
    re.IGNORECASE,
)
RE_AQUISICAO = re.compile(
    r"\baquisi[çc][ãa]o\b|\bfornecimento\b|\bcompra\b|\bregistro\s+de\s+pre[çc]o", re.IGNORECASE,
)


def classificar_paralelo(titulo: str, descricao: str) -> str:
    """Nivel PROCESSO -- rotulo de confianca, mesmo padrao de classificar_pneu()
    em filtro_pneu.py. So' usar como pre-filtro, nunca decisao final."""
    texto = f"{titulo or ''} {descricao or ''}"
    if not RE_OLEO_LUBRIFICANTE.search(texto):
        return "indefinido"
    if RE_SERVICO_OLEO.search(texto) and not RE_AQUISICAO.search(texto):
        return "servico_provavel"
    return "compra_provavel"


# ---- Nivel ITEM (Fase 2, descricao do item de catalogo) ----
# fica pronto desde ja' pra quando a Fase 2 (coletor_paralelos_detalhe.py) for
# construida -- mesmo regex do gate Veiculos/Pecas validado hoje.
def eh_oleo_lubrificante_de_verdade(descricao: str) -> bool:
    """Nivel ITEM -- filtro forte, mesma regra do item_canonico "Oleo Lubrificante"
    em market-scan-2026/classificar_categoria.py."""
    if not descricao:
        return False
    return bool(RE_OLEO_LUBRIFICANTE.search(descricao))
