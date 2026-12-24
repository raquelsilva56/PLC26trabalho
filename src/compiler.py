#!/usr/bin/env python3
"""
fortran_compiler.py - Compilador de Fortran 77 para a EWVM.

Uso:  python3 fortran_compiler.py [-o saida.vm] programa.f

Fases: lexer -> parser (a análise semântica e a geração de código fazem-se
nas ações do parser, como no calc.py do professor).
Se não houver -o, o código é escrito para <programa>.vm.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import parser as parser_f77


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compilador de Fortran 77 para a EWVM")
    ap.add_argument("ficheiro", help="programa Fortran (.f)")
    ap.add_argument("-o", dest="saida", help="ficheiro de saída (.vm)")
    args = ap.parse_args(argv)

    with open(args.ficheiro, encoding="utf-8") as f:
        texto = f.read()
    try:
        codigo = parser_f77.compilar(texto)
    except ValueError as e:
        print(f"{args.ficheiro}: erro\n{e}", file=sys.stderr)
        return 1

    saida = args.saida or os.path.splitext(args.ficheiro)[0] + ".vm"
    with open(saida, "w", encoding="utf-8") as f:
        f.write(codigo)
    print(f"{args.ficheiro} -> {saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())