# Coletor Informática — Parte 1 (Banco) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O schema `informatica` passa a guardar, por edital e por item, todos os campos que a planilha do Coletor vai mostrar (UASG, modo de disputa, esfera, CAPAG, portal, ME/EPP, NCM, CATMAT, critério, categoria-foco), preenchidos pela coleta diária.

**Architecture:** Funções puras novas (`campos_informatica.py` + `categoria_foco` em `filtro_informatica.py`) transformam o JSON da API do PNCP em colunas; `coletor_informatica.py` ganha a etapa `--enriquecer` (1 chamada à API de consulta por edital aberto) e passa a gravar os campos novos de item. Migração de schema é aditiva (`ADD COLUMN IF NOT EXISTS`). Toda escrita em produção (migração, backfill, recálculo de categoria) é gate do usuário.

**Tech Stack:** Python 3.11, psycopg2, curl_cffi, pytest, Postgres (Supabase `koqsgnvmnzkqzxnskzgq`), GitHub Actions.

**Spec:** `docs/specs/2026-12-16-coletor-informatica-design.md` (§3 Modelo de dados, §8 fatia 1)

## Global Constraints

- Categorias-foco (exatamente 8, nomes exatos): `SSD`, `RAM`, `Teclado/Mouse`, `Headset`, `Webcam`, `Nobreak`, `Monitor`, `Pen drive`.
- `julgamento` nunca é inferido: fica `NULL` nesta parte (vem do TR na parte 3); planilha mostra vazio.
- Banco guarda tudo, sem cortar por CAPAG/portal/SRP.
- Nada escreve em produção sem o usuário aprovar na conversa (CLAUDE.md §7.16): migração (Task 4), recálculo de categoria (Task 2 Step 6), backfill (Task 6).
- Mudança de filtro: teste de regressão antes do fix + medição na base inteira antes de aplicar (CLAUDE.md §7.15).
- Repo é público: nada de credencial, preço de fornecedor ou dado pessoal em código/log.
- Rodar tudo a partir de `analise/` (imports são relativos à pasta). `.env` com `DATABASE_URL` fica em `C:\Users\ghumb\code\licit\.env` (fora do worktree) — exportar antes: `set -a; . /c/Users/ghumb/code/licit/.env; set +a`.
- Commits terminam com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

---

## File Structure

| Arquivo | Ação | Responsabilidade |
|---|---|---|
| `analise/filtro_informatica.py` | Modificar | `categoria_foco()` (8 categorias) + fix falso negativo `cabo`/`controle remoto` |
| `analise/test_filtro_informatica.py` | Modificar | casos de `categoria_foco` + regressão do fix |
| `analise/campos_informatica.py` | Criar | funções puras: `portal_de`, `capag_de`, `me_epp_resumo`, `campos_edital`, `campos_item` |
| `analise/test_campos_informatica.py` | Criar | testes das funções acima com JSON real reduzido |
| `analise/medir_categoria_informatica.py` | Criar | só leitura: compara categoria antiga × nova na base inteira; `--aplicar` grava `categoria` |
| `analise/schema_informatica.sql` | Modificar | `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` das colunas novas |
| `analise/coletor_informatica.py` | Modificar | grava campos novos de item; etapa `--enriquecer`; varredura grava campos de edital |
| `.github/workflows/informatica_coletor.yml` | Modificar | passo `--enriquecer` depois da coleta |
| `README.md` (Parte 4) | Modificar | documentar colunas novas, `--enriquecer`, medição do fix |

---

### Task 1: `categoria_foco` — as 8 categorias do Coletor

**Files:**
- Modify: `analise/filtro_informatica.py` (adicionar depois de `classificar_item`, ~linha 159)
- Test: `analise/test_filtro_informatica.py` (adicionar no fim)

**Interfaces:**
- Consumes: `categoria_item(descricao) -> str | None`, `_norm(s) -> str` (já existem)
- Produces: `CATEGORIAS_FOCO: tuple[str, ...]` e `categoria_foco(descricao: str | None) -> str | None` — usados por `campos_informatica.campos_item` (Task 3) e `medir_categoria_informatica.py` (Task 2)

`categoria_item` continua igual (o radar do dashboard usa as categorias largas). `categoria_foco` é um mapa por cima dela.

- [ ] **Step 1: Write the failing test**

Adicionar ao fim de `analise/test_filtro_informatica.py`:

