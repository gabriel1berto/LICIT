"""criterios.py — Extrai critérios técnicos do ITEM do edital (especificação do TR, texto livre;
o padrão CATMAT "rótulo: valor" continua aceito) e do PRODUTO do fornecedor (ficha técnica), e
compara um contra o outro. Número pedido no TR é mínimo, sem tolerância (TR pede 500 GB, 480 GB
falha). Regressão: test_criterios_tr.py (conferência manual de 23/nov/2026).

Regra de ouro (CLAUDE.md §6.1: só participar com produto confirmado): na dúvida, nunca
"atende". Cada critério volta como:
  OK    — produto cumpre o que o item pede (com o valor dos dois lados no motivo)
  FALHA — produto descumpre (ex: item pede saída 220V, nobreak é 115V)
  ?     — item pede, mas a ficha do produto não informa → vendedor precisa confirmar
Critério que o item NÃO pede não entra na conta.
"""
import re
import unicodedata


def norm(s) -> str:
    # aspas de polegada em várias grafias (23,8´´, 24”, 21.5″) somem no NFKD — vira " antes
    s = re.sub(r"´´|''|’’|‘‘|[”″“]", '"', str(s or ""))
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s)


def num(s: str) -> float:
    s = s.strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    return float(s)


# --------------------------------------------------------------------------- escopo
# Itens que o filtro do radar classificou como informática, mas que não são produto de
# informática pra cotar (achado 19/nov/2026 ao montar a 1ª planilha de cotação).
FORA_ESCOPO = re.compile(
    r"aspirador|fita impressora|bobina papel|peca / acessorio|filamento|pedestal|apoio punho|"
    r"microfone tipo|tipo: passiva|caixa acustica tipo: passiva|intra auricular|monitor imagem tamanho tela: (4\d|5\d|6\d|7\d)|"
    # mesma coisa na redação do TR (spec do casamento vem do TR desde 23/nov/2026)
    r"intra-auricular|bobina termica|apoio de punho|fita colorida|caixas? acusticas? passivas?|"
    r"sistema de microfone|video ?wall|lfd \d{2}", re.I)


def fora_de_escopo(desc: str) -> str | None:
    m = FORA_ESCOPO.search(norm(desc))
    return f"não é produto de informática pra cotar ('{m.group(0)}')" if m else None


# --------------------------------------------------------------------------- utilidades
def faixa(t: str, rotulo: str):
    """Lê 'rotulo: 23 a 30' / 'superior a 8' / 'até 22' / 'mínimo 4' / '8' do padrão CATMAT.
    Devolve (min, max) com None quando aberto."""
    m = re.search(rotulo + r"\s*:?\s*(superior a|acima de|minimo de|minimo|ate|no minimo|pelo menos)?\s*(\d+(?:[.,]\d+)?)\s*(a\s*(\d+(?:[.,]\d+)?))?\s*(tb|gb)?", t)
    if not m:
        return None
    q, a, b, unid = m.group(1), num(m.group(2)), m.group(4), m.group(5)
    mult = 1000 if unid == "tb" else 1
    a *= mult
    if b:
        return (a, num(b) * mult)
    if q in ("ate",):
        return (None, a)
    if q == "superior a" or q == "acima de":
        return (a + 0.001, None)
    return (a, None)


_PREF = r"(min\.?|minim[oa](?: de)?|no minimo|pelo menos|acima de|superior a|mais de|ate|maximo)?\s*"
_NUM = r"(\d+(?:[.,]\d+)?)"


def _fx_pref(pref, a, b=None):
    if b is not None:
        return (a, b)
    if pref in ("acima de", "superior a", "mais de"):
        return (a + 0.001, None)
    if pref in ("ate", "maximo"):
        return (None, a)
    return (a, None)


def faixa_antes(t: str, unid: str):
    """Texto livre do TR: '[mín./acima de/até] 8 [a 16] <unid>' -> (min, max). Sem prefixo = mínimo."""
    m = re.search(_PREF + _NUM + r"(?:\s*a\s*" + _NUM + r")?\s*" + unid, t)
    if not m:
        return None
    return _fx_pref(m.group(1), num(m.group(2)), num(m.group(3)) if m.group(3) else None)


def faixa_depois(t: str, rotulo: str, unid: str):
    """Texto livre do TR: '<rotulo> [mín./acima de] 8 [a 16] <unid>' (ex: 'RAM mín. 6 GB')."""
    m = re.search(rotulo + r"\s*:?\s*" + _PREF + _NUM + r"(?:\s*a\s*" + _NUM + r")?\s*" + unid, t)
    if not m:
        return None
    return _fx_pref(m.group(1), num(m.group(2)), num(m.group(3)) if m.group(3) else None)


def polegadas_item(t: str):
    """Tamanho de tela pedido no TR: '27 a 32\"' (faixa), 'mín. 11\"'/'acima de 14\"' (mínimo) ou
    '23,8\"' sozinho (tamanho exato: menor falha, maior vira '?' a confirmar)."""
    m = re.search(_PREF + r"(\d{1,2}(?:[.,]\d)?)\s*(?:a\s*(\d{1,2}(?:[.,]\d)?)\s*)?(?:\"|pol)", t)
    if not m:
        return None, False
    pref, a = m.group(1), num(m.group(2))
    if m.group(3):
        return (a, num(m.group(3))), False
    if pref:
        return _fx_pref(pref, a), False
    return (a, a), True


def polegadas_prod(pv: str):
    return _primeiro(r"tamanho (?:da |de )?tela\s*:?\s*(\d{1,2}(?:[.,]\d)?)", pv) \
        or _primeiro(r"(?<![\d.,])(\d{1,2}(?:[.,]\d)?)\s*(?:\"|''|pol|polegadas)", pv)


def dentro(v, fx) -> bool:
    lo, hi = fx
    return (lo is None or v >= lo - 1e-9) and (hi is None or v <= hi + 1e-9)


def fmt_fx(fx) -> str:
    lo, hi = fx
    if lo is not None and hi is not None:
        return f"{lo:g} a {hi:g}"
    return f"≥ {lo:g}" if lo is not None else f"≤ {hi:g}"


class Comparacao:
    def __init__(self):
        self.res: list[tuple[str, str, str]] = []  # (status, criterio, detalhe)

    def add(self, status, crit, det):
        self.res.append((status, crit, det))

    def ok(self, c, d): self.add("OK", c, d)
    def falha(self, c, d): self.add("FALHA", c, d)
    def duvida(self, c, d): self.add("?", c, d)

    excesso = 0.0  # quanto o produto passa do mínimo pedido (desempate: o mais próximo ganha)

    def check_num(self, crit, fx_item, v_prod, unid="", teto_flexivel=False):
        """teto_flexivel: faixa CATMAT tipo 'SSD 110 a 300' / 'RAM 4 a 8' — produto ACIMA do teto é
        especificação superior (costuma ser aceita), então vira '?' a confirmar no TR, não FALHA.
        Abaixo do mínimo é sempre FALHA."""
        if fx_item is None:
            return
        lo, hi = fx_item
        if v_prod is None:
            self.duvida(crit, f"item pede {fmt_fx(fx_item)}{unid}; ficha não informa")
        elif dentro(v_prod, fx_item):
            if lo:
                self.excesso += (v_prod - lo) / lo
            self.ok(crit, f"pede {fmt_fx(fx_item)}{unid}, produto {v_prod:g}{unid}")
        elif teto_flexivel and hi is not None and v_prod > hi and (lo is None or v_prod >= lo):
            self.excesso += 1.0
            self.duvida(crit, f"pede {fmt_fx(fx_item)}{unid}, produto {v_prod:g}{unid} — ACIMA da faixa (superior; confirmar se o TR aceita)")
        else:
            self.falha(crit, f"pede {fmt_fx(fx_item)}{unid}, produto {v_prod:g}{unid}")

    def check_bool(self, crit, pede: bool, tem: bool | None, det_tem="tem", det_nao="não tem"):
        if not pede:
            return
        if tem is None:
            self.duvida(crit, "item pede; ficha não informa")
        elif tem:
            self.ok(crit, det_tem)
        else:
            self.falha(crit, det_nao)

    @property
    def n_falha(self): return sum(1 for s, _, _ in self.res if s == "FALHA")
    @property
    def n_ok(self): return sum(1 for s, _, _ in self.res if s == "OK")
    @property
    def n_duv(self): return sum(1 for s, _, _ in self.res if s == "?")


