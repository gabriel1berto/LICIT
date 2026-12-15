"""Regressão: produto sem ficha (só nome — Oderço/Multilaser) não pode passar como "atende"
quando o nome já mostra tensão ou subtipo incompatível (achado 13/dez/2026: busca por preço
escolhia nobreak 220V mono p/ item bivolt/115V e teclado numérico p/ item teclado comum).

Rodar: python -m pytest -p no:dash test_criterios_nome.py
"""
import pytest

from criterios import comparar


def falhas(cat, item, nome):
    c = comparar(cat, item, {"nome": nome, "specs": {}})
    return [k for s, k, _ in c.res if s == "FALHA"]


@pytest.mark.parametrize("item,nome", [
    # item bivolt/115V x produto 220V mono
    ("Nobreak 700VA/500W bivolt; saída 115V; line-interactive", "NOBREAK M1 720VA 220V - EN081"),
    ("Nobreak 1200VA bivolt 127/220V; todas tomadas NBR 14136", "Nobreak Multi 1440va 220v/220v M1 1440va - EN087"),
    # item bivolt x produto 127V/127V (entrada monovolt)
    ("Nobreak 1,2 kVA mín, 600 W real mín, entrada 115/127/220 V automática", "Nobreak Multi 1440 Va 127v/127v M1 1440va - EN086"),
    # item saída 115V x produto saída 220V
    ("Nobreak 700VA bivolt; saída 115V", "NOBREAK SMS 700VA BIVOLT / 220V 6 TOMADAS"),
])
def test_nobreak_tensao_pelo_nome_falha(item, nome):
    assert falhas("Nobreak", item, nome), f"devia falhar tensão: {nome}"


@pytest.mark.parametrize("item,nome", [
    ("Nobreak 700VA/500W bivolt; saída 115V; line-interactive", "NOBREAK SMS TECH 700VA ENT BIVOLT / 115V 6 TOMADAS - 29301"),
    ("Nobreak 1200VA bivolt; FP 0,7; senoidal pura", "NOBREAK SMS CLASS 1200VA BIVOLT / 115V 6 TOMADAS"),
    ("Nobreak 1200VA bivolt; 6 tomadas", "NOBREAK SMS LITE 1200VA BIVOLT / 115V 6 TOMADAS - 29205"),
])
def test_nobreak_tensao_pelo_nome_ok(item, nome):
    assert not any("tensão" in f for f in falhas("Nobreak", item, nome)), f"não devia falhar tensão: {nome}"


def test_teclado_numerico_nao_e_teclado_comum():
    assert falhas("Teclado/Mouse", "Teclado básico slim preto USB", "TECLADO NUMÉRICO USB DYNAMIC 20 TECLAS CABO 1.8M")


def test_teclado_numerico_quando_pedido():
    assert not falhas("Teclado/Mouse", "Teclado numérico USB", "TECLADO NUMÉRICO USB DYNAMIC 20 TECLAS CABO 1.8M")


def test_teclado_comum_continua_ok():
    assert not falhas("Teclado/Mouse", "Teclado básico slim preto USB", "TECLADO USB COMPACTO DYNAMIC ABNT2 CABO 1.8M PRETO")


def test_ram_servidor_nao_atende_item_desktop():
    item = "RAM DDR5 32GB (1x32) UDIMM 288 pinos; 5600 MT/s; desktop"
    assert falhas("Armazenamento", item, "MEMORIA 64GB DDR5 ECC 5600MHZ 1.1V KINGSTON - SERVIDOR - KSM56R46BD4-64HA")
    assert not falhas("Armazenamento", item, "MEMORIA 32GB DDR5 5600MHZ 1.1V ADATA - DESKTOP - AD5U560032G-S")


def test_ssd_sem_case_nao_atende_item_com_case():
    item = "SSD 1TB M.2 NVMe c/ case externo USB-A e USB-C; leitura até 2.400MB/s"
    assert falhas("Armazenamento", item, "SSD LEXAR 1TB NM610 M.2 2280 NVME PCIE GEN 3 X4 LEITURA 3300MB/S GRAVACAO 2600MB/S")