```python
from filtro_informatica import CATEGORIAS_FOCO, categoria_foco

CASOS_FOCO = [
    ("SSD 480GB SATA III", "SSD"),
    ("HD externo 1TB USB 3.0", "SSD"),
    ("Disco rígido 2TB SATA", "SSD"),
    ("Memória 8 GB DDR4 3200 MHz", "RAM"),
    ("Módulo de memória 16GB DDR5 SO-DIMM", "RAM"),
    ("Memória RAM 8GB", "RAM"),
    ("PEN DRIVE 32GB USB 3.0", "Pen drive"),
    ("Memória Portátil Microcomputador capacidade memória: 128, interface: usb", "Pen drive"),
    ("Cartão de memória micro SD 64GB", None),
    ("KIT TECLADO E MOUSE SEM FIO", "Teclado/Mouse"),
    ("HEADSET USB COM MICROFONE", "Headset"),
    ("Fone Ouvido tipo: headset, comprimento fio: mínimo 1,5", "Headset"),
    ("WEBCAM FULL HD 1080P COM MICROFONE", "Webcam"),
    ("NOBREAK 1500VA BIVOLT COM 6 TOMADAS", "Nobreak"),
    ("Fonte Alimentação Ininterrupta características adicionais: mín 4 tomadas", "Nobreak"),
    ("ESTABILIZADOR 300VA", None),
    ("Estabilizador com bateria interna, autonomia 15 min", "Nobreak"),
    ('MONITOR LED 23,8" FULL HD', "Monitor"),
    ("NOTEBOOK 15,6 CORE I5", None),
    ("PROJETOR MULTIMÍDIA 3500 LUMENS", None),
    ("Impressora multifuncional laser", None),
    ("CAIXA DE SOM PARA COMPUTADOR USB", None),
    ("Arroz tipo 1", None),
    (None, None),
]


@pytest.mark.parametrize("descricao,esperado", CASOS_FOCO)
def test_categoria_foco(descricao, esperado):
    assert categoria_foco(descricao) == esperado


def test_categorias_foco_sao_as_8_do_spec():
    assert CATEGORIAS_FOCO == ("SSD", "RAM", "Teclado/Mouse", "Headset", "Webcam",
                               "Nobreak", "Monitor", "Pen drive")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd analise && python -m pytest test_filtro_informatica.py -k foco -v`
Expected: FAIL — `ImportError: cannot import name 'CATEGORIAS_FOCO'`

- [ ] **Step 3: Write minimal implementation**

Em `analise/filtro_informatica.py`, depois de `classificar_item`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass (and nothing old broke)**

Run: `cd analise && python -m pytest test_filtro_informatica.py -v`
Expected: todos PASS (os casos antigos + os novos de foco)

- [ ] **Step 5: Commit**

```bash
git add analise/filtro_informatica.py analise/test_filtro_informatica.py
git commit -m "feat(informatica): categoria_foco com as 8 categorias do Coletor"
```

---

### Task 2: Fix falso negativo — `cabo`/`controle remoto` só no início

**Files:**
- Modify: `analise/filtro_informatica.py` (`_EXCLUI` e `_EXCLUI_INICIO`, linhas ~37-60)
- Test: `analise/test_filtro_informatica.py`
- Create: `analise/medir_categoria_informatica.py`

**Interfaces:**
- Consumes: `categoria_item`, `categoria_foco` (Task 1)
- Produces: `medir_categoria_informatica.py` com `--aplicar` que grava `informatica.itens.categoria` (coluna criada na Task 4 — o modo `--aplicar` só roda depois da Task 4)

Achado 02/dez/2026: `\bcabo\b` e `\bcontrole remoto` em `_EXCLUI` procuram a descrição inteira e derrubam "TECLADO ... cabo mín. 1,5 m". Passam para `_EXCLUI_INICIO` (descrição que **começa** com cabo continua excluída).

- [ ] **Step 1: Write the failing regression tests**

Adicionar ao fim de `analise/test_filtro_informatica.py`:

```python
# Regressão 02/dez/2026: termo de acessório no MEIO da descrição derrubava equipamento real.
CASOS_FN_CABO = [
    ("TECLADO USB ABNT2, cabo mín. 1,5 m, cor preta", "Teclado/Mouse"),
    ("Mouse óptico com fio, cabo de 1,8 m", "Teclado/Mouse"),
    ("Headset USB, cabo 2 m, microfone com redução de ruído", "Headset/Fone"),
    ("Projetor multimídia 3500 lumens com controle remoto", "Projetor"),
    # continua excluído: começa com o acessório
    ("Cabo HDMI 2 m", None),
    ("Controle remoto para projetor Epson", None),
]


@pytest.mark.parametrize("descricao,esperado", CASOS_FN_CABO)
def test_cabo_e_controle_remoto_so_no_inicio(descricao, esperado):
    from filtro_informatica import categoria_item
    assert categoria_item(descricao) == esperado
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd analise && python -m pytest test_filtro_informatica.py -k cabo -v`
Expected: FAIL nos 4 primeiros casos (retornam `None`)

- [ ] **Step 3: Implement the fix**

