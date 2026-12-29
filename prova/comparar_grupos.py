"""Compara os grupos de uma leva com os do protótipo, antes das correções. Só mostra contagens.
Uso: python -m prova.comparar_grupos PASTA_DAS_FOTOS grupos_padrao.json"""
import json
import sys
from pathlib import Path

from relicario.calculo.correcoes import contar
from relicario.leva.analise import analisar


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    antigos = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["grupos"]
    r = analisar(Path(sys.argv[1]))
    novos = {str(k): g for k, g in enumerate(r.grupos)}
    a, n = {frozenset(g) for g in antigos.values()}, {frozenset(g) for g in r.grupos}
    faltam = {f for g in a for f in g} - {i.id for i in r.inventario.itens}
    print(f"Protótipo: {len(a)} grupos. Relicário: {len(n)} grupos e {r.avulsas} avulsas. Idênticos: {len(a & n)}")
    c = contar(novos, antigos, {i.id for i in r.inventario.itens})
    print("Correções para ficar igual ao protótipo: " + ", ".join(
        f"{k} {c[k]}" for k in ("dividir", "juntar", "tirar", "incluir", "total")))
    if faltam:
        print(f"Atenção: {len(faltam)} fotos dos grupos do protótipo não estão nesta pasta com o mesmo nome.")
    print("RESULTADO: " + ("grupos idênticos" if a == n else "há diferenças"))


if __name__ == "__main__":
    main()