def _primeiro(rx, t, f=float):
    m = re.search(rx, t)
    return f(num(m.group(1))) if m else None


# --------------------------------------------------------------------------- por categoria
def tensoes(t: str) -> set:
    out = set()
    for v in re.findall(r"(?<!\d)(110|115|120|127|220|230)\s*v?(?!\d)", t):
        out.add("115" if v in ("110", "115", "120", "127") else "220")
    if re.search(r"bivolt|full ?range|automatic", t):
        out |= {"115", "220", "bivolt"}
    return out


def _campo(t, *rotulos):
    for r in rotulos:
        m = re.search(r + r"\s*:?\s*([^,;|]{1,60})", t)
        if m:
            return m.group(1)
    return None


def _tensao_nome(prod: str):
    """(entrada, saída) lidas do nome do produto quando não há ficha (Oderço/Multilaser).
    'bivolt / 115v' -> (bivolt, 115v) · '127v/127v' -> (127v, 127v) · só '220v' -> (220v, 220v).
    Par com tensões diferentes ('110/220v') é ambíguo: não deduz."""
    m = re.search(r"\b(bivolt|biv|\d{3})\s*v?\s*/\s*(\d{3})\s*v\b", prod)
    if m and (m.group(1) in ("bivolt", "biv") or m.group(1) == m.group(2)):
        return ("bivolt" if m.group(1) in ("bivolt", "biv") else m.group(1) + "v"), m.group(2) + "v"
    if m:
        return None, None
    if re.search(r"\bbivolt\b", prod):
        return "bivolt", None
    vs = re.findall(r"(?<!\d)(110|115|120|127|220|230)\s*v\b", prod)
    if len({tensoes(v + "v").pop() for v in vs}) == 1:
        return vs[0] + "v", vs[0] + "v"
    return None, None


def cmp_nobreak(item: str, prod: str, specs: dict, estabilizador=False) -> Comparacao:
    c = Comparacao()
    # potência VA do item: 'capacidade nominal: 1.5 kva' / 'capacidade nominal: 600' / '1500va'
    va_i = None
    m = re.search(r"capacidade(?: nominal)?\s*:\s*(\d+(?:[.,]\d+)?)\s*(kva|va)?", item)
    if m:
        v = num(m.group(1))
        va_i = v * 1000 if (m.group(2) == "kva" or v < 10) else v
    else:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(k?va)\b", item)
        if m:
            va_i = num(m.group(1)) * (1000 if m.group(2) == "kva" else 1)
    pv = norm(" | ".join(f"{k}: {v}" for k, v in specs.items())) + " | " + prod
    va_p = None
    m = re.search(r"(?:potencia(?: va)?|capacidade)\s*:\s*(\d+(?:[.,]\d+)?)\s*(k?va)", pv) or re.search(r"(\d+(?:[.,]\d+)?)\s*(k?va)\b", pv)
    if m:
        va_p = num(m.group(1)) * (1000 if m.group(2) == "kva" else 1)
    if va_i:
        c.check_num("potência (VA)", (va_i, None), va_p, " VA")
    elif va_p:
        c.excesso += va_p / 10000  # item não pede VA: desempate prefere o menor (mais barato)
    # potência real W (item: 'potência saída: contínua 250w')
    w_i = _primeiro(r"potencia (?:saida|real|ativa)[^,;]{0,25}?(\d+(?:[.,]\d+)?)\s*w\b", item) \
        or _primeiro(r"\d+(?:[.,]\d+)?\s*k?va\s*/\s*(\d+(?:[.,]\d+)?)\s*w\b", item)  # "700VA/500W" (achado 13/dez)
    if w_i:
        w_p = _primeiro(r"(?:potencia w|potencia nominal ativa|potencia real|potencia ativa)[^:]*:\s*(\d+(?:[.,]\d+)?)\s*w", pv) \
              or _primeiro(r"(\d{3,4})\s*w\b", pv)
        c.check_num("potência real (W)", (w_i, None), w_p, " W")
    # entrada
    ent_i = _campo(item, r"tensao (?:de )?(?:alimentacao )?entrada", r"entrada")
    if ent_i:  # "entrada 220v / saida 110v": o campo de entrada não pode engolir a saída
        ent_i = re.split(r"\bsaida\b", ent_i)[0]
        if not tensoes(ent_i):  # "entrada/saída bivolt": o valor vem depois da saída (achado 14/dez/2026)
            ent_i = ""
    m_es = re.search(r"entrada\s*/\s*saida\s*:?\s*(bivolt|\d{3}\s*v)", item)
    if not ent_i and m_es:
        ent_i = m_es.group(1)
    if not ent_i and re.search(r"\bbivolt\b|(?:110|115|127)/(?:127/)?220", item):
        ent_i = "bivolt"  # TR sem rótulo "entrada": 'nobreak 1200va bivolt'
    ent_p = _campo(pv, r"tensao (?:de )?entrada", r"entrada")
    nome_ent, nome_sai = _tensao_nome(prod)
    if not tensoes(ent_p or "") and nome_ent:
        ent_p = nome_ent
    if ent_i:
        ti, tp = tensoes(ent_i), tensoes(ent_p or "")
        if not tp:
            c.duvida("tensão de entrada", f"item pede '{ent_i.strip()}'; ficha não informa")
        elif ("bivolt" in ti or {"115", "220"} <= ti) and not ("bivolt" in tp or {"115", "220"} <= tp):
            c.falha("tensão de entrada", f"item pede bivolt ({ent_i.strip()}); produto '{ent_p.strip()}'")
        elif ti & tp:
            c.ok("tensão de entrada", f"pede '{ent_i.strip()}', produto '{ent_p.strip()}'")
        else:
            c.falha("tensão de entrada", f"pede '{ent_i.strip()}', produto '{ent_p.strip()}'")
    # saída — crítico: GET é quase toda 115V
    # só "tensão saída" — "saida" solto casa com "quantidade tomadas saída: 4"
    sai_i = _campo(item, r"tensao (?:de )?saida", r"(?<!tomadas )\bsaida(?= (?:monovolt|bivolt|\d{3}))")
    sai_p = _campo(pv, r"tensao (?:de )?saida", r"saida")
    if not tensoes(sai_p or "") and nome_sai:
        sai_p = nome_sai
    if sai_i:
        ti, tp = tensoes(sai_i), tensoes(sai_p or "")
        if not tp:
            c.duvida("tensão de saída", f"item pede '{sai_i.strip()}'; ficha não informa")
        elif ("115" in ti and "220" in ti) and not ({"115", "220"} <= tp):
            # a spec agora vem do TR: "saída 120/220 V" é saída bivolt — produto só 115V não atende
            c.falha("tensão de saída", f"item pede saída '{sai_i.strip()}' (bivolt); produto só '{sai_p.strip()}'")
        elif ti & tp:
            c.ok("tensão de saída", f"pede '{sai_i.strip()}', produto '{sai_p.strip()}'")
        else:
            c.falha("tensão de saída", f"pede '{sai_i.strip()}', produto '{sai_p.strip()}'")
    # tomadas
    tom_i = _primeiro(r"(?:quantidade tomadas(?: saida)?\s*:\s*(?:minimo de )?|)(\d+)\s*tomadas", item) \
        or _primeiro(r"quantidade tomadas(?: saida)?\s*:\s*(?:minimo de )?(\d+)", item)
    if tom_i:
        tom_p = _primeiro(r"(\d+)\s*tomadas", pv) or _primeiro(r"(?:saidas|numero de tomadas|quantidade de tomadas)\s*:\s*0?(\d+)", pv)
        c.check_num("nº de tomadas", (tom_i, None), tom_p)
    # forma de onda
    onda = _campo(item, r"tipo onda", r"forma de onda") or ("senoidal pura" if "senoidal pura" in item else None)
    if onda and not estabilizador:
        pura = "senoidal" in onda and not re.search(r"semi|aproxima|pwm|retangular", onda)
        if pura:
            p_onda = _campo(pv, r"forma (?:da |de )?onda(?: no inversor| de saida)?", r"tipo onda")
            if not p_onda:
                c.duvida("onda senoidal pura", "item pede senoidal; ficha não informa")
            elif re.search(r"semi|aproxima|pwm|retangular|trapez", p_onda):
                c.falha("onda senoidal pura", f"item pede senoidal; produto '{p_onda.strip()}'")
            else:
                c.ok("onda senoidal pura", p_onda.strip())
    if re.search(r"dupla conversao|online", item) and not estabilizador:
        c.check_bool("online/dupla conversão", True,
                     True if re.search(r"dupla conversao: sim|online dupla conversao: sim|tecnologia: online|\bonline\b", pv) else
                     (False if re.search(r"interativ|line interactive|dupla conversao: nao", pv) else None))
    if re.search(r"baterias?\s*(?:seladas?\s*)?internas?|bateria interna", item) or "sem bateria" in prod[:150]:
        c.check_bool("bateria inclusa", True, False if "sem bateria" in prod[:150] else True,
                     "com bateria", "produto vendido sem bateria")
    # autonomia (TR: 'autonomia 15 min a plena carga'; CATMAT: 'autonomia bateria: 15 min')
    aut_i = _primeiro(r"autonomia(?: (?:da )?bateria)?\s*:?\s*(?:minima\s*(?:de\s*)?|de\s*)?(\d+)\s*min", item)
    if aut_i:
        c.check_num("autonomia (min)", (aut_i, None),
                    _primeiro(r"autonomia[^:|]{0,20}:?\s*(?:de\s*|ate\s*)?(\d+)\s*min", pv), " min")
    return c


