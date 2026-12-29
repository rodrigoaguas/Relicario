"""Abre o Relicário. Uso: python -m relicario [PASTA]"""
import sys
from pathlib import Path


def main():
    if len(sys.argv) > 2:
        sys.exit(__doc__)
    from relicario.tela import app  # aqui, para os processos da análise não carregarem a tela
    sys.exit(app.main(Path(sys.argv[1]) if len(sys.argv) == 2 else None))


if __name__ == "__main__":
    main()
