#!/usr/bin/env python3
"""
filtro_informatica.py — Classifica ITEM de edital (descrição do item no PNCP) em
categoria de informática e diz se o catálogo GET cobre.

Vertical Informática (19/nov/2026): radar de editais abertos/futuros com foco em
fornecimento 100% GET (ex-Goldentec, fábrica em Fortaleza). Catálogo GET lido de
https://app.ibyte.com.br/get-catalog/ em 19/nov/2026 (718 SKUs, marcas GET/TCN/OX/GT).

Regra de categoria: ganha o termo que aparece PRIMEIRO na descrição — descrição do
PNCP começa pelo substantivo do produto ("COMPUTADOR ... com teclado e mouse" é
computador; "TECLADO ... para computador" é teclado). Ordem fixa só desempata.

Cobertura GET, 3 valores:
  - "sim": linha existe no catálogo e a especificação extraída cabe nela.
  - "talvez": linha existe, mas a spec varia demais pra confirmar só pela descrição
    (computador, tablet) ou a descrição não traz o número (nobreak sem VA, monitor
    sem polegada).
  - "nao": GET não fabrica (notebook, impressora, webcam, estabilizador) ou spec fora
    da linha (nobreak > 3kVA, monitor > 27").
Heurística por texto — nunca confirma TR/anexo. Casos reais em test_filtro_informatica.py.
"""

import html
import re
import unicodedata

_F = re.IGNORECASE


def _norm(s: str | None) -> str:
    # descrição do PNCP às vezes vem com HTML do sistema de origem (<p><strong>, &aacute;)
    s = re.sub(r"<[^>]+>", " ", html.unescape(s or ""))
    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()


# 16/dez/2026: "cabo" e "controle remoto" saíram daqui para _EXCLUI_INICIO (falso negativo 02/dez).
# Serviço/insumo/acessório ou equipamento de outra área que usa o mesmo nome.
_EXCLUI = re.compile(
    r"\bservico|\bmanutencao|\blocacao|\baluguel|\bconserto|\breparo|\boutsourcing|\binstalacao de"
    r"|\btoner|\bcartucho|\btinta\b|\bcilindro|\bfusor|\bbateria (para|p/|de) (no.?break|nobreak)|\bbaterias? selada"
    r"|multiparam|sinais vitais|cardiac|fetal|oximetr|pressao arterial|hospitalar|paciente|\becg\b|desfibril"
    r"|glicose|glicemi|holter|\bmapa\b|cardiotoc|\buti\b|anestesi|uso medico|cirurgi|mamograf|optotipo"
    r"|teclado (musical|arranjador|eletronico|sintetizador)|\bsintetizador|\bpiano"
    r"|suporte (para|p/|de) (monitor|projetor|tv)|\btela de projecao|\btela retratil|\bcapa\b|\bpelicula"
    r"|\bmouse ?pad|\blampada (para|p/|de) projetor"
    # achados 09/dez/2026 (varredura por data, todos os itens): EPI auditivo, audiometria,
    # peça automotiva, estabilizador de câmera/celular e peça de nobreak de datacenter
    r"|\babafador|\bprotetor (auricular|descartavel)|\baudiomet|\baudiolog|\bbieleta|\bbarra estabilizadora"
    r"|\bestabilizador\W*(fotografico|de imagem|de camera|para celular|celular)|\bgimbal|\bkit estabilizador"
    r"|\bpeca ?/ ?componente|\baditivo|\bargamassa|\blimpeza auricular|\bsolucao de limpeza"
    # achados 19/nov/2026 (planilha de cotação): insumo/acessório/áudio profissional que
    # citava termo de informática no começo da descrição
    r"|\baspirador|\bfita impressora|\bbobina|^\W*filamento|\bpeca / acessorio|\bpedestal|\bapoio (de )?punho"
    # microfone só no início: "headset/webcam com microfone" é informática (regressão pega no teste)
    r"|^\W*microfone|\btipo: passiva\b|\bmonitor imagem tamanho tela: [4-9]\d",
    _F,
)

# Descrição que COMEÇA com acessório/componente nunca é o equipamento em si
# ("SUPORTE: ... PARA TVS, MONITORES", "Bateria estacionária ... para nobreak").
# Fix round 1 (16/dez/2026): código numérico no início ("9140-CABO ...") não pode furar a âncora.
_EXCLUI_INICIO = re.compile(r"^[\W\d]*(suporte|bateria|cabo|controle remoto|gabinete|gaveta|case|conversor|"
                            r"fonte (?!de alimentacao ininterrupta|alimentacao ininterrupta)|"
                            r"adaptador|carregador|capa|pelicula|mochila|bolsa)\b", _F)

# Termo de categoria só vale no COMEÇO da descrição (achado 19/nov/2026, 1ª coleta):
# "Autoclave ... com impressora", "Aparelho Ultrassonografia ... teclado" — o
# substantivo do produto vem primeiro; termo de informática no meio do texto é
# acessório/componente de outra coisa.
JANELA_INICIO = 50