def cmp_monitor(item, prod, specs, nome=None):
    c = Comparacao()
    pv = norm(" | ".join(f"{k}: {v}" for k, v in specs.items())) + " | " + prod
    fx, exato = (faixa(item, r"tamanho (?:da )?tela"), False)
    if not fx:
        fx, exato = polegadas_item(item)
    pol = polegadas_prod(pv) or _primeiro(r"\bmon(?:itor)?\b[^|]{0,30}?(\d{2}(?:[.,]\d)?)(?:\"| |$)", pv)
    teto = (fx[1] if fx and fx[1] else (fx[0] if fx and exato else None))
    # proporcional: "≥20"" e "20"" chegam iguais depois do norm() (≥ some), então teto fixo
    # reprovaria 24" p/ "≥20"" — 1,5x separa "superior" (24 p/ 18,5) de outra classe (49 p/ 23,8)
    if fx and pol and teto and pol > teto * 1.5:
        # superior "até certo ponto": 49" p/ item de 23,8" é outra classe de produto (achado 13/dez/2026)
        c.falha("tamanho da tela", f"pede {fmt_fx(fx)}\", produto {pol:g}\" — muito acima (outra classe)")
    elif fx and pol and fx[0] and (fx[0], round(pol, 1)) in {(24, 23.8), (24, 23.6), (22, 21.5), (19, 18.5), (32, 31.5)}:
        # só pares comerciais reais — "≥20"" some o "≥" no norm(), então tolerância genérica aceitaria 19,5" (medido 14/dez)
        # tamanho comercial: monitor "24 polegadas" é 23,8"; 21,5"≈22"; 18,5"≈19" (achado 14/dez/2026: vendedor
        # Mazer cotou AOC 23,8" p/ item 24" e o filtro reprovava)
        c.ok("tamanho da tela", f"pede {fmt_fx(fx)}\", produto {pol:g}\" (tamanho comercial equivalente)")
    elif fx:
        c.check_num("tamanho da tela", fx, pol, "\"", teto_flexivel=exato)
    if re.search(r"full ?hd|1920\s*x\s*1080|fhd", item):
        c.check_bool("resolução Full HD", True, True if re.search(r"full ?hd|1920\s*[x*]\s*1080|fhd", pv) else
                     (False if re.search(r"\bhd\b|1366|1600\s*x\s*900", pv) else None), "Full HD", "não é Full HD")
    # painel: só VALORES da ficha + nome — a Mazer tem a CHAVE "Tecnologia de Tela IPS/WVA" em toda ficha e
    # "ips" na chave fazia todo monitor passar (15/dez/2026: AOC 24B3HMF2 VA saía ✅ p/ item IPS). Valor
    # "Sim"/"Não" dessa chave vira marcador próprio. Nunca o "texto" (página inteira: repete a chave e
    # traz produtos relacionados).
    pp = nome if nome is not None else prod
    for k, v in specs.items():
        k, v = norm(k), norm(v)
        if re.search(r"ips\s*/\s*wva", k) and v.strip() in ("sim", "nao"):
            v = "ips" if v.strip() == "sim" else "naoipswva"
        pp += " | " + v
    estreito = bool(re.search(r"\btn\b", pp)) or ("naoipswva" in pp and not re.search(r"\b(?:ips|w?va|mva|pls|ads)\b", pp))
    # "IPS, VA ou equivalente" / "IPS ou VA" / "IPS/VA": VA é aceito → vale a classe ângulo amplo (achado
    # 15/dez/2026 ao corrigir a chave IPS/WVA: CAU-PE L18 e Capitania L499 reprovariam VA)
    ips_alt = bool(re.search(r"\bips\b[^;.]{0,12}(?:\bou\b|/|,)\s*(?:(?:tecnologia|painel)\s+)?(?:w?va|pls|ads|equivalente|similar)\b", item))
    c.check_bool("painel IPS", "ips" in item and not ips_alt, True if re.search(r"\bips\b", pp) else
                 (False if re.search(r"\bva\b", pp) or estreito else None))
    if re.search(r"\bva\b", item) and "ips" not in item and not re.search(r"va ou|ou equivalente|ou compat|ou superior|ou similar|/\s*va|va\s*/", item) \
            and re.search(r"\boled\b|\btn\b", pv):
        # item pede painel VA sem alternativa: OLED/TN é outra tecnologia (IPS segue aceito como superior) — 13/dez/2026
        c.falha("painel VA", "produto é OLED/TN")
    # TR pede WVA (nome Dell p/ ângulo amplo) ou equivalente: IPS/VA/PLS/ADS atendem, TN não —
    # desclassificação 15/dez/2026 (SKUL SM2155MSW TN 160°/120° saía ✅: "wva" não casava \bva\b)
    if ips_alt or re.search(r"\bwva\b|angulo amplo|wide view", item):
        c.check_bool("painel ângulo amplo (IPS/VA)", True,
                     True if not estreito and re.search(r"\b(?:ips|w?va|mva|pls|ads)\b", pp) else (False if estreito else None),
                     "painel de ângulo amplo", "painel TN (ou ficha diz não IPS/WVA)")
    ang_rx = r"angulo de (?:visao|visualizacao)([^|;]{0,40})"
    # sem rótulo: "178°" / "178°/178°" / "170/160" solto no TR (Osasco, Cotação L103) — par H/V ou
    # número único 170–180, p/ não pegar resolução/brilho/tensão
    m = re.search(ang_rx, item)
    if m:
        ang_i = [int(x) for x in re.findall(r"\d{3}", m.group(1)) if 100 <= int(x) <= 180]
    else:
        mi = re.search(r"\b(1[2-8]\d)(?:o|\s*graus)?\s*(?:\(?[hv]\)?\s*)?/\s*(1[2-8]\d)(?![\dvwh]|[.,]\d)", item)
        ang_i = [int(x) for x in mi.groups()] if mi else \
            [int(x) for x in re.findall(r"\b(17\d|180)(?:o|\s*graus)?(?![\d.,x])", item)]
    if ang_i:  # H e V: vale o menor dos dois, nos dois lados
        mp = re.search(ang_rx, pv)
        if mp:
            # número solto (ou "h170/v160"): texto de marketing da Mazer cola "24ba85" e "srgb de 99%"
            # logo após o rótulo (medido 15/dez/2026)
            ang_p = [int(x) for x in re.findall(r"(?<![a-gi-uw-z\d])(\d{2,3})(?![\d%])", mp.group(1)[:25])
                     if 80 <= int(x) <= 180]
        else:
            # produto sem rótulo: só par com "°/º" na ficha original — norm() apaga o "°" e aí qualquer
            # "135/85" de outra spec virava ângulo (medido 15/dez: LG IPS saía "85°")
            raw = " | ".join(str(v) for v in specs.values())
            mp = re.search(r"\b(1[2-8]\d)\s*[°º]\s*(?:\(?[hv]\)?\s*)?/\s*(\d{2,3})\s*[°º]", raw)
            ang_p = [int(x) for x in mp.groups() if int(x) <= 180] if mp else []
        # meia-abertura (89/89/89/89 = 178°); "~180 (h:89 v:89)" traz os dois → fica só o total
        ang_p = [x for x in ang_p if x > 90] or [2 * x for x in ang_p]
        c.check_num("ângulo de visão", (min(ang_i), None), min(ang_p) if ang_p else None, "°")
    if re.search(r"luz azul|blue ?light", item):
        # ausência não se prova pela ficha: sem menção vira dúvida (parecer exigiu comprovação documental)
        c.check_bool("redução de luz azul", True,
                     True if re.search(r"luz azul|low ?blue|blue ?light|eye ?saver|comfortview", pv) else None)
    c.check_bool("entrada HDMI", "hdmi" in item, True if "hdmi" in pv else None)
    if re.search(r"\bvga\b|d-sub", item):
        c.check_bool("entrada VGA", True, False if re.search(r"(?:conexoes |entrada )?vga\s*:\s*nao", pv) else
                     (True if re.search(r"\bvga\b|d-sub", pv) else None), "tem VGA", "não tem VGA")
    ms_i = _primeiro(r"(\d+(?:[.,]\d+)?)\s*ms\b", item)
    if ms_i:
        c.check_num("tempo de resposta (ms)", (None, ms_i),
                    _primeiro(r"tempo de resposta\s*:?\s*(?:de\s*)?(?:ate\s*)?(\d+(?:[.,]\d+)?)\s*ms", pv), " ms")
    if re.search(r"displayport|\bdp\b", item):
        c.check_bool("entrada DisplayPort", True, True if re.search(r"displayport|\bdp\b", pv) else None)
    elif re.search(r"conexao d\s*$|conexao d\b(?!-?sub|isplay)", item):
        c.duvida("2ª conexão ('CONEXAO D…')", "descrição cortada no PNCP — D-SUB (VGA) ou DisplayPort? ver TR")
    # USB-C só é exigido se o item pede dock/PD ou cita USB-C fora de lista de alternativas ("HDMI/DP/USB-C")
    usbc_alt = re.search(r"(?:hdmi|\bdp\b|displayport|vga)\s*/\s*(?:[\w-]+\s*/\s*)?(?:usb-?c|type-?c)", item)
    if re.search(r"\bdock|power delivery|\bpd\b", item) or (re.search(r"usb-?c|type-?c", item) and not usbc_alt):
        c.check_bool("USB-C / dock", True, True if re.search(r"usb-?c|type-?c|tipo c|thunderbolt|\bdock", pv) else False,
                     "tem USB-C", "sem USB-C/dock")
    if re.search(r"camera|webcam", item):
        c.check_bool("câmera integrada", True, True if re.search(r"camera|webcam", pv) else False, "com câmera", "sem câmera")
    # "altura" sozinho casa com 'Altura (bruto) [m]' (dimensão da caixa) — exigir o ajuste em si
    aj_alt = r"ajuste (?:de )?altura|regulagem de altura|altura ajust|height adjust|\bhas\b|pivot"
    if "altura" in item:
        c.check_bool("ajuste de altura", True, False if re.search(r"ajuste de altura\s*:\s*nao", pv) else
                     (True if re.search(aj_alt, pv) else None))
    if "rotacao" in item:
        c.check_bool("ajuste de rotação/pivot", True, True if re.search(r"pivot|rotac|giro", pv) else None)
    return c


