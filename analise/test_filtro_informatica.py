"""Testes do filtro_informatica.py — descrições no formato real do PNCP."""
import pytest

from filtro_informatica import classificar_item, item_valido_valor, objeto_eh_servico, selo_get

CASOS = [
    ("NOBREAK 1500VA BIVOLT COM 6 TOMADAS", "Nobreak", "sim"),
    ("Nobreak 1,2 kVA, entrada bivolt automática", "Nobreak", "sim"),
    ("NOBREAK 10KVA SENOIDAL ONLINE", "Nobreak", "nao"),
    ("No-break 2.200 VA", "Nobreak", "sim"),
    ("Nobreak para computador", "Nobreak", "talvez"),
    ("ESTABILIZADOR 300VA", "Estabilizador", "nao"),
    ('MONITOR LED 23,8" FULL HD', "Monitor", "sim"),
    ("Monitor 21,5 polegadas widescreen", "Monitor", "sim"),
    ("MONITOR 32 POLEGADAS 4K", "Monitor", "nao"),
    ("Monitor de vídeo LED", "Monitor", "talvez"),
    ("MONITOR MULTIPARAMÉTRICO PARA UTI", None, None),
    ("TECLADO USB ABNT2 PRETO", "Teclado/Mouse", "sim"),
    ("KIT TECLADO E MOUSE SEM FIO", "Teclado/Mouse", "sim"),
    ("Mouse óptico USB 1200 dpi", "Teclado/Mouse", "sim"),
    ("Mouse pad com apoio de punho", None, None),
    ("TECLADO MUSICAL 61 TECLAS", None, None),
    ("COMPUTADOR DESKTOP I5, 8GB, SSD 256GB, com teclado, mouse e monitor 21,5", "Computador", "talvez"),
    ("NOTEBOOK 15,6 CORE I5", "Notebook", "nao"),
    ("WEBCAM FULL HD 1080P COM MICROFONE", "Webcam", "nao"),
    ("HEADSET USB COM MICROFONE", "Headset/Fone", "sim"),
    ("PROJETOR MULTIMÍDIA 3500 LUMENS", "Projetor", "sim"),
    ("Tela de projeção retrátil 100 polegadas", None, None),
    ("SSD 480GB SATA III", "Armazenamento", "sim"),
    ("Impressora multifuncional laser", "Impressora", "nao"),
    ("Serviço de manutenção de nobreak", None, None),
    ("Toner para impressora HP", None, None),
    ("Bateria para nobreak 12V 7Ah", None, None),
    ("Arroz tipo 1", None, None),
    # achados reais 19/nov/2026 (primeira coleta, termo Nobreak)
    ("Tomógrafo Computadorizado Odontológico capacidade: até 150", None, None),
    ("Autoclave Para Esterilização tipo: horizontal de solo, funcionamento: pré vácuo, com impressora", None, None),
    ("Aparelho Ultrassonografia frequência emissão: 1 e 3, voltagem: 110 / 220, com teclado", None, None),
    ("Computador Portátil (Notebook): que esteja em linha de produção pelo fabricante", "Notebook", "nao"),
    ("Monitor De Imagem E Cirurgia - Uso Médico tipo tela: tela em lcd colorida", None, None),
    ("Projetor Optótipos tipo: manual", None, None),
    ("Fonte Alimentação Ininterrupta características adicionais: mín 4 tomadas", "Nobreak", "talvez"),
    ("Fone Ouvido tipo: headset, comprimento fio: mínimo 1,5", "Headset/Fone", "sim"),
    ("Monitor Computador tamanho tela: 23 a 30, tipo de tela: led", "Monitor", "sim"),
    ("Monitor Imagem tamanho tela: 25, tipo tela: led", "Monitor", "sim"),
    ("MONITOR LED COM TAMANHO MÍNIMO DE 19,5 POLEGADAS", "Monitor", "sim"),
    ("NOBREAK: POTÊNCIA NOMINAL MÍNIMA DE 1.200 VA; - MÍNIMO DE 6 TOMADAS", "Nobreak", "sim"),
    ("SUPORTE: ARTICULADO DE PAREDE PARA TVS, MONITORES LCD", None, None),
    ("Bateria Recarregável tipo: estacionária e selada, para nobreak", None, None),
    ("CAIXA DE SOM COMPUTADOR. <p><strong>CAIXA DE SOM PARA COMPUTADOR, </strong>sistema de &aacute;udio", "Caixa de som", "sim"),
    ("Caixa Acústica aplicação: entretenimento, karaokê, bluetooth", "Caixa de som", "talvez"),
    ("Câmera Videoconferência características adicionais: webcam", "Webcam", "nao"),
    ("Microcomputador memória ram: superior a 8", "Computador", "talvez"),
    ("Memória Portátil Microcomputador capacidade memória: 128, interface: usb", "Armazenamento", "sim"),
    # achados 19/nov/2026 ao montar a planilha de cotação (itens que não são produto de informática)
    ("Aspirador Pó - Microcomputador potência: 60, voltagem: 110/220, características adicionais: aspirador e soprador", None, None),
    ("Fita Impressora material: resina, tipo impressora: fargo", None, None),
    ("Bobina Papel Impressora tipo papel: térmico, comprimento: 40, largura: 80", None, None),
    ("Peça / Acessório - Impressora / Copiadora, Tipo 3:Caixa Seca De Filamento, Aplicação 1:Impressora 3d", None, None),
    ("PEDESTAL CAIXA ACÚSTICA ALTURA: ABERTO MÁX. 1,90M", None, None),
    ("Caixa Acústica tipo: passiva, potência: 275 watts rms a 8 ohms, tamanho alto-falante: 12", None, None),
    ("Microfone tipo: lapela/headset, resposta freqüência: 40 hz a 18, tipo receptor: uhf", None, None),
    ("Apoio Punho Teclado material: espuma de poliuretano de baixa densidade", None, None),
    ("Monitor Imagem tamanho tela: 55, tipo tela: led, resolução imagem: 3840 x 2160", None, None),
    # achados 09/dez/2026 (varredura por data): RAM/HD sem as palavras "memória ram"
    ("Memória 8 GB DDR4 2666 MHz para desktop", "Armazenamento", "sim"),
    ("MÓDULO DE MEMÓRIA 16GB DDR5 SODIMM", "Armazenamento", "sim"),
    ("HD EXTERNO 2TB USB 3.0", "Armazenamento", "sim"),
    ("Disco Rígido capacidade: 1 TB, interface: sata", "Armazenamento", "sim"),
    ("Unidade Disco tipo: disco ssd, capacidade: 256", "Armazenamento", "sim"),
    # falsos positivos da mesma varredura
    ("Abafador Ruído Auricular material: polietileno, formato: semicircular", None, None),
    ("PROTETOR DESCARTAVEL DE FONE DE OUVIDO CONFECCIONADO COM TECIDO NAO-TECIDO", None, None),
    ("HEADSET COM MICROFONE ACOPLADO, COMPATIVEL COM AUDIOMETRO ADIOTEST MODELO AD 27.", None, None),
    ("BIELETA ESTABILIZADOR", None, None),
    ("Kit estabilizador celular tripe luz, led e microfone", None, None),
    ("Estabilizador - Fotografico número de eixos: 3 eixos", None, None),
    ("Peça/Componente Fonte Alimentação Ininterrupta aplicação: no-break apc symmetra", None, None),
    ("Fonte Alimentação Ininterrupta capacidade nominal: 1200, características adicionais 1: tempo", "Nobreak", "talvez"),
    ("ADITIVO PLASTIFICANTE E ESTABILIZADOR PARA ARGAMASSAS DE ASSENTAMENTO E REBOCO", None, None),
    ("Solução de limpeza auricular contendo e ácido salicílico / Frasco contendo 100 ml.", None, None),
]


