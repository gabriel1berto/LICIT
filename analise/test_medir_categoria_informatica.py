"""Testes da parte pura de medir_categoria_informatica.py (sem banco)."""
from medir_categoria_informatica import linhas_mudadas


def test_linhas_mudadas_so_as_que_diferem():
    linhas = [("N1", 1, "mouse", "Mouse"),    # igual: fora
              ("N1", 2, "teclado", None),     # None -> Teclado: entra
              ("N2", 1, "coisa", "SSD")]      # SSD -> None: entra (limpa)
    nova = {"mouse": "Mouse", "teclado": "Teclado", "coisa": None}.get
    assert linhas_mudadas(linhas, nova) == [("N1", 2, "Teclado"), ("N2", 1, None)]


def test_linhas_mudadas_vazio():
    assert linhas_mudadas([], lambda d: None) == []