def cmp_ssd(item, prod, specs):
    c = Comparacao()
    pv = norm(" | ".join(f"{k}: {v}" for k, v in specs.items())) + " | " + prod
    cap_i = _primeiro(r"capacidade(?: memoria)?\s*:\s*(\d+(?:[.,]\d+)?)", item)
    if re.search(r"capacidade[^,]{0,12}tb", item) and cap_i:
        cap_i *= 1000
    if cap_i is None:  # TR em texto livre: '480 GB' ('6 Gb/s' é velocidade, não capacidade)
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(tb|gb)\b(?!/s)", item)
        if m:
            cap_i = num(m.group(1)) * (1000 if m.group(2) == "tb" else 1)
    cap_p = None
    m = re.search(r"capacidade[^:]*:\s*(\d+(?:[.,]\d+)?)\s*(tb|gb)", pv) or re.search(r"(\d+(?:[.,]\d+)?)\s*(tb|gb)\b(?!/s)", pv)
    if m:
        cap_p = num(m.group(1)) * (1000 if m.group(2) == "tb" else 1)
    if cap_i:
        # mínimo é mínimo: TR pede 500 GB, 480 GB falha (sem a tolerância de -6% de antes)
        c.check_num("capacidade (GB)", (cap_i, None), cap_p, " GB")
    # tipo do produto antes de tudo: pen drive ≠ SSD ≠ cartão ≠ memória RAM
    def tipo(t):
        if re.search(r"pen ?drive|memoria portatil", t):
            return "pen drive"
        if re.search(r"cartao|micro ?sd", t[:80]):
            return "cartão de memória"
        # TR resumido da Cotação começa com "RAM DDR4 8GB…" (sem a palavra "memória")
        if re.search(r"memoria ram|\bmem(?:oria)?\b[^|]{0,40}ddr\d|^\s*ddr\d|^\s*ram\b[^|]{0,10}ddr\d", t):
            return "memória RAM"
        if re.search(r"\bssd\b|unidade disco|disco ssd", t):
            return "SSD"
        return None
    ti, tp = tipo(item), tipo(prod) or tipo(pv)
    if ti:
        c.check_bool(f"tipo: {ti}", True, None if tp is None else tp == ti, ti, f"produto é {tp}")
    eh_ram = ti == "memória RAM"
    if eh_ram:
        ddr_i = re.search(r"ddr(\d)", item)
        ddr_p = re.search(r"ddr(\d)", pv)
        if ddr_i:
            c.check_bool(f"padrão DDR{ddr_i.group(1)}", True, (ddr_p.group(1) == ddr_i.group(1)) if ddr_p else None,
                         f"DDR{ddr_p.group(1) if ddr_p else ''}", f"produto DDR{ddr_p.group(1) if ddr_p else '?'}")
        mhz_i = _primeiro(r"(\d{4})\s*mhz", item)
        if mhz_i:
            c.check_num("frequência (MHz)", (mhz_i, None), _primeiro(r"(\d{4})\s*mhz", pv), " MHz")
        if "microcomputador" in item or "udimm" in item or "desktop" in item:
            # 288 pinos (DDR4) / 240 pinos (DDR3) = módulo de desktop; SODIMM é 260/204
            # ficha estruturada primeiro (texto de marketing cita "PC ou notebook" em memória de desktop)
            sp = norm(" | ".join(f"{k}: {v}" for k, v in specs.items()))
            nome = prod[:120]
            if re.search(r"so-?dimm|para\s*:\s*notebook|compatibilidade\s*:\s*notebook|pinagem\s*:\s*(?:260|204)\b", sp):
                fmt = False
            elif re.search(r"udimm|para\s*:\s*desktop|compatibilidade\s*:\s*desktop|pinagem\s*:\s*(?:288|240)\b", sp):
                fmt = True
            elif re.search(r"so-?dimm|notebook|laptop", nome):
                fmt = False
            else:
                fmt = True if re.search(r"desktop|udimm", nome) else None
            c.check_bool("formato desktop (não SODIMM)", True, fmt)
            # "On-Die ECC" é recurso de todo DDR5 de desktop — não é pedido de memória ECC de servidor
            item_ecc = re.search(r"\becc\b|servidor|rdimm|registrad", re.sub(r"on-?die ecc", "", item))
            if not item_ecc and re.search(r"\becc\b|servidor|rdimm|registered", prod[:160]):
                c.falha("memória de desktop (não servidor)", "produto é memória de servidor (ECC/RDIMM)")
        return c
    if ti == "cartão de memória":
        return c
    # velocidades sequenciais (TR: 'leitura mín. 500 MB/s, gravação 450 MB/s') — vale p/ pen drive
    # também (achado 13/dez/2026: PD589 "leitura 10MB/s" passava como ✅ p/ item "leitura ≥100MB/s")
    for rot, nome in (("leitura", "leitura (MB/s)"), ("gravacao", "gravação (MB/s)")):
        v_i = _primeiro(rot + r"\s*(?:min\.?\s*|minima\s*(?:de\s*)?)?(\d[\d.]*)\s*mb/s", item)
        if v_i:
            rp = "(?:gravacao|escrita|write)" if rot == "gravacao" else "(?:leitura|read)"  # "ESCRITA 400MB/S" (achado 13/dez)
            v_p = _primeiro(rp + r"[^:|]{0,30}:\s*(?:ate\s*)?(\d[\d.]*)\s*mb", pv) or _primeiro(rp + r"\s*(?:de\s*)?(?:ate\s*)?(\d[\d.]*)\s*mb", pv)
            c.check_num(nome, (v_i, None), v_p, " MB/s")
    if ti == "pen drive":
        return c
    if re.search(r"\btlc\b|\bmlc\b", item):
        c.check_bool("NAND TLC/MLC (sem QLC)", True, False if re.search(r"\bqlc\b", pv) else
                     (True if re.search(r"\btlc\b|\bmlc\b", pv) else None), "TLC/MLC", "produto é QLC")
    tbw_i = _primeiro(r"(\d[\d.]*)\s*tbw", item)
    if tbw_i:
        c.check_num("durabilidade (TBW)", (tbw_i, None), _primeiro(r"(\d[\d.]*)\s*tbw", pv) or _primeiro(r"tbw[^:|]*:\s*(\d[\d.]*)", pv), " TBW")
    if re.search(r"case externo|gaveta|enclosure|com case", item):
        c.check_bool("acompanha case externo", True, True if re.search(r"\bcase\b|enclosure|gaveta|externo", pv) else False,
                     "com case", "SSD avulso, sem case externo")
    # SSD
    if re.search(r"nvme|pcie|m\.?2|22 x 80|2280", item):
        c.check_bool("interface NVMe/M.2", True, True if re.search(r"nvme|pcie", pv) else (False if "sata" in pv else None), "NVMe", "produto é SATA")
        # comprimento M.2: 2242/2230 não encaixa em slot 2280 (amostra cega 13/dez/2026)
        comp_i, comp_p = re.search(r"\b22(30|42|60|80|110)\b", item), re.search(r"\b22(30|42|60|80|110)\b", pv)
        if comp_i and comp_p and comp_i.group(1) != comp_p.group(1):
            c.falha("formato M.2", f"item pede M.2 22{comp_i.group(1)}; produto 22{comp_p.group(1)}")
    elif re.search(r"sata|2,5", item):
        c.check_bool("SATA 2,5\"", True, True if re.search(r"sata", pv) and not re.search(r"m\.?2|nvme", pv) else
                     (False if re.search(r"nvme|m\.?2 ?2280", pv) else None), "SATA 2,5\"", "produto é M.2/NVMe")
    return c