@pytest.mark.parametrize("descricao,cat,cob", CASOS)
def test_classificar_item(descricao, cat, cob):
    assert classificar_item(descricao) == (cat, cob)


def test_selo():
    assert selo_get(["sim", "talvez"]) == "100% GET"
    assert selo_get(["sim", "nao"]) == "Parcial GET"
    assert selo_get(["nao"]) == "Fora da GET"
    assert selo_get([None]) == "Sem item de informática"


# Objeto do edital é serviço/locação (achado 19/nov/2026, 1ª coleta Nordeste): item
# "NOTEBOOK" num edital de locação de TI não é compra; "Monitor de Apoio" é cargo.
OBJETOS = [
    ("REGISTRO DE PREÇOS PARA FUTURA E EVENTUAL CONTRATAÇÃO DE EMPRESA(S) ESPECIALIZADA(S) PARA PRESTAÇÃO "
     "CONTINUADA DE SERVIÇOS DE LOCAÇÃO DE EQUIPAMENTOS DE TECNOLOGIA DA INFORMAÇÃO", True),
    ("Contratação, com vigência inicial de 4 (quatro) anos, de serviços de outsourcing de impressão", True),
    ("Credenciamento de pessoas físicas e/ou MEI para a prestação de serviços de Monitor de Apoio ao Transporte", True),
    ("AQUISIÇÃO DE EQUIPAMENTOS DE INFORMÁTICA PARA AS SECRETARIAS MUNICIPAIS", False),
    ("Registro de preços para aquisição de material de informática e prestação de serviço de instalação", False),
    ("SRP PARA CONTRATAÇÃO DE EMPRESA PARA FORNECIMENTO DE NOBREAKS E ESTABILIZADORES", False),
    ("", False),
]


