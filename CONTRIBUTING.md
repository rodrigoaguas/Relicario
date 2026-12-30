# Como contribuir

Antes de propor uma função nova, abra uma issue. O [brief](docs/brief-relicario.md) define o escopo, e as decisões já tomadas estão em [docs/adr](docs/adr/).

## Regras

- **Nunca inclua fotos, vídeos, miniaturas nem resultados de análise** no repositório, em issues ou em pull requests. Capturas de tela, só com imagens sintéticas.
- **Testes usam apenas arquivos sintéticos**, criados pelo próprio teste.
- **Nada é apagado em definitivo.** Só `relicario/lixeira.py` (Windows) e `relicario/lixeira_linux.py` tocam nas fotos, e um teste confere isso.
- **Os pesos do agrupamento estão congelados** ([ADR 0002](docs/adr/0002-agrupar-por-tentativas.md)).
- **Licenças:** antes de propor uma biblioteca ou modelo, confira na fonte oficial a licença do código e a dos pesos. Só entra o que permite uso comercial ([ADR 0005](docs/adr/0005-so-licencas-com-uso-comercial.md)). Registre em [LICENCAS.md](LICENCAS.md).
- Interface e documentos em português do Brasil, com os termos do [glossário](GLOSSARY.md).

## Preparar e testar

Instale como descrito no [README](README.md). Depois, na pasta do projeto, no Windows:

```powershell
$py = "$env:LOCALAPPDATA\Relicario\ambiente\Scripts\python.exe"
& $py -m unittest discover -s testes -t . -p "teste_*.py"
```

No Linux:

```bash
py=~/.local/share/Relicario/ambiente/bin/python
$py -m unittest discover -s testes -t . -p "teste_*.py"
```

Cada sistema pula os testes da lixeira do outro. O GitHub roda os dois a cada envio.

Se você mudar `relicario/lixeira.py`, refaça também a prova da lixeira descrita no README e informe o resultado no pull request.

Para experimentar sem fotos reais, gere uma leva sintética em uma pasta nova. No Linux, troque `& $py` por `$py`:

```powershell
& $py -m testes.leva_sintetica PASTA_NOVA
```

## Licença das contribuições

As contribuições seguem a licença do projeto, a [Apache-2.0](LICENSE).