def cmp_teclado_mouse(item, prod, specs):
    c = Comparacao()
    pv = norm(" | ".join(f"{k}: {v}" for k, v in specs.items())) + " | " + prod
    quer_kit = bool(re.search(r"teclado e mouse|teclado\s*\+\s*mouse|kit", item))
    quer_mouse = not quer_kit and item.lstrip().startswith("mouse")
    # nome do produto vem no FIM de pv — ficha longa empurrava "KIT ..." pra fora dos 120 chars (achado 14/dez/2026)
    p_kit = bool(re.search(r"kit|tec\s*\+\s*mou|teclado e mouse|combo", pv[:120] + " " + prod[:120]))
    p_mouse = pv.lstrip().startswith("mouse") or bool(re.match(r"\s*mouse", prod))
    if quer_kit:
        c.check_bool("é kit teclado + mouse", True, p_kit, "kit", "produto não é kit")
    elif quer_mouse:
        c.check_bool("é mouse", True, p_mouse and not p_kit, "mouse", "produto não é mouse avulso")
    else:
        # kit teclado+mouse entrega o teclado pedido
        c.check_bool("é teclado", True, not p_mouse or p_kit, "teclado" + (" (kit)" if p_kit else ""), "produto não é teclado")
        if not re.search(r"numeric", item) and re.search(r"numeric", pv[:200]):
            c.falha("teclado completo", "produto é teclado numérico avulso")
    if "membrana" in item and re.search(r"mecanic", pv):
        c.falha("teclado de membrana", "produto é teclado mecânico")
    if re.search(r"ampliad|alto contraste|baixa visao", item):
        c.check_bool("teclado ampliado / alto contraste", True,
                     True if re.search(r"ampliad|alto contraste|baixa visao", pv) else False, "ampliado", "teclado comum")
    if re.search(r"\bpret[oa]\b", item) and not re.search(r"letras pretas|teclas? pretas", item):
        c.check_bool("cor preta", True, True if re.search(r"\bpret[oa]\b|\bpt\b|black|\bbk\b", pv) else None)
    elif re.search(r"\bbranc[oa]\b", item) and not re.search(r"letras brancas|teclas? brancas", item):
        # achado 13/dez/2026: só a cor preta era checada — teclado preto passava como ✅ p/ item branco
        c.check_bool("cor branca", True, True if re.search(r"\bbranc[oa]\b|white|\bwh\b", pv) else
                     (False if re.search(r"\bpret[oa]\b|black|\bbk\b|\bpt\b", pv) else None), "branco", "produto é preto")
    dpi_i = _primeiro(r"(\d[\d.]*)\s*dpi", item)
    if dpi_i:
        dpis = [num(x) for x in re.findall(r"(\d[\d.]*)\s*dpi", pv)] + \
               [num(x) for x in re.findall(r"dpi[^:|]{0,12}:\s*(\d[\d.]*)", pv)]
        c.check_num("resolução (DPI)", (dpi_i, None), max(dpis) if dpis else None, " DPI")
    bot_i = _primeiro(r"(\d+)\s*botoes", item)
    if bot_i:
        c.check_num("nº de botões", (bot_i, None),
                    _primeiro(r"(?:numero de |qtde )?botoes\s*:\s*(\d+)", pv) or _primeiro(r"(\d+)\s*botoes", pv))
    if re.search(r"conectividade: com fio|\bcom fio\b", item):
        c.check_bool("com fio (USB)", True, False if re.search(r"sem fio|s/fio|wireless|bluetooth|2\.4 ?ghz", pv) else True,
                     "com fio", "produto é sem fio")
    elif re.search(r"sem fio|wireless", item):
        c.check_bool("sem fio", True, True if re.search(r"sem fio|s/fio|wireless|2\.4 ?ghz|bluetooth", pv) else False, "sem fio", "produto é com fio")
    if re.search(r"bluetooth", item) and not re.search(r"2[.,]4\s*ghz|receptor|dongle|ou bluetooth|bluetooth ou|ou usb", item):
        c.check_bool("Bluetooth", True, True if re.search(r"bluetooth|\bbt\b|multi ?mode|multi-?device", pv) else False,
                     "Bluetooth", "produto só USB/2.4GHz")
    if "usb" in item:
        c.check_bool("conector USB", True, True if "usb" in pv else None)
    if "abnt" in item:
        c.check_bool("padrão ABNT2", True, True if "abnt" in pv else None)
    if "vertical" in item:
        c.check_bool("mouse vertical", True, True if "vertical" in pv else False, "vertical", "não é vertical")
    if re.search(r"sensor: laser|\blaser\b", item) and not re.search(r"optic[oa]?\s*(?:/|ou)\s*laser|laser\s*(?:/|ou)\s*optic", item):  # "mouse padrão laser" (amostra cega 13/dez/2026)
        c.check_bool("sensor laser", True, True if "laser" in pv else (False if re.search(r"optic|led", pv) else None), "laser", "sensor óptico/LED")
    return c