def test_spec_ram_ddr_curta_reconhecida_como_ram():
    # "RAM DDR4 8GB…" tem que passar pelas checagens de RAM (antes caía fora: DDR5/SODIMM passavam)
    assert falhas("Armazenamento", "RAM DDR4 8GB 3200MHz; U-DIMM desktop", "MEMORIA 8GB DDR5 4800MHZ NOTEBOOK SODIMM")


def test_entrada_nao_engole_saida():
    # "entrada 220V / saída 110V" é entrada 220 (não bivolt): nobreak 220/115 atende a tensão
    item = "Nobreak entrada 220V / saída 110V, bateria interna 12V/7Ah selada, 4 tomadas"
    c = comparar("Nobreak", item, {"nome": "NOBREAK 600VA 4 TOMADAS",
                                   "specs": {"Tensão de entrada": "220V", "Tensão de saída": "115V"}})
    f = [k for s, k, _ in c.res if s == "FALHA"]
    assert not any("tensão" in x for x in f), f


def test_pen_drive_velocidade_checada():
    item = "Pen drive 32GB; leitura ≥100MB/s; gravação ≥10MB/s; USB ≥2.0; preto"
    assert falhas("Armazenamento", item, "Pen Drive Twist 32GB USB Leitura 10MB/s e Gravação 3MB/s Preto Multilaser - PD589")
    c = comparar("Armazenamento", item, {"nome": "PEN DRIVE 32GB TWIST2 PRETO/PRATA PD589", "specs": {}})
    assert c.n_falha == 0 and c.n_duv > 0  # sem velocidade no nome: dúvida, nunca ✅


def test_kit_bluetooth_sem_adaptador():
    item = "Kit teclado + mouse sem fio Bluetooth (sem adaptador); ≥103 teclas ABNT2 full size c/ numérico"
    assert falhas("Teclado/Mouse", item, "KIT TECLADO E MOUSE SEM FIO BASICO USB - MOUSE 1200 DPI - TC670")


def test_monitor_dock_usbc_camera():
    item = "Monitor 23,8\" IPS Full HD 60Hz c/ dock USB-C integrada (DP Alt 1.4, PD ≥90 W, hub 4x USB 5 Gbps), câmera e microfone integrados"
    assert falhas("Monitor", item, "MONITOR SKUL 27\" OFFICE LED 5MS HDMI+VGA - SM27MS75")


def test_usbc_como_alternativa_nao_e_exigido():
    item = "Monitor ≥23,8\" IPS Full HD 60Hz, ≥2 entradas (HDMI/DP/USB-C, cabo/adaptador incluso), 250 nits"
    f = falhas("Monitor", item, "MONITOR LG 23,8 IPS FULL HD HDMI DISPLAYPORT 24BL550J")
    assert not any("USB-C" in x for x in f), f


def test_monitor_muito_maior_nao_atende():
    item = "Monitor ≥23,8\" IPS Full HD 60Hz, ≥2 entradas (HDMI/DP/USB-C, cabo/adaptador incluso), 250 nits"
    assert falhas("Monitor", item, "MONITOR GAMER PCYES Z-MAX Z49C 49\" CURVO IPS DQHD HDMI/DP")


def test_headset_usb_exigido_reprova_p2():
    item = "Headset USB plug&play, microfone com redução de ruído ambiente, áudio estéreo, haste ajustável"
    assert falhas("Headset/Fone", item, "Headset Conexão p2 Cabo de 180cm Potência 100mw Microfone Flexível Preto - PH002")
    assert not falhas("Headset/Fone", item, "HEADSET P2+ADAPTADOR USB PH-120BK PRETO C3TECH")


def test_headset_usb_ou_p2_aceita_p2():
    item = "Headset USB ou 2xP2; 31,5Hz–20kHz; microfone"
    assert not falhas("Headset/Fone", item, "Headset Conexão p2 Cabo de 180cm Microfone Flexível Preto - PH002")