Em `_EXCLUI`, trocar o trecho
`r"|suporte (para|p/|de) (monitor|projetor|tv)|\btela de projecao|\btela retratil|\bcabo\b|\bcapa\b|\bpelicula"`
por
`r"|suporte (para|p/|de) (monitor|projetor|tv)|\btela de projecao|\btela retratil|\bcapa\b|\bpelicula"`

e o trecho
`r"|\bmouse ?pad|\blampada (para|p/|de) projetor|\bcontrole remoto"`
por
`r"|\bmouse ?pad|\blampada (para|p/|de) projetor"`

Em `_EXCLUI_INICIO`, trocar `cabo|` por `cabo|controle remoto|`:

```python
_EXCLUI_INICIO = re.compile(r"^\W*(suporte|bateria|cabo|controle remoto|gabinete|fonte (?!de alimentacao ininterrupta|alimentacao ininterrupta)|"
                            r"adaptador|carregador|capa|pelicula|mochila|bolsa)\b", _F)
```

Acima de `_EXCLUI`, adicionar a linha de histórico:
`# 16/dez/2026: "cabo" e "controle remoto" saíram daqui para _EXCLUI_INICIO (falso negativo 02/dez).`

- [ ] **Step 4: Run the whole suite**

Run: `cd analise && python -m pytest test_filtro_informatica.py -v`
Expected: todos PASS. Se algum caso antigo quebrar, o fix está largo demais — parar e ajustar antes de seguir.

- [ ] **Step 5: Create the measurement script (read-only by default)**

Criar `analise/medir_categoria_informatica.py`:

```python
#!/usr/bin/env python3
"""
medir_categoria_informatica.py — Mede o impacto de mudança no filtro de informática
na base inteira ANTES de aplicar (CLAUDE.md §7.15).

Sem argumentos: só leitura. Compara a categoria-foco que a regra ATUAL dá com a coluna
gravada `informatica.itens.categoria` (ou, se a coluna ainda não existir / estiver vazia,
com a regra antiga recalculada a partir do git: `--ref <commit>`), e imprime a tabela
de mudanças com exemplos.

    python medir_categoria_informatica.py --ref origin/main   # antes de criar a coluna
    python medir_categoria_informatica.py                     # contra a coluna gravada
    python medir_categoria_informatica.py --aplicar           # grava categoria (gate do usuário)
"""
import argparse
import importlib.util
import os
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict

import psycopg2
from dotenv import load_dotenv

from filtro_informatica import categoria_foco

load_dotenv()


def _carregar_regra_antiga(ref: str):
    """Importa filtro_informatica.py de um commit antigo como módulo separado."""
    src = subprocess.check_output(["git", "show", f"{ref}:analise/filtro_informatica.py"], text=True)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write(src)
    spec = importlib.util.spec_from_file_location("filtro_antigo", f.name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if hasattr(mod, "categoria_foco"):
        return mod.categoria_foco
    # ref anterior à Task 1: aplica o mapa novo por cima da categoria_item antiga
    import filtro_informatica as novo
    def antiga(desc):
        orig = novo.categoria_item
        novo.categoria_item = mod.categoria_item
        try:
            return novo.categoria_foco(desc)
        finally:
            novo.categoria_item = orig
    return antiga


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", help="commit da regra antiga (quando a coluna categoria ainda não existe)")
    ap.add_argument("--aplicar", action="store_true", help="grava a categoria nova (só com aprovação)")
    args = ap.parse_args()

    con = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = con.cursor()
    if args.ref:
        antiga = _carregar_regra_antiga(args.ref)
        cur.execute("SELECT numero_controle_pncp, numero_item, descricao FROM informatica.itens")
        linhas = [(n, i, d, antiga(d)) for n, i, d in cur.fetchall()]
    else:
        cur.execute("SELECT numero_controle_pncp, numero_item, descricao, categoria FROM informatica.itens")
        linhas = cur.fetchall()

    mudancas = Counter()
    exemplos = defaultdict(list)
    novas = []
    for ncp, num, desc, velha in linhas:
        nova = categoria_foco(desc)
        novas.append((nova, ncp, num))
        if nova != velha:
            mudancas[(velha, nova)] += 1
            if len(exemplos[(velha, nova)]) < 5:
                exemplos[(velha, nova)].append((desc or "")[:90])

    total_velha = sum(1 for *_, v in linhas if v)
    total_nova = sum(1 for n, *_ in novas if n)
    print(f"itens na base: {len(linhas)} · com categoria antes: {total_velha} · depois: {total_nova}")
    for (velha, nova), n in mudancas.most_common():
        print(f"\n{velha} -> {nova}: {n}")
        for ex in exemplos[(velha, nova)]:
            print(f"    · {ex}")

    if args.aplicar:
        cur.executemany(
            "UPDATE informatica.itens SET categoria = %s WHERE numero_controle_pncp = %s AND numero_item = %s",
            novas)
        con.commit()
        print(f"\ngravado: {len(novas)} itens")
    con.close()


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 6: Measure (read-only) and STOP for user approval**

Run: `cd analise && set -a; . /c/Users/ghumb/code/licit/.env; set +a; python medir_categoria_informatica.py --ref origin/main`
Expected: tabela "antes → depois" com contagens e até 5 exemplos por mudança (deve aparecer `None -> Teclado/Mouse`, `None -> Headset` etc. pelo fix do cabo).

**Mostrar a tabela ao usuário e esperar aprovação explícita.** Se aparecer mudança inesperada (ex.: `X -> None` em massa), voltar ao Step 3. `--aplicar` só roda depois da Task 4 (coluna existe) — ver Task 6.

- [ ] **Step 7: Commit**

```bash
git add analise/filtro_informatica.py analise/test_filtro_informatica.py analise/medir_categoria_informatica.py
git commit -m "fix(informatica): cabo/controle remoto só excluem no início da descrição"
```

---

### Task 3: `campos_informatica.py` — API do PNCP → colunas

**Files:**
- Create: `analise/campos_informatica.py`
- Test: `analise/test_campos_informatica.py`

**Interfaces:**
- Consumes: `categoria_foco` (Task 1)
- Produces (usados na Task 5):
  - `portal_de(link: str | None, usuario_nome: str | None) -> str`
  - `capag_de(esfera: str | None, uf: str | None, codigo_ibge, capag_mun: dict[int, str], capag_uf: dict[str, str]) -> str | None`
  - `me_epp_resumo(beneficios: list[str | None]) -> str | None` → `"todos" | "alguns" | "nenhum" | None`
  - `campos_edital(c: dict, capag_mun: dict, capag_uf: dict) -> dict` com chaves `uasg, esfera, capag, portal, modo_disputa, srp`
  - `campos_item(x: dict) -> dict` com chaves `ncm, catmat, categoria, criterio, tem_resultado`

- [ ] **Step 1: Write the failing tests**

Criar `analise/test_campos_informatica.py`:

```python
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