def cmp_projetor(item, prod, specs):
    c = Comparacao()
    pv = norm(" | ".join(f"{k}: {v}" for k, v in specs.items())) + " | " + prod
    lum_i = _primeiro(r"luminosidade minima\s*:\s*(\d+(?:[.,]\d+)?)", item) or _primeiro(r"(\d[\d.]*)\s*(?:ansi )?lumens", item)
    lum_p = _primeiro(r"(?:ansi lumens|brilho|lumens)\s*:\s*(\d[\d.]*)", pv) or _primeiro(r"(\d[\d.]{2,})\s*(?:ansi )?(?:lumens|lm)", pv)
    if lum_i:
        c.check_num("luminosidade (lúmens)", (lum_i, None), lum_p, " lm")
        if lum_p and "ansi" not in pv:
            c.duvida("lúmens ANSI", "ficha não diz se o brilho é ANSI (TR costuma exigir ANSI)")
    m = re.search(r"resolucao\s*:\s*(\d[\d.]*)\s*x\s*(\d[\d.]*)", item)
    if m:
        need = num(m.group(1)) * num(m.group(2))
        mp = re.search(r"(\d{3,4})\s*[x*]\s*(\d{3,4})", pv)
        have = num(mp.group(1)) * num(mp.group(2)) if mp else None
        c.check_num("resolução nativa (pixels)", (need, None), have)
    ctr_i = _primeiro(r"contraste minimo\s*:\s*(\d[\d.]*)", item)
    if ctr_i:
        c.check_num("contraste", (ctr_i, None), _primeiro(r"contraste\s*:?\s*(\d[\d.]*)\s*:\s*1", pv))
    for porta in ("hdmi", "vga", "rj45", "wi-fi"):
        rx = {"vga": r"vga|d-sub", "wi-fi": r"wi-?fi|wireless", "rj45": r"rj45|lan|ethernet"}.get(porta, porta)
        if re.search({"vga": r"vga|d-sub15", "wi-fi": r"wi-?fi", "rj45": r"rj45"}.get(porta, porta), item):
            c.check_bool(f"entrada {porta.upper()}", True, True if re.search(rx, pv) else None)
    tec = re.search(r"tipo tecnologia\s*:\s*(lcd|dlp)", item)
    if tec:
        c.check_bool(f"tecnologia {tec.group(1).upper()}", True,
                     True if tec.group(1) in pv else (False if re.search(r"\b(lcd|dlp)\b", pv) else None),
                     tec.group(1).upper(), "tecnologia diferente")
    if "interativo" in item:
        c.check_bool("projetor interativo", True, True if "interativ" in pv else None)
    return c


def nucleos_cpu(pv: str):
    """Núcleos a partir da ficha: '6P+4E' (Intel híbrido) = 10, '6P+8E+2LPE' = 16, '2NU' = 2,
    '8 nucleos'/'8 cores'. Nunca deduz pelo nome do modelo (i5/i7 não diz quantos núcleos)."""
    m = re.search(r"(\d+)p\s*\+\s*(\d+)e(?:\s*\+\s*(\d+)lpe)?", pv)
    if m:
        return float(int(m.group(1)) + int(m.group(2)) + int(m.group(3) or 0))
    m = re.search(r"(\d+)\s*nu\b|(\d+)\s*(?:nucleos|cores)\b", pv)
    if m:
        return float(m.group(1) or m.group(2))
    return None