def test_duas_etapas_duvida_leve_compete_com_ok():
    from casar import duas_etapas
    item = "Mouse sem fio 2,4GHz; 1000 DPI; USB plug-and-play; roda de rolagem"
    caro = {"nome": "MOUSE OPTICO SEM FIO M280 USB 1000 DPI PRETO", "specs": {}, "preco": 72.90}
    barato = {"nome": "MOUSE OPTICO SEM FIO M190 1000 DPI PRETO", "specs": {}, "preco": 55.11}
    av = [(0, 0, 0, p, comparar("Teclado/Mouse", item, p)) for p in (caro, barato)]
    assert duas_etapas(av)[3] is barato


def test_on_die_ecc_nao_libera_memoria_de_servidor():
    item = "RAM DDR5 32GB (1x32) UDIMM 288 pinos; 5600 MT/s; CL46; On-Die ECC; desktop"
    assert falhas("Armazenamento", item, "MEMORIA 64GB DDR5 ECC 5600MHZ 1.1V KINGSTON - SERVIDOR - KSM56R46BD4-64HA")


def test_headset_p2_exigido_reprova_usb():
    item = "Headset biauricular P2 3,5mm (áudio + mic); microfone acoplado; controle volume; driver ≥40mm"
    assert falhas("Headset/Fone", item, "HEADSET USB PH-340BK PRETO C3TECH")
    assert not falhas("Headset/Fone", item, "HEADSET P2 PH-01SI PRETO/PRATA C3PLUS")


def test_teclado_branco():
    item = "Teclado padrão USB com fio; branco"
    assert falhas("Teclado/Mouse", item, "TECLADO USB VINIK DYNAMIC DT101 PRETO")
    c = comparar("Teclado/Mouse", item, {"nome": "TECLADO USB VINIK DYNAMIC - DT101", "specs": {}})
    assert c.n_falha == 0 and c.n_duv > 0  # cor não informada: dúvida, nunca ✅


def test_headset_p3_trrs_com_produto_p2_vira_duvida():
    item = "Headset estéreo P3 (3,5 mm TRRS 4 polos), falantes ≥30 mm, 20 Hz–20 kHz, microfone"
    c = comparar("Headset/Fone", item, {"nome": "Headset Conexão p2 Cabo de 180cm Microfone Flexível Preto - PH002", "specs": {}})
    assert c.n_falha == 0 and c.n_duv > 0


def test_nobreak_va_barra_w():
    item = "Nobreak 700VA/500W bivolt; saída 115V; line-interactive; senoidal aproximada"
    c = comparar("Nobreak", item, {"nome": "NOBREAK 800VA UPS SAFE 1 BATERIA 8 TOMADAS BIVOLT SAFE800 COLETEK",
                                   "specs": {"Potência W (Real)": "480W", "Potência VA": "800VA"}})
    assert any(k == "potência real (W)" for s, k, _ in c.res if s == "FALHA")


def test_teclado_membrana_nao_aceita_mecanico():
    assert falhas("Teclado/Mouse", "Teclado padrão USB com fio; membrana", "TECLADO USB MECANICO PRO X TKL RAPID BRANCO LOGITECH")


def test_ssd_escrita_e_gravacao():
    item = "SSD 256GB SATA III 6Gb/s; 2,5\"; leitura ≥500MB/s; gravação ≥450MB/s; 3D NAND"
    assert falhas("Armazenamento", item, "SSD PCYES PY256 256GB SATA III 2,5\" LEITURA 550MB/S ESCRITA 400MB/S - SSD25PY256")


def test_painel_va_sem_alternativa_reprova_oled():
    item = "Monitor 32\" plano VA 4K UHD 3840x2160 60Hz, HDR10, FreeSync, 1 DP + 2 HDMI"
    assert falhas("Monitor", item, "MONITOR SAMSUNG 32 ODYSSEY OLED G8 4K 240HZ HDMI DP")
    assert not any("painel" in x for x in falhas("Monitor", item, "MONITOR SAMSUNG 32 UHD 4K IPS HDMI DISPLAY PORT"))
    item2 = "Monitor LED ≥19,5\" Full HD; painel VA ou compatível"
    assert not any("painel" in x for x in falhas("Monitor", item2, "MONITOR 21,5 TN FULL HD HDMI"))