@pytest.mark.parametrize("objeto,esperado", OBJETOS)
def test_objeto_servico(objeto, esperado):
    assert objeto_eh_servico(objeto) is esperado


def test_valor_unitario_absurdo_nao_conta():
    # "NOTEBOOK I5" a R$871 mil/un (Caucaia/CE) — lote ou erro de digitação, mesmo teto do pneu
    assert item_valido_valor(871274.25) is False
    assert item_valido_valor(4500.0) is True
    assert item_valido_valor(None) is True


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


# Fix round 1 (16/dez/2026): falsos positivos achados na medição contra a base real.
CASOS_FP_FIX1 = [
    # F2: gaveta/case para HD não é SSD
    ("GAVETA DISCO RIGIDO 2,5 USB 3.0", None),
    ("Case para HD externo 2,5 polegadas USB", None),
    # F3: teclado sintetizador é instrumento musical
    ("TECLADO SINTETIZADOR PROFISSIONAL DE 61 TECLAS COM SENSIBILIDADE AO TOQUE", None),
    # F4: conversor de vídeo cita monitor no meio
    ("CONVERSOR VIDEO COMPATIBILIDADE: MONITORES E CAMERAS DE VIDEO, CONECTOR ENTRADA: USB/HDMI", None),
    # F5: código numérico no início não pode derrubar a exclusão por início
    ("9140-CABO VGA PARA MONITOR 1,5M VGA X VGA", None),
    # guardas: item real com código no início continua classificado
    ("0007349 - Webcam Full HD1080P com microfone", "Webcam"),
    ("(ID154099) MONITOR DE VIDEO, Tecnologia Tela: IPS; Tamanho: 27", "Monitor"),
]


@pytest.mark.parametrize("descricao,esperado", CASOS_FP_FIX1)
def test_falsos_positivos_fix1(descricao, esperado):
    from filtro_informatica import categoria_item
    assert categoria_item(descricao) == esperado


def test_hd_externo_continua_ssd_no_foco():
    from filtro_informatica import categoria_foco
    assert categoria_foco("HD EXTERNO 1TB USB 3.0") == "SSD"


def test_manteiga_tablete_nao_e_tablet():
    from filtro_informatica import categoria_item
    assert categoria_item("Manteiga tablete 200g") is None


def test_projetor_iluminacao_nao_entra_no_foco():
    from filtro_informatica import categoria_foco
    assert categoria_foco("Projetor de iluminação pública LED 100W") is None