def cmp_computador(item, prod, specs, notebook=False):
    c = Comparacao()
    pv = norm(" | ".join(f"{k}: {v}" for k, v in specs.items())) + " | " + prod
    ram_i = faixa(item, r"memoria ram") or faixa_depois(item, r"\bram", r"gb") \
        or faixa_antes(item, r"gb\s*(?:de\s*)?(?:ram|ddr\d|lpddr)")
    ram_p = _primeiro(r"(?:memoria(?: ram)?|ram)\s*:?\s*(\d+)\s*gb", pv) or _primeiro(r"(\d+)\s*gb(?: de)? (?:ram|memoria|ddr)", pv) \
        or _primeiro(r"\b(?:i[3579]|ryzen \d)[^,|]{0,15},\s*(\d+)\s*,", pv)
    c.check_num("memória RAM (GB)", ram_i, ram_p, " GB", teto_flexivel=True)
    ssd_i = faixa(item, r"armazenamento ssd") or faixa_depois(item, r"ssd\s*(?:(?:nvme|m\.2|sata|pcie)\s*)*", r"(?:gb|tb)")
    if ssd_i and re.search(r"ssd[^,]{0,25}\btb\b", item) and not re.search(r"armazenamento ssd", item):
        ssd_i = tuple(None if v is None else v * 1000 for v in ssd_i)
    if ssd_i:
        ssd_p = None
        m = re.search(r"ssd\s*:?\s*(?:de\s*)?(\d+(?:[.,]\d+)?)\s*(tb|gb)", pv) or re.search(r"(\d+(?:[.,]\d+)?)\s*(tb|gb)\s*(?:ssd|nvme|sata)", pv) \
            or re.search(r"\b(?:i[3579]|ryzen \d)[^,|]{0,15},\s*\d+\s*,\s*(\d+)()", pv)
        if m:
            ssd_p = num(m.group(1)) * (1000 if m.group(2) == "tb" else 1)
        c.check_num("SSD (GB)", ssd_i, ssd_p, " GB", teto_flexivel=True)
    # família do processador: TR "Intel Core i5" -> AMD não atende; "ou superior/equivalente" -> AMD vira '?'
    cpu = re.search(r"core i(\d)", item)
    if cpu:
        n = int(cpu.group(1))
        equiv = bool(re.search(r"ou superior|equivalente|similar", item))
        mp = re.search(r"core i(\d)", pv)
        if re.search(r"\bamd\b|ryzen", pv[:400] + prod[:150]) and not mp:
            (c.duvida if equiv else c.falha)("processador", f"TR pede Intel Core i{n}; produto é AMD"
                                             + (" — confirmar equivalência" if equiv else ""))
        elif mp:
            c.check_num("processador (Core i)", (n, None), float(mp.group(1)))
        elif re.search(r"core ultra", pv):
            c.ok("processador", "Intel Core Ultra (geração posterior ao Core i)")
        else:
            c.duvida("processador", f"TR pede Intel Core i{n}; ficha não identifica o processador")
    nuc_i = faixa(item, r"nucleos por processador") or faixa_antes(item, r"nucleos")
    if nuc_i:
        nuc_p = nucleos_cpu(pv)
        if nuc_p is None:
            c.duvida("núcleos do processador", f"item pede {fmt_fx(nuc_i)}; ficha só traz o modelo da CPU — conferir no site do fabricante")
        else:
            c.check_num("núcleos do processador", nuc_i, nuc_p, teto_flexivel=True)
    if notebook:
        tela_i, exato = (faixa(item, r"tela:"), False)  # só CATMAT "tela: superior a 14"; texto do TR vai pra polegadas_item
        if not tela_i:
            tela_i, exato = polegadas_item(item)
        c.check_num("tela (pol)", tela_i, polegadas_prod(pv)
                    or _primeiro(r"(1[0-8](?:[.,]\d)?)\s+(?:wuxga|fhd|full ?hd|hd|wxga|2\.?\dk|qhd|ips|led|oled|tn)", pv), "\"",
                    teto_flexivel=exato)
    if re.search(r"wuxga|1920\s*x\s*1200", item):
        c.check_bool("resolução WUXGA (1920x1200)", True, True if re.search(r"wuxga|1920\s*x\s*1200", pv) else
                     (False if re.search(r"1920\s*x\s*1080|full ?hd|fhd|\bhd\b|1366", pv) else None), "WUXGA", "produto é Full HD/HD")
    elif notebook and re.search(r"full ?hd|fhd|1920\s*x\s*1080", item):
        c.check_bool("resolução Full HD", True, True if re.search(r"full ?hd|fhd|1920\s*x\s*1[02]80|wuxga", pv) else
                     (False if re.search(r"\bhd\b|1366", pv) else None), "Full HD", "não é Full HD")
    nits_i = _primeiro(r"(\d+)\s*nits", item)
    if nits_i:
        c.check_num("brilho (nits)", (nits_i, None), _primeiro(r"(\d+)\s*nits", pv) or _primeiro(r"brilho\s*:\s*(\d+)", pv), " nits")
    if re.search(r"sistema operacional: proprietario|so proprietario|windows", item):
        c.check_bool("Windows (SO proprietário)", True, True if "windows" in pv else (False if re.search(r"linux|lnx|sem sistema|free ?dos|chromebook|chrome ?os", pv) else None),
                     "Windows", "produto vem com Linux/sem Windows")
    if re.search(r"windows 1\d pro\b", item):
        c.check_bool("Windows Pro", True, True if re.search(r"windows 1\d pro|windows 1\d professional", pv) else
                     (False if re.search(r"windows 1\d home", pv) else None), "Pro", "produto vem com Windows Home")
    if re.search(r"gpu dedicada|placa de video dedicada|video dedicad|vram", item):
        c.check_bool("placa de vídeo dedicada", True, False if re.search(r"(?:placa de video )?dedicada\s*:\s*nao", pv) else
                     (True if re.search(r"dedicada\s*:\s*sim|\brtx\b|geforce|radeon rx|\bgddr\d", pv) else None))
    if not notebook and re.search(r"\bmonitor\b", item):
        # computador COM monitor: produto avulso sem monitor -> cotar monitor à parte (vendedor confirma)
        c.check_bool("monitor junto", True, True if re.search(r"\bmonitor\b", prod[:120]) else None, "kit com monitor", "")
    if re.search(r"teclado e mouse", item):
        c.check_bool("teclado e mouse inclusos", True, True if re.search(
            r"(?:acompanha|inclui|inclusos?|com)\s+(?:kit\s+)?teclado|embalagem[^|]{0,80}teclado|\+\s*teclado", pv) else None)
    if not notebook and re.search(r"gabinete:? ?(?:slim|sff|mini)", item):  # "IdeaPad Slim" em TR de notebook não é gabinete
        c.check_bool("gabinete slim/SFF", True, True if re.search(r"slim|\bsff\b|small form|\bmini\b|\btiny\b|compacto", pv) else None)
    return c


def cmp_tablet(item, prod, specs):
    c = Comparacao()
    pv = norm(" | ".join(f"{k}: {v}" for k, v in specs.items())) + " | " + prod
    fx, exato = (faixa(item, r"tela:"), False)  # só CATMAT "tela: superior a 14"; texto do TR vai pra polegadas_item
    if not fx:
        fx, exato = polegadas_item(item)
    c.check_num("tela (pol)", fx, polegadas_prod(pv) or _primeiro(r"\btbl\b[^|]*?(\d{1,2})\s", pv), "\"", teto_flexivel=exato)
    ram_i = faixa(item, r"memoria ram") or faixa_depois(item, r"\bram", r"gb") or faixa_antes(item, r"gb\s*(?:de\s*)?ram")
    c.check_num("RAM (GB)", ram_i, _primeiro(r"(?:memoria ram|ram|memoria)\s*:?\s*(\d+)\s*gb", pv), " GB")
    if re.search(r"\bs ?pen\b|caneta|stylus", item):
        c.check_bool("caneta (S Pen) inclusa", True, True if re.search(r"\bs ?pen\b|caneta|stylus", pv) else False,
                     "caneta inclusa", "sem caneta")
    mah_i = _primeiro(r"(\d[\d.]*)\s*mah", item)
    if mah_i:
        c.check_num("bateria (mAh)", (mah_i, None), _primeiro(r"(\d[\d.]*)\s*mah", pv), " mAh")
    c.check_num("armazenamento (GB)", faixa(item, r"armazenamento interno"), _primeiro(r"(?:armazenamento|memoria interna)[^:]*:\s*(\d+)\s*gb", pv) or _primeiro(r"(\d+)\s*gb", pv), " GB")
    if "5g" in item:
        c.check_bool("5G", True, True if "5g" in pv else (False if "4g" in pv else None), "5G", "produto é 4G")
    elif "4g" in item:
        # 'Conexão 4G: Não' também contém "4g" — o "não" da ficha decide
        c.check_bool("4G", True, False if re.search(r"(?:conexao )?4g\s*:\s*nao", pv) else
                     (True if re.search(r"4g|lte", pv) else None), "4G", "produto sem 4G")
    if "chip m2" in item:
        c.falha("processador Apple M2", "item é iPad (chip M2) — nenhum fornecedor de periférico atende")
    return c