def test_ssd_m2_comprimento():
    item = "SSD NVMe M.2 2280 500GB; leitura ≥3.000MB/s; gravação ≥2.000MB/s"
    assert falhas("Armazenamento", item, "SSD ZILIA 512GB PCIE M.2 NVME 2242 GEN4 LEIT. 4700 MB/S GRAV. 2600 MB/S")
    assert not falhas("Armazenamento", item, "SSD LEXAR 512GB NQ780 M.2 2280 NVME PCIE GEN 4 X4 LEITURA 5000MB/S GRAVACAO 2500MB/S")


def test_mouse_laser_reprova_optico():
    assert falhas("Teclado/Mouse", "Mouse padrão laser USB com fio; branco", "MOUSE OPTICO USB GAMER MG-80WH BRANCO C3TECH")


def test_optico_ou_laser_aceita_optico():
    item = "Kit teclado + mouse sem fio; ABNT2; mouse ≥1000 DPI óptico/laser"
    assert not any("laser" in x for x in falhas("Teclado/Mouse", item, "KIT TECLADO E MOUSE SEM FIO MOUSE OPTICO 1200 DPI"))


def test_monitor_tamanho_comercial():
    item = "Monitor LED 24\" widescreen; Full HD; sem interatividade; ajuste inclinação; bivolt; garantia 12m"
    assert not any("tela" in x for x in falhas("Monitor", item, "MONITOR AOC 23,8 LED FULL HD 24B30HM2 / 100HZ / 1MS / WVA / HDMI / VGA"))
    assert any("tela" in x for x in falhas("Monitor", item, "MONITOR 21,5 VA FULL HD / 1XHDMI / 1XVGA"))


def test_monitor_minimo_nao_aceita_menor():
    assert any("tela" in x for x in falhas("Monitor", "Monitor LED ≥20\", resolução ≥1600x900, HDMI e/ou VGA", "MONITOR SKUL 19,5\" OFFICE LED 5MS HDMI+VGA"))


def test_nobreak_entrada_saida_bivolt_juntas():
    item = "Nobreak 3,2kVA interativo; senoidal por aproximação (PWM); entrada/saída bivolt; 12 tomadas NBR"
    prod = {"nome": "NOBREAK TS SHARA UPS SENOIDAL 3200VA 2 BATERIAS 12 TOMADAS BIVOLT AUTOMATICO",
            "specs": {"Tensão Entrada": "115/220V Bivolt Automático", "Tensão Saída": "Bivolt Manual 115V/220V"}}
    from criterios import comparar
    assert not [k for s, k, _ in comparar("Nobreak", item, prod).res if s == "FALHA" and "entrada" in k]


def test_nobreak_entrada_saida_220_juntas():
    item = "Nobreak/estabilizador 5kVA; entrada/saída 220V; 8 tomadas + borneira"
    prod = {"nome": "NOBREAK X 5KVA ENTRADA 115V SAIDA 115V", "specs": {"Tensão Entrada": "115V", "Tensão Saída": "115V"}}
    from criterios import comparar
    assert [k for s, k, _ in comparar("Nobreak", item, prod).res if s == "FALHA" and "entrada" in k]


def test_kit_nome_com_ficha_longa():
    specs = {"Marca": "C3 Tech", "Part Number": "303040780100", "EAN": "7898555217546", "Largura (bruto) [m]": "0.14",
             "Profundidade (bruto) [m]": "0.52", "Teclado Frequência": "2.4Ghz", "Padrão Teclado": "ABNT2"}
    prod = {"nome": "KIT TECLADO E MOUSE SEM FIO K-W20BK PRETO C3TECH", "specs": specs}
    from criterios import comparar
    assert not [k for s, k, _ in comparar("Teclado/Mouse", "Kit teclado + mouse sem fio; ABNT2; USB wireless", prod).res if s == "FALHA"]