def test_campos_item_api_itens():
    x = {"descricao": "HEADSET USB COM MICROFONE", "ncmNbsCodigo": "85183000",
         "catalogoCodigoItem": "461395", "criterioJulgamentoNome": "Menor preço", "temResultado": False}
    assert campos_item(x) == {"ncm": "85183000", "catmat": "461395", "categoria": "Headset",
                              "criterio": "Menor preço", "tem_resultado": False}


def test_campos_item_sem_campos_opcionais():
    assert campos_item({"descricao": "Arroz tipo 1"}) == {
        "ncm": None, "catmat": None, "categoria": None, "criterio": None, "tem_resultado": None}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd analise && python -m pytest test_campos_informatica.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'campos_informatica'`

- [ ] **Step 3: Write the implementation**

Criar `analise/campos_informatica.py`:

```python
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
_EXCLUSIVO = "exclusiva"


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
    excl = [_EXCLUSIVO in (b or "").lower() for b in beneficios]
    if all(excl):
        return "todos"
    if any(excl):
        return "alguns"
    return "nenhum"


def campos_edital(c: dict, capag_mun: dict, capag_uf: dict) -> dict:
    o, u = c.get("orgaoEntidade") or {}, c.get("unidadeOrgao") or {}
    esfera = o.get("esferaId")
    return {
        "uasg": u.get("codigoUnidade"),
        "esfera": esfera,
        "capag": capag_de(esfera, u.get("ufSigla"), u.get("codigoIbge"), capag_mun, capag_uf),
        "portal": portal_de(c.get("linkSistemaOrigem"), c.get("usuarioNome")),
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd analise && python -m pytest test_campos_informatica.py test_filtro_informatica.py -v`
Expected: todos PASS

- [ ] **Step 5: Commit**

```bash
git add analise/campos_informatica.py analise/test_campos_informatica.py
git commit -m "feat(informatica): campos do Coletor a partir da API do PNCP (portal, CAPAG, ME/EPP, item)"
```

---

### Task 4: Migração do schema (aditiva)

**Files:**
- Modify: `analise/schema_informatica.sql` (adicionar no fim)

**Interfaces:**
- Produces: colunas novas em `informatica.editais` e `informatica.itens` (nomes exatos usados nas Tasks 2, 5, 6)

- [ ] **Step 1: Add the migration to the schema file**

Adicionar ao fim de `analise/schema_informatica.sql`:

```sql
-- Coletor (spec docs/specs/2026-12-16-coletor-informatica-design.md §3, 16/dez/2026).
-- Aditivo: só ADD COLUMN IF NOT EXISTS, nada é apagado/renomeado.
ALTER TABLE informatica.editais
    ADD COLUMN IF NOT EXISTS uasg              text,
    ADD COLUMN IF NOT EXISTS esfera            text,      -- F/E/M/D (orgaoEntidade.esferaId)
    ADD COLUMN IF NOT EXISTS capag             text,      -- 'Federal' | 'Estado A' | 'Mun B' | 'Mun n.d.'
    ADD COLUMN IF NOT EXISTS portal            text,
    ADD COLUMN IF NOT EXISTS modo_disputa      text,
    ADD COLUMN IF NOT EXISTS me_epp_resumo     text,      -- todos/alguns/nenhum
    ADD COLUMN IF NOT EXISTS habilitacao_flags text[],    -- parte 3 (leitura do TR)
    ADD COLUMN IF NOT EXISTS entrega           text,      -- parte 3
    ADD COLUMN IF NOT EXISTS pagamento         text,      -- parte 3
    ADD COLUMN IF NOT EXISTS modelo_proposta   boolean,   -- parte 3
    ADD COLUMN IF NOT EXISTS tr_status         text NOT NULL DEFAULT 'pendente',
    ADD COLUMN IF NOT EXISTS tr_lido_em        timestamptz,
    ADD COLUMN IF NOT EXISTS enriquecido_em    timestamptz;

ALTER TABLE informatica.itens
    ADD COLUMN IF NOT EXISTS ncm           text,
    ADD COLUMN IF NOT EXISTS catmat        text,
    ADD COLUMN IF NOT EXISTS categoria     text,         -- uma das 8 categorias-foco ou NULL
    ADD COLUMN IF NOT EXISTS criterio      text,         -- Menor preço / Maior desconto
    ADD COLUMN IF NOT EXISTS julgamento    text,         -- item/lote/global; NULL = não verificado (parte 3)
    ADD COLUMN IF NOT EXISTS numero_lote   text,         -- parte 3
    ADD COLUMN IF NOT EXISTS spec_tr       text,         -- parte 3
    ADD COLUMN IF NOT EXISTS spec_fonte    text,         -- parte 3
    ADD COLUMN IF NOT EXISTS tem_resultado boolean;

CREATE INDEX IF NOT EXISTS itens_categoria_idx ON informatica.itens (categoria) WHERE categoria IS NOT NULL;
CREATE INDEX IF NOT EXISTS editais_enriquecer_idx ON informatica.editais (data_fim_vigencia) WHERE enriquecido_em IS NULL;
```

- [ ] **Step 2: Commit the file**

```bash
git add analise/schema_informatica.sql
git commit -m "feat(informatica): colunas do Coletor no schema (aditivo)"
```

- [ ] **Step 3: STOP — pedir aprovação do usuário para aplicar em produção**

Mostrar ao usuário: "Vou rodar só o bloco ALTER TABLE/CREATE INDEX acima no Supabase (aditivo, nada apagado). Aprova?" Só seguir com mensagem real de aprovação.

- [ ] **Step 4: Apply and verify**

```bash
cd analise && set -a; . /c/Users/ghumb/code/licit/.env; set +a
python -I -c "
import os, re, psycopg2
sql = open('schema_informatica.sql', encoding='utf-8').read()
bloco = sql[sql.index('-- Coletor (spec'):]
con = psycopg2.connect(os.environ['DATABASE_URL']); cur = con.cursor()
cur.execute(bloco); con.commit()
cur.execute(\"select table_name, count(*) from information_schema.columns where table_schema='informatica' and column_name in ('uasg','esfera','capag','portal','modo_disputa','me_epp_resumo','habilitacao_flags','entrega','pagamento','modelo_proposta','tr_status','tr_lido_em','enriquecido_em','ncm','catmat','categoria','criterio','julgamento','numero_lote','spec_tr','spec_fonte','tem_resultado') group by 1\")
print(cur.fetchall())"
```
Expected: `[('editais', 13), ('itens', 9)]`

---

### Task 5: Coletor grava os campos novos + etapa `--enriquecer`

**Files:**
- Modify: `analise/coletor_informatica.py` (`gravar_itens` ~linha 205, `upsert_edital_consulta` ~243, `coletar_varredura` ~265, `main` ~300; nova função `enriquecer`)
- Test: `analise/test_campos_informatica.py` (teste da montagem das linhas SQL)

**Interfaces:**
- Consumes: `campos_edital`, `campos_item`, `me_epp_resumo` (Task 3); colunas da Task 4
- Produces: `python coletor_informatica.py --enriquecer [--max-enriquecer N]` (usado na Task 6 e no workflow); funções `carregar_capag(cur) -> tuple[dict, dict]`, `gravar_campos_edital(cur, ncp: str, campos: dict) -> None`

- [ ] **Step 1: Write the failing test for `carregar_capag` mapping**

Adicionar ao fim de `analise/test_campos_informatica.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd analise && python -m pytest test_campos_informatica.py -k "capag_monta or gravar_campos" -v`
Expected: FAIL — `ImportError: cannot import name 'carregar_capag'`

- [ ] **Step 3: Implement in `coletor_informatica.py`**

3a. Import (junto do import de `categoria_item`):

```python
from campos_informatica import campos_edital, campos_item, me_epp_resumo
```

3b. Constante (junto de `CONSULTA_URL`):

```python
COMPRA_URL = "https://pncp.gov.br/api/consulta/v1/orgaos/{cnpj}/compras/{ano}/{seq}"
```

3c. Substituir `gravar_itens` inteira por:

```python
def gravar_itens(cur, ncp: str, itens: list[dict]) -> None:
    for x in itens:
        f = campos_item(x)
        cur.execute("""
            INSERT INTO informatica.itens (
                numero_controle_pncp, numero_item, descricao, quantidade, unidade_medida,
                valor_unitario_estimado, valor_total, material_ou_servico, beneficio_nome,
                orcamento_sigiloso, ncm, catmat, categoria, criterio, tem_resultado
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (numero_controle_pncp, numero_item) DO UPDATE SET
                ncm = EXCLUDED.ncm, catmat = EXCLUDED.catmat, categoria = EXCLUDED.categoria,
                criterio = EXCLUDED.criterio, tem_resultado = EXCLUDED.tem_resultado
        """, (
            ncp, x.get("numeroItem"), x.get("descricao"), x.get("quantidade"),
            x.get("unidadeMedida"), x.get("valorUnitarioEstimado"), x.get("valorTotal"),
            x.get("materialOuServicoNome"), x.get("tipoBeneficioNome"), x.get("orcamentoSigiloso"),
            f["ncm"], f["catmat"], f["categoria"], f["criterio"], f["tem_resultado"],
        ))
```

(O `DO UPDATE` só toca as colunas novas — descrição/valores do item continuam como foram gravados na 1ª vez.)

3d. Novas funções, depois de `gravar_itens`:

```python
# ---- Etapa 4: enriquecer (campos do Coletor que a busca por termo não traz) ----

_COLS_EDITAL = ("uasg", "esfera", "capag", "portal", "modo_disputa", "srp", "me_epp_resumo")


def carregar_capag(cur) -> tuple[dict, dict]:
    """(município ibge->nota, uf->nota) das tabelas capag.* (importadas 1x, importar_capag.py)."""
    cur.execute("SELECT codigo_ibge, capag FROM capag.municipios")
    mun = {int(c): n for c, n in cur.fetchall() if str(c).isdigit()}
    cur.execute("SELECT uf, capag FROM capag.estados")
    uf = dict(cur.fetchall())
    return mun, uf


def gravar_campos_edital(cur, ncp: str, campos: dict) -> None:
    cols = [c for c in _COLS_EDITAL if c in campos]
    sets = ", ".join(f"{c} = %s" for c in cols)
    cur.execute(f"UPDATE informatica.editais SET {sets}, enriquecido_em = now() WHERE numero_controle_pncp = %s",
                [campos[c] for c in cols] + [ncp])


def enriquecer(con, cur, max_editais: int | None) -> None:
    """Editais abertos ainda sem campos do Coletor: 1 chamada à API de consulta (edital)
    + itens de novo (NCM/CATMAT/critério/categoria). Commit por edital."""
    capag_mun, capag_uf = carregar_capag(cur)
    cur.execute("""
        SELECT numero_controle_pncp, orgao_cnpj, ano, numero_sequencial
        FROM informatica.editais
        WHERE enriquecido_em IS NULL
          AND COALESCE(cancelado, FALSE) = FALSE
          AND data_fim_vigencia > to_char(now() AT TIME ZONE 'America/Sao_Paulo', 'YYYY-MM-DD"T"HH24:MI')
        ORDER BY data_fim_vigencia
    """ + (f" LIMIT {int(max_editais)}" if max_editais else ""))
    fila = cur.fetchall()
    print(f"enriquecer: {len(fila)} edital(is) pendente(s)", flush=True)
    for i, (ncp, cnpj, ano, seq) in enumerate(fila, 1):
        c = _get_json(COMPRA_URL.format(cnpj=cnpj, ano=ano, seq=seq), {}, f"compra {ncp}")
        itens = buscar_itens(cnpj, ano, seq)
        if c is None or itens is None:
            time.sleep(PAUSA_ENTRE_ITENS)
            continue  # sem resposta: tenta na próxima rodada
        gravar_itens(cur, ncp, itens)
        campos = campos_edital(c, capag_mun, capag_uf)
        campos["me_epp_resumo"] = me_epp_resumo([x.get("tipoBeneficioNome") for x in itens])
        gravar_campos_edital(cur, ncp, campos)
        con.commit()
        if i % 50 == 0 or i == len(fila):
            print(f"  {i}/{len(fila)} enriquecidos", flush=True)
        time.sleep(PAUSA_ENTRE_ITENS)
```

3e. Na varredura, o registro `c` já é da API de consulta — gravar os campos sem chamada extra. Em `coletar_varredura`, carregar CAPAG uma vez no início (`capag_mun, capag_uf = carregar_capag(cur)` logo depois de `abertos = listar_abertos(dias)`) e, dentro do `if cats:`, depois de `gravar_itens(...)`:

```python
            campos = campos_edital(c, capag_mun, capag_uf)
            campos["me_epp_resumo"] = me_epp_resumo([x.get("tipoBeneficioNome") for x in itens])
            gravar_campos_edital(cur, c["numeroControlePNCP"], campos)
```

E trocar o teste de informática da varredura para usar a categoria-foco já calculada (o edital só entra se tiver item das 8 categorias **ou** da categoria larga — manter `categoria_item` para não reduzir o banco):
manter a linha `cats = {categoria_item(x.get("descricao")) for x in itens} - {None}` como está.

3f. Em `main()`, argumentos e despacho:

```python
    ap.add_argument("--enriquecer", action="store_true",
                    help="só a etapa 4: campos do Coletor (UASG, CAPAG, portal, NCM...) dos editais abertos")
    ap.add_argument("--max-enriquecer", type=int, help="enriquecer: teto de editais por rodada")
```

e, logo depois de `con, cur = conectar_db()`:

```python
    if args.enriquecer:
        try:
            enriquecer(con, cur, args.max_enriquecer)
        except (psycopg2.OperationalError, psycopg2.InterfaceError) as e:
            print(f"conexão caiu no enriquecer ({e}); resto fica pra próxima rodada", file=sys.stderr)
        con.close()
        return
```

3g. Docstring do módulo: acrescentar em "Etapas" a linha
`  4. (--enriquecer) Campos do Coletor (spec 16/dez/2026): UASG, esfera, CAPAG, portal, modo de disputa, ME/EPP; itens com NCM, CATMAT, critério e categoria-foco.`
e em "Uso": `    python coletor_informatica.py --enriquecer --max-enriquecer 300  # só a etapa 4`

- [ ] **Step 4: Run all tests**

Run: `cd analise && python -m pytest test_campos_informatica.py test_filtro_informatica.py -v`
Expected: todos PASS

- [ ] **Step 5: Smoke test against production with 3 editais (read+write limitado) — gate**

Pedir ao usuário: "Vou rodar `--enriquecer --max-enriquecer 3` (grava campos em 3 editais reais). Aprova?" Depois:

```bash
cd analise && set -a; . /c/Users/ghumb/code/licit/.env; set +a
python coletor_informatica.py --enriquecer --max-enriquecer 3
python -I -c "
import os, psycopg2; cur = psycopg2.connect(os.environ['DATABASE_URL']).cursor()
cur.execute('select numero_controle_pncp, uasg, esfera, capag, portal, modo_disputa, me_epp_resumo from informatica.editais where enriquecido_em is not null order by enriquecido_em desc limit 3')
print(*cur.fetchall(), sep='\n')"
```
Expected: 3 linhas com uasg/esfera/capag/portal/modo_disputa preenchidos. Conferir 1 delas à mão no PNCP (UASG e modo de disputa batem com a página do edital).

- [ ] **Step 6: Commit**

```bash
git add analise/coletor_informatica.py analise/test_campos_informatica.py
git commit -m "feat(informatica): coletor grava campos do Coletor e ganha etapa --enriquecer"
```

---

### Task 6: Backfill dos editais abertos + categoria na base — gate

**Files:** nenhum (execução)

**Interfaces:**
- Consumes: `medir_categoria_informatica.py --aplicar` (Task 2), `coletor_informatica.py --enriquecer` (Task 5), colunas (Task 4)

- [ ] **Step 1: Medir de novo, agora contra a coluna (vazia → tudo aparece como `None -> X`)**

Run: `cd analise && python medir_categoria_informatica.py --ref origin/main`
Mostrar a tabela ao usuário (mesma da Task 2 Step 6, agora com o código final).

- [ ] **Step 2: STOP — aprovação explícita do usuário para os 2 backfills**

"Vou (1) gravar `categoria` nos ~522 mil itens (`--aplicar`) e (2) rodar `--enriquecer` nos ~2.990 editais abertos (~1h20 de API do PNCP, sem custo). Aprova?"

- [ ] **Step 3: Apply category**

Run: `cd analise && python medir_categoria_informatica.py --aplicar`
Expected: última linha `gravado: <n> itens`, n = total de itens.

- [ ] **Step 4: Run enrichment in background**

Run: `cd analise && python coletor_informatica.py --enriquecer` (rodar em background; pode cair por conexão — re-rodar continua de onde parou, `enriquecido_em IS NULL`)

- [ ] **Step 5: Verify independently (query própria, CLAUDE.md §7.16)**

```bash
python -I -c "
import os, psycopg2; cur = psycopg2.connect(os.environ['DATABASE_URL']).cursor()
cur.execute(\"select count(*) filter (where enriquecido_em is not null), count(*) from informatica.editais where data_fim_vigencia > to_char(now(),'YYYY-MM-DD')\"); print('abertos enriquecidos/total', cur.fetchall())
cur.execute('select categoria, count(*) from informatica.itens group by 1 order by 2 desc'); print(cur.fetchall())
cur.execute('select portal, count(*) from informatica.editais where enriquecido_em is not null group by 1 order by 2 desc limit 8'); print(cur.fetchall())
cur.execute('select capag, count(*) from informatica.editais where enriquecido_em is not null group by 1 order by 2 desc limit 8'); print(cur.fetchall())"
```
Expected: abertos enriquecidos ≈ total (diferença = PNCP sem resposta, entra na próxima rodada); categorias só entre as 8 + `None`; portal e CAPAG distribuídos (Compras.gov.br no topo). Reportar os números ao usuário.

---

### Task 7: Workflow diário + documentação

**Files:**
- Modify: `.github/workflows/informatica_coletor.yml`
- Modify: `README.md` (Parte 4, seção "Classificação" e nova subseção "Campos do Coletor")

- [ ] **Step 1: Add the enrichment step to the daily workflow**

Em `.github/workflows/informatica_coletor.yml`, depois do passo que roda `python coletor_informatica.py --max-itens 1500`, adicionar:

```yaml
      - name: Enriquecer editais abertos (campos do Coletor)
        env:
          DATABASE_URL: ${{ secrets.DATABASE_URL }}
        working-directory: analise
        # teto por rodada: o que sobrar entra na próxima (commit por edital)
        run: python coletor_informatica.py --enriquecer --max-enriquecer 1500
```

(A varredura já grava os campos direto — `informatica_varredura.yml` não muda.)

- [ ] **Step 2: Update README.md Parte 4**

Depois da seção "## Classificação (`filtro_informatica.py`)", adicionar:

```markdown
## Campos do Coletor (`campos_informatica.py`, 16/dez/2026)

Spec: `docs/specs/2026-12-16-coletor-informatica-design.md`. Colunas novas (aditivas, `schema_informatica.sql`):
- **editais:** `uasg`, `esfera` (F/E/M/D), `capag` ("Federal" | "Estado <nota>" | "Mun <nota>"), `portal`
  (pelo link de origem), `modo_disputa`, `me_epp_resumo` (todos/alguns/nenhum), `enriquecido_em`; e as da
  leitura do TR (parte 3, ainda vazias): `habilitacao_flags`, `entrega`, `pagamento`, `modelo_proposta`,
  `tr_status`, `tr_lido_em`.
- **itens:** `ncm`, `catmat`, `categoria` (uma das 8 categorias-foco: SSD, RAM, Teclado/Mouse, Headset,
  Webcam, Nobreak, Monitor, Pen drive — `categoria_foco()`), `criterio`, `tem_resultado`; e da parte 3:
  `julgamento` (NULL = não verificado — a API não informa lote), `numero_lote`, `spec_tr`, `spec_fonte`.
- Preenchimento: varredura grava direto; busca por termo é completada por `--enriquecer` (1 chamada à API de
  consulta + itens por edital aberto, diário no `informatica_coletor.yml`).
```

E no fim da seção "Classificação", a calibração:

```markdown
Calibração 16/dez/2026 (falso negativo 02/dez): `cabo` e `controle remoto` só excluem quando a descrição
**começa** com eles (antes derrubavam "TECLADO ... cabo 1,5 m", projetor "com controle remoto"). Medido na base
inteira com `medir_categoria_informatica.py --ref origin/main` antes de aplicar: <colar números da Task 6 Step 1>.
```

(Substituir `<colar números…>` pelos números reais da medição antes do commit.)

- [ ] **Step 3: Commit**

```bash
git add .github/workflows/informatica_coletor.yml README.md
git commit -m "docs+ci(informatica): campos do Coletor no README e enriquecer diário"
```

- [ ] **Step 4: Report to user and STOP**

Resumo: testes passando, colunas aplicadas, números do backfill, workflow alterado (só sobe com push — perguntar se pode dar push/abrir PR). Parte 2 (Publicar) só começa com aprovação.