CATEGORIAS = [
    ("Nobreak", r"\bno.?break|\bups\b|\bfonte (de )?alimentacao ininterrupta"),
    ("Estabilizador", r"\bestabilizador"),
    ("Notebook", r"\bcomputador portatil|\bnotebook|\bnetbook|\bchromebook|\blaptop|\bultrabook"),
    ("Tablet", r"\btablets?\b"),
    ("Impressora", r"\bimpressora|\bmultifuncional"),
    ("Projetor", r"\bprojetor|\bdata.?show"),
    ("Webcam", r"\bweb.?cam|\bcamera (de )?videoconferencia|\bcamera (para|p/) (computador|web)"),
    ("Headset/Fone", r"\bheadset|\bheadphone|\bfones? (de )?ouvido|\bfone (com|c/) microfone|\bauricular"),
    ("Caixa de som", r"\bcaixas? de som|\bcaixas? acustica|\bsoundbar"),
    ("Teclado/Mouse", r"\bteclado|\bmouse\b"),
    ("Monitor", r"\bmonitor\b|\bmonitores\b"),
    # "Memória 8 GB DDR4", "Módulo de memória", HD externo e disco rígido escapavam (achado 09/dez/2026)
    ("Armazenamento", r"\bssd\b|\bmemoria portatil|\bmemoria ram|\bmemoria (ddr|do tipo ddr)|\bmemoria\b[^.;:]{0,25}\bddr\d"
                      r"|\bmodulo de memoria|\bhd externo|\bhd portatil|\bdisco rigido|\bdisco externo|\bunidade (de )?disco"
                      r"|\bpen.?drive|\bcartao de memoria|\bmicro.?sd"),
    ("Computador", r"\bcomputador(es)?\b|\bmicrocomputador|\bdesktop|\ball.?in.?one|\bestacao de trabalho|\bmini ?pc\b|\bcpu\b"),
]
_CATS = [(nome, re.compile(p, _F)) for nome, p in CATEGORIAS]

# Linhas sem nenhum produto GET (catálogo 19/nov/2026).
_SEM_GET = {"Notebook", "Impressora", "Webcam", "Estabilizador"}
# Linhas GET com spec muito variável — só a leitura do TR confirma.
_TALVEZ = {"Computador", "Tablet"}

# GET: nobreak 600-3000VA (8 SKUs), monitor 15-27".
NOBREAK_MAX_VA = 3000
MONITOR_POL_MIN, MONITOR_POL_MAX = 15.0, 27.0

_RE_VA = re.compile(r"(\d+(?:[.,]\d+)?)\s*(k?)\s*va\b", _F)
_RE_POL = re.compile(
    r"(\d{2}(?:[.,]\d)?)\s*(?:\"|''|”|pol\b|pol\.|polegadas?|inch)"
    r"|tamanho (?:da )?tela:?\s*(\d{2}(?:[.,]\d)?)",
    _F,
)
# Caixa de som GET é de computador/BT pequena — amplificada/karaokê/MDF não é linha dela.
_RE_CAIXA_PC = re.compile(r"computador|\bpc\b|\busb\b|multimidia|\b2\.0\b", _F)


def categoria_item(descricao: str | None) -> str | None:
    """Categoria de informática do item, ou None (não é informática / é serviço ou acessório)."""
    texto = _norm(descricao)
    if not texto or _EXCLUI.search(texto) or _EXCLUI_INICIO.search(texto):
        return None
    inicio = texto[:JANELA_INICIO]
    achados = [(m.start(), i, nome) for i, (nome, rx) in enumerate(_CATS) if (m := rx.search(inicio))]
    if not achados:
        return None
    return min(achados)[2]


def _num_br(num: str) -> float:
    """'1,2' -> 1.2 · '2.200' -> 2200 · '1.5' -> 1.5"""
    if "," in num:
        return float(num.replace(".", "").replace(",", "."))
    if "." in num and len(num.split(".")[-1]) == 3:
        return float(num.replace(".", ""))
    return float(num)


# Primeiro número citado = mínimo exigido ("tamanho tela: 23 a 30", "mínima 1500 VA").
def _primeiro_va(texto: str) -> float | None:
    for num, k in _RE_VA.findall(texto):
        return _num_br(num) * (1000 if k else 1)
    return None


def _polegadas(texto: str) -> float | None:
    for a, b in _RE_POL.findall(texto):
        v = float((a or b).replace(",", "."))
        if 10 <= v <= 100:
            return v
    return None