# Desclassificação 15/dez/2026 (item 3, monitor SKUL SM2155MSW): TR pedia painel WVA ou equivalente,
# ângulo de visão 178° e redução de luz azul; SKUL é TN 160°/120°. O filtro saía ✅: "wva" não casava
# com \bva\b e ângulo/luz azul não eram checados.
ITEM_WVA = ("Monitor LED 21,5\" Full HD; painel WVA ou equivalente; ângulo de visão 178°/178°; "
            "tecnologia de redução de luz azul; HDMI e VGA")


def res(item, nome, specs=None):
    c = comparar("Monitor", item, {"nome": nome, "specs": specs or {}})
    return {k: s for s, k, _ in c.res}


def test_skul_tn_so_nome_nao_sai_atende():
    r = res(ITEM_WVA, "MONITOR SKUL 21,5\" OFFICE LED 5MS HDMI+VGA WHITE - SM2155MSW")
    for crit in ("painel ângulo amplo (IPS/VA)", "ângulo de visão", "redução de luz azul"):
        assert r.get(crit) in ("?", "FALHA"), (crit, r)


def test_tn_com_ficha_falha_painel_e_angulo():
    r = res(ITEM_WVA, "MONITOR SKUL 21,5 SM2155MSW",
            {"Painel": "TN", "Ângulo de visão": "160° (H) / 120° (V)"})
    assert r["painel ângulo amplo (IPS/VA)"] == "FALHA"
    assert r["ângulo de visão"] == "FALHA"


def test_ips_178_low_blue_atende():
    r = res(ITEM_WVA, "MONITOR LG 21,5 IPS FULL HD HDMI VGA 22MK430H",
            {"Painel": "IPS", "Ângulo de visão": "178º/178º", "Recursos": "Low Blue Light, Flicker Free"})
    assert "FALHA" not in r.values() and "?" not in r.values(), r


def test_va_e_equivalente_a_wva():
    r = res(ITEM_WVA, "MONITOR AOC 21,5 VA", {"Painel": "VA", "Ângulo de visão": "178/178"})
    assert r["painel ângulo amplo (IPS/VA)"] == "OK"


def test_item_sem_exigencia_nao_cria_criterio():
    r = res("Monitor LED 21,5\" Full HD HDMI", "MONITOR SKUL 21,5 SM2155MSW", {"Painel": "TN"})
    assert not {"painel ângulo amplo (IPS/VA)", "ângulo de visão", "redução de luz azul"} & r.keys()


# TR real de Osasco (item 3, Cotação L103) traz "178°" sem "ângulo de visão" — o ângulo não era checado
ITEM_OSASCO = ("Monitor ≥21,5\" Full HD; painel WVA/equivalente; 178°; contraste ≥1000:1; HDMI + VGA; VESA; "
               "inclinação; redução luz azul")


def test_angulo_sem_rotulo_no_item():
    r = res(ITEM_OSASCO, "MONITOR SKUL 21,5 SM2155MSW", {"Painel": "TN", "Ângulo de visão": "160° (H) / 120° (V)"})
    assert r["ângulo de visão"] == "FALHA" and r["painel ângulo amplo (IPS/VA)"] == "FALHA"


def test_angulo_sem_rotulo_no_produto():
    r = res(ITEM_OSASCO, "MONITOR LG 21,5 IPS LOW BLUE LIGHT", {"Características": "Painel IPS, 178°/178°"})
    assert r["ângulo de visão"] == "OK", r


def test_angulo_par_hv_no_item_vale_o_menor():
    r = res("Monitor 21,5\" Full HD, 170/160, HDMI", "MONITOR TCN 21,5", {"Ângulo de visão": "170° H / 160° V"})
    assert r["ângulo de visão"] == "OK", r


def test_produto_sem_grau_nao_vira_angulo():
    # LG IPS saía "85°" lido de outra spec (medição 15/dez/2026)
    r = res(ITEM_OSASCO, "MONITOR LG 23,8 IPS", {"Ajuste": "inclinação 135/85", "Painel": "IPS"})
    assert r["ângulo de visão"] == "?", r


def test_angulo_nao_confunde_resolucao():
    r = res("Monitor 21,5\" resolução 1680x1050, 75Hz", "MONITOR X 21,5 1680X1050 TN", {})
    assert "ângulo de visão" not in r