def cmp_generico(item, prod, specs):
    c = Comparacao()
    pv = norm(" | ".join(f"{k}: {v}" for k, v in specs.items())) + " | " + prod
    if "usb" in item:
        # produto que se declara P2/P3 (sem USB) reprova quando o item exige USB sem alternativa
        # (achado 13/dez/2026: "Headset Conexão p2" virava só dúvida e travava a escolha do ✅ caro)
        alt = re.search(r"usb ou|ou usb|p2 ou|ou (?:2x ?)?p2|2x ?p2|p3 ou|ou p3|3[.,]5 ?mm ou", item)
        so_p2 = re.search(r"\bp2\b|\bp3\b|3[.,]5 ?mm", pv) and "usb" not in pv
        c.check_bool("conexão USB", True, True if "usb" in pv else (False if so_p2 and not alt else None),
                     "USB", "produto é P2/P3 (sem USB)")
    elif re.search(r"\bp2\b|\bp3\b|3[.,]5 ?mm", item):
        # espelho do caso USB: item pede P2/P3 sem alternativa USB -> headset só USB não atende
        so_usb = "usb" in pv and not re.search(r"\bp2\b|\bp3\b|3[.,]5 ?mm|adaptador", pv)
        c.check_bool("conexão P2/P3", True, True if re.search(r"\bp2\b|\bp3\b|3[.,]5 ?mm", pv) else (False if so_usb else None),
                     "P2/P3", "produto é só USB")
        if re.search(r"\bp3\b|trrs|4 polos", item) and not re.search(r"\bp3\b|trrs|4 polos|plugue unico|conector unico", pv):
            # P3 = plugue único TRRS; "P2" no nome pode ser 2 plugues (fone + mic) — vendedor confirma
            c.duvida("plugue P3 (TRRS único)", "item pede P3/TRRS; produto diz P2 — confirmar se é plugue único")
    if "microfone" in item:
        c.check_bool("microfone", True, True if re.search(r"microfone|mic\b", pv) else None)
    if re.search(r"1080|full ?hd", item):
        c.check_bool("resolução 1080p", True, True if re.search(r"1080|full ?hd|fhd", pv) else (False if "720" in pv else None))
    w = _primeiro(r"potencia\s*:\s*(\d+)\s*w", item)
    if w:
        c.check_num("potência (W RMS)", (w, None), _primeiro(r"(\d+)\s*w(?:atts)?\s*rms", pv) or _primeiro(r"potencia[^:]*:\s*(\d+)\s*w", pv), " W")
    return c


def cmp_impressora(item, prod, specs):
    c = Comparacao()
    pv = norm(" | ".join(f"{k}: {v}" for k, v in specs.items())) + " | " + prod
    if "multifuncional" in item:
        c.check_bool("multifuncional", True, True if "multifuncional" in pv else False, "multifuncional", "impressora simples")
    if "laser" in item:
        c.check_bool("laser", True, True if "laser" in pv else (False if re.search(r"tanque|jato", pv) else None), "laser", "não é laser")
    col = _primeiro(r"velocidade impressao colorida\s*:\s*(\d+)", item)
    if col:
        c.check_bool("impressão colorida", True, True if re.search(r"color", pv) else (False if re.search(r"mono", pv) else None), "colorida", "monocromática")
    ppm = _primeiro(r"velocidade impressao preto e branco\s*:\s*(\d+)", item)
    if ppm:
        c.check_num("velocidade (ppm)", (ppm, None), _primeiro(r"(\d+)\s*ppm", pv), " ppm")
    if "ethernet" in item or "rede" in item:
        c.check_bool("rede ethernet", True, True if re.search(r"ethernet|rede|rj45|lan", pv) else None)
    if "wireless" in item or "wi-fi" in item:
        c.check_bool("wi-fi", True, True if re.search(r"wi-?fi|wireless", pv) else None)
    return c


def garantia_meses(t: str):
    m = re.search(r"garantia[^:|]{0,30}:\s*(\d+)\s*(anos?|meses)", t) or \
        re.search(r"garantia\s*(?:limitada\s*)?(?:de\s*)?(\d+)\s*(anos?|meses)", t)
    if not m:
        return None
    return float(m.group(1)) * (12 if m.group(2).startswith("ano") else 1)


def check_garantia(c: Comparacao, item: str, pv: str):
    """Garantia pedida no TR ('garantia mín. 36 meses', 'garantia on-site 12 meses', 'garantia 2 anos';
    CATMAT 'garantia on site: superior a 36'). Ficha sem prazo de garantia -> '?' (vendedor declara)."""
    m = re.search(r"garantia\s*(?:minima?\s*(?:de\s*)?|min\.?\s*)?(on-?\s?site\s*)?:?\s*(superior a\s*|acima de\s*|de\s*)?(\d+)\s*(anos?|meses)?", item)
    if m:
        meses = float(m.group(3)) * (12 if (m.group(4) or "").startswith("ano") else 1)
        acima = (m.group(2) or "").strip() in ("superior a", "acima de")  # "acima de 36" = mais que 36
        c.check_num("garantia (meses)", (meses + (0.001 if acima else 0), None), garantia_meses(pv), " meses")
    if re.search(r"garantia[^.;,]{0,15}on-?\s?site", item):
        c.check_bool("garantia on-site", True, True if re.search(r"on-?\s?site", pv) else None,
                     "on-site", "")


def comparar(categoria: str, item_desc: str, produto: dict) -> Comparacao:
    c = _comparar(categoria, item_desc, produto)
    item = norm(item_desc)
    pv = norm(" | ".join(f"{k}: {v}" for k, v in (produto.get("specs") or {}).items())) + " | " + \
        norm(produto.get("texto") or produto.get("nome"))
    check_garantia(c, item, pv)
    return c


def _comparar(categoria: str, item_desc: str, produto: dict) -> Comparacao:
    item = norm(item_desc)
    prod = norm(produto.get("texto") or produto.get("nome"))
    specs = produto.get("specs") or {}
    if categoria == "Nobreak":
        return cmp_nobreak(item, prod, specs)
    if categoria == "Estabilizador":
        return cmp_nobreak(item, prod, specs, estabilizador=True)
    if categoria == "Monitor":
        return cmp_monitor(item, prod, specs, nome=norm(produto.get("nome")))
    if categoria == "Armazenamento":
        return cmp_ssd(item, prod, specs)
    if categoria == "Teclado/Mouse":
        return cmp_teclado_mouse(item, prod, specs)
    if categoria == "Projetor":
        return cmp_projetor(item, prod, specs)
    if categoria == "Computador":
        return cmp_computador(item, prod, specs)
    if categoria == "Notebook":
        return cmp_computador(item, prod, specs, notebook=True)
    if categoria == "Tablet":
        return cmp_tablet(item, prod, specs)
    if categoria == "Impressora":
        return cmp_impressora(item, prod, specs)
    return cmp_generico(item, prod, specs)