def cobertura_get(categoria: str | None, descricao: str | None) -> str | None:
    """'sim' | 'talvez' | 'nao' | None (item não é informática)."""
    if categoria is None:
        return None
    if categoria in _SEM_GET:
        return "nao"
    if categoria in _TALVEZ:
        return "talvez"
    texto = _norm(descricao)
    if categoria == "Nobreak":
        va = _primeiro_va(texto)
        if va is None:
            return "talvez"
        return "sim" if va <= NOBREAK_MAX_VA else "nao"
    if categoria == "Monitor":
        pol = _polegadas(texto)
        if pol is None:
            return "talvez"
        return "sim" if MONITOR_POL_MIN <= pol <= MONITOR_POL_MAX else "nao"
    if categoria == "Caixa de som":
        return "sim" if _RE_CAIXA_PC.search(texto) else "talvez"
    return "sim"


def classificar_item(descricao: str | None) -> tuple[str | None, str | None]:
    cat = categoria_item(descricao)
    return cat, cobertura_get(cat, descricao)


# ---- Categorias-foco do Coletor (spec 16/dez/2026) ----
# As 8 linhas em que a B2G cota (decisão do usuário 07 e 10/dez/2026). Mapa por cima de
# categoria_item(): o radar do dashboard segue usando as categorias largas.
CATEGORIAS_FOCO = ("SSD", "RAM", "Teclado/Mouse", "Headset", "Webcam", "Nobreak", "Monitor", "Pen drive")

_RE_PEN = re.compile(r"\bpen.?drive|\bmemoria portatil", _F)
_RE_RAM = re.compile(r"\bmemoria ram|\bmemoria (ddr|do tipo ddr)|\bmemoria\b[^.;:]{0,25}\bddr\d|\bmodulo de memoria", _F)
_RE_DISCO = re.compile(r"\bssd\b|\bhd externo|\bhd portatil|\bdisco rigido|\bdisco externo|\bunidade (de )?disco", _F)
_RE_ESTAB_NOBREAK = re.compile(r"\bbateria|\bautonomia|\bno.?break", _F)
_MAPA_FOCO = {"Teclado/Mouse": "Teclado/Mouse", "Headset/Fone": "Headset", "Webcam": "Webcam",
              "Nobreak": "Nobreak", "Monitor": "Monitor"}


def categoria_foco(descricao: str | None) -> str | None:
    """Uma das CATEGORIAS_FOCO, ou None (fora do foco / não é informática)."""
    cat = categoria_item(descricao)
    if cat is None:
        return None
    if cat in _MAPA_FOCO:
        return _MAPA_FOCO[cat]
    texto = _norm(descricao)
    inicio = texto[:JANELA_INICIO]
    if cat == "Estabilizador":
        # "estabilizador tipo nobreak" conta (spec); estabilizador comum não
        return "Nobreak" if _RE_ESTAB_NOBREAK.search(texto) else None
    if cat == "Armazenamento":
        if _RE_PEN.search(inicio):
            return "Pen drive"
        if _RE_RAM.search(inicio):
            return "RAM"
        if _RE_DISCO.search(inicio):
            return "SSD"
        return None  # cartão de memória / micro SD: fora do foco
    return None


def selo_get(coberturas: list[str]) -> str:
    """Selo do edital a partir da cobertura dos itens de informática dele."""
    cob = [c for c in coberturas if c]
    if not cob:
        return "Sem item de informática"
    if all(c in ("sim", "talvez") for c in cob):
        return "100% GET"
    if any(c in ("sim", "talvez") for c in cob):
        return "Parcial GET"
    return "Fora da GET"


# ---- Nível EDITAL (objeto) e sanidade de valor ----

# Objeto de serviço/locação sem compra (achado 19/nov/2026, 1ª coleta Nordeste): Caucaia/CE
# "prestação continuada de serviços de locação de equipamentos de TI" tinha itens "NOTEBOOK",
# "MICRO DESKTOP" — é aluguel, não fornecimento. "Monitor de Apoio" era cargo de pessoa.
_OBJ_SERVICO = re.compile(
    r"\blocacao|\boutsourcing|\bcomodato|\bprestacao continuada|\bprestacao de servico|\bservicos? continuados", _F)
_OBJ_COMPRA = re.compile(r"\baquisicao|\bfornecimento de (equipamento|material|nobreak|monitor|computador|periferico)"
                         r"|\bfornecimento de \w+ (de|para) informatica|\bcompra\b", _F)


def objeto_eh_servico(objeto: str | None) -> bool:
    """Objeto do edital é contratação de serviço/locação, sem compra de bem junto."""
    texto = _norm(objeto)
    return bool(_OBJ_SERVICO.search(texto)) and not _OBJ_COMPRA.search(texto)


# Mesmo teto do radar de pneu (achado 16/jul/2026): unitário acima disso é lote, mês de
# locação ou erro de digitação — nenhum periférico GET passa perto (nobreak 3kVA < R$5 mil).
TETO_VALOR_UNITARIO = 50_000.0


def item_valido_valor(valor_unitario: float | None) -> bool:
    return valor_unitario is None or valor_unitario != valor_unitario or valor_unitario <= TETO_VALOR_UNITARIO