def test_angulo_rotulado_ignora_marketing():
    # texto Mazer real: modelo "24ba85" e "srgb de 99%" coladas no rótulo viravam 85° e 99°
    r = res(ITEM_OSASCO, "MONITOR LG 23,8 IPS", {"Descrição": "amplo ângulo de visão.Além da conexão USB-C, o monitor 24BA85"})
    assert r["ângulo de visão"] == "?", r
    r = res(ITEM_OSASCO, "MONITOR LENOVO 27 IPS", {"Descrição": "ângulo de visão (178/178) e gama de cores sRGB de 99%"})
    assert r["ângulo de visão"] == "OK", r
    r = res(ITEM_OSASCO, "MON 21.5 TCN", {"Ângulo de visão": "H170°/V160°"})
    assert r["ângulo de visão"] == "FALHA", r


# Mazer tem a CHAVE "Tecnologia de Tela IPS/WVA" em toda ficha: "ips" na chave fazia todo monitor passar
# em "painel IPS" (achado 15/dez/2026: AOC 24B3HMF2 VA saía ✅ p/ item IPS — Cotação L109)
def test_chave_ips_wva_da_mazer_nao_conta_como_ips():
    r = res("Monitor 23,8\" IPS Full HD; 178°; HDMI", "MONITOR AOC 23,8 LED FULL HD 24B3HMF2 / VA / 100HZ",
            {"Tipo de Tela": "LED VA", "Tecnologia de Tela IPS/WVA": "VA"})
    assert r["painel IPS"] == "FALHA", r


def test_ips_wva_nao_da_mazer_e_painel_estreito():
    r = res(ITEM_WVA, "MONITOR AOC 18,5 LED E970SWHNL / HDMI / VGA",
            {"Tipo de Tela": "LCD LED Wide", "Tecnologia de Tela IPS/WVA": "Não"})
    assert r["painel ângulo amplo (IPS/VA)"] == "FALHA", r


def test_ips_wva_sim_da_mazer_e_ips():
    r = res("Monitor 27\" IPS Full HD; HDMI", "MONITOR LENOVO 27 FHD E27-40", {"Tecnologia de Tela IPS/WVA": "Sim"})
    assert r["painel IPS"] == "OK", r


@pytest.mark.parametrize("item", [
    "MONITOR LED 24\": painel IPS, VA ou equivalente/superior; Full HD",   # CAU-PE (Cotação L18)
    "Monitor LED 23,8–24 pol, IPS ou VA antirreflexo, Full HD",           # Capitania Paraná (L499)
    "Monitor 24\" painel IPS/VA Full HD",
    "Monitor 24\" painel IPS ou equivalente, Full HD",
    "Monitor 23,8\" a 24\", painel IPS ou tecnologia equivalente, Full HD",   # Senador Canedo 491/2026
])
def test_ips_com_alternativa_aceita_va(item):
    r = res(item, "MONITOR AOC 23,8 24B3HMF2 / VA", {"Tecnologia de Tela IPS/WVA": "VA"})
    assert r.get("painel IPS") != "FALHA" and r.get("painel ângulo amplo (IPS/VA)") == "OK", r


def test_ips_com_alternativa_reprova_tn():
    r = res("Monitor 24\" painel IPS ou equivalente, Full HD", "MONITOR AOC 18,5 E970SWHNL",
            {"Tecnologia de Tela IPS/WVA": "Não"})
    assert r["painel ângulo amplo (IPS/VA)"] == "FALHA", r


def test_angulo_meia_abertura_89_e_178():
    # ficha em meia-abertura: 89/89/89/89 = 178° (medição 15/dez/2026)
    r = res(ITEM_OSASCO, "MONITOR 19 IPS HD", {"Ângulo de visão": "89°/89°/89°/89°", "Painel": "IPS"})
    assert r["ângulo de visão"] == "OK", r


def test_angulo_total_e_meia_abertura_juntos():
    r = res(ITEM_OSASCO, "MONITOR 19 IPS HD", {"Ângulo de visão": "~180° (H:89° V:89°)", "Painel": "IPS"})
    assert r["ângulo de visão"] == "OK", r
