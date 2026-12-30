# Relicário

> Do celular, só fica o que é memória.

O Relicário ajuda a limpar pastas de fotos e vídeos. Ele agrupa as tentativas da mesma foto e abre uma revisão rápida pelo teclado. Você escolhe o que fica, e os descartes vão para a lixeira do sistema. Funciona no Windows 11 e no Linux.

O programa **não sugere qual foto é a melhor**: a escolha é sua. Ele mostra só indicadores técnicos, como nitidez e luz.

**Situação:** em desenvolvimento, sem instalador pronto. Use primeiro em cópias das suas fotos. O suporte ao Linux é recente e foi menos usado que o do Windows.

## Como é

As imagens das capturas são desenhos feitos para o exemplo. No Linux, a tela é a mesma, com as letras do seu sistema.

**Um grupo de tentativas da mesma foto.** Marque o que fica e o que sai pelo teclado.

![Tela de revisão com cinco versões da mesma foto em miniaturas; a segunda, aberta, está marcada como "Fica"](docs/imagens/grupo.png)

**Comparação lado a lado, com zoom.** As bolinhas no canto mostram a nitidez de cada foto em relação à mais nítida do grupo.

![Duas fotos ampliadas lado a lado: a da esquerda nítida, com olhos fechados, e a da direita desfocada](docs/imagens/comparacao.png)

**Conferência antes do envio.** Nada vai para a Lixeira sem a sua confirmação.

![Lista em miniaturas das 11 fotos que saem, com o botão "Enviar 11 fotos à Lixeira"](docs/imagens/conferencia.png)

## O que ele faz

- Agrupa fotos pela sequência de cada celular, pela composição, pelas pessoas e pela semelhança.
- Agrupa vídeos gravados ao mesmo tempo ou em sequência, na mesma cena.
- Mostra grupos e fotos avulsas em uma só linha do tempo, com comparação lado a lado e zoom pela rodinha do mouse, no ponto apontado.
- Toca os vídeos em 1x, 1,25x, 1,5x ou 2x. Um clique na barra leva a qualquer ponto.
- Salva cada decisão na hora. Dá para fechar e continuar depois.
- Reconhece arquivos do OneDrive que estão só na nuvem e pergunta antes de baixá-los.

Aceita fotos JPG e PNG e vídeos MP4, MOV, M4V e 3GP. Arquivos HEIC ainda não são analisados e nunca são descartados.

## Segurança dos arquivos

- Durante a revisão, nenhum arquivo é tocado.
- Depois da sua confirmação, os descartes vão para a Lixeira. O programa não tem código para apagar em definitivo nem para esvaziá-la.
- O que você ainda não revisou nunca é descartado.
- O que fica não é movido, renomeado nem alterado.

Se o programa não conseguir usar a lixeira, ele avisa e deixa o arquivo onde está.

Em pastas do OneDrive, o descarte também some na nuvem e para quem compartilha a pasta.

## Privacidade

- **Suas fotos são processadas no seu computador.** O código do Relicário não acessa a internet; só o instalador faz isso, para baixar as dependências e os modelos.
- **O programa guarda dados em uma pasta própria:** miniaturas, medidas, coordenadas de GPS e decisões. Ela é `%LOCALAPPDATA%\Relicario` no Windows e `~/.local/share/Relicario` no Linux. Para remover os dados, apague essa pasta com o programa fechado. Você perde as revisões em andamento e a instalação, que fica no mesmo lugar.
- **O programa desliga a telemetria do ONNX Runtime**, a biblioteca que roda o modelo visual ([documentação](https://github.com/microsoft/onnxruntime/blob/v1.32.0/docs/Privacy.md)).
  - **No Linux**, ela criaria um identificador do computador e enviaria eventos à Microsoft. O programa a desliga antes de ela ser carregada. Em um teste, a análise não criou o identificador nem tentou se conectar à internet.
  - **No Windows**, um evento mínimo de inicialização pode ocorrer antes do desligamento. A versão instalada não usa funções de rede: o evento vai para o rastreamento do Windows (ETW), e o envio dele à Microsoft depende das suas configurações de diagnóstico.

## Instalar

Você precisa do [Python 3.14](https://www.python.org/downloads/) e do Git. Não é preciso ter placa de vídeo.

### Windows 11

A instalação ocupa cerca de 750 MB. No PowerShell:

```powershell
git clone https://github.com/rodrigoaguas/Relicario.git
cd Relicario
py -3.14 instalar.py
```

Depois, [libere o envio à Lixeira](#liberar-o-envio-à-lixeira-só-no-windows).

### Linux

Precisa de um computador com processador x86-64 e área de trabalho, como GNOME ou KDE. A instalação ocupa cerca de 1 GB. Foi testada no Ubuntu 24.04.

```bash
git clone https://github.com/rodrigoaguas/Relicario.git
cd Relicario
python3.14 instalar.py
```

- **Se a sua distribuição não tem o Python 3.14**, instale o [uv](https://docs.astral.sh/uv/getting-started/installation/) e rode `uv python install 3.14` antes.
- **Se faltar alguma biblioteca do sistema ao abrir o programa**, no Ubuntu e no Debian rode `sudo apt install libxcb-cursor0 libva-drm2 libxrandr2 libpulse0`.

No WSL, o programa analisa e revisa, mas não envia à lixeira. Nesse caso, use-o direto no Windows.

## Usar

Sempre na pasta do projeto. No Windows:

```powershell
$py = "$env:LOCALAPPDATA\Relicario\ambiente\Scripts\python.exe"
& $py -m relicario
```

No Linux:

```bash
~/.local/share/Relicario/ambiente/bin/python -m relicario
```

1. Abra uma pasta de fotos e aguarde a análise.
2. Revise cada grupo: **P** fica, **X** sai, **Enter** conclui. O que não foi marcado sai. A tecla **?** mostra todos os atalhos.
3. Confira o resumo e confirme o envio à Lixeira.

### A lixeira no Linux

Não é preciso liberar nada. O programa usa a mesma lixeira do GNOME, do KDE e de outros ambientes, e o que ele envia pode ser restaurado por ela. Em um pen drive ou outro disco, os descartes ficam na lixeira do próprio disco, na pasta oculta `.Trash-` seguida do número do seu usuário.

O programa só move arquivos dentro do mesmo disco: nunca copia e apaga. Por isso, **recusa pastas de rede e discos sem lixeira**. Se você configurou a sua lixeira para se esvaziar sozinha, isso vale também para o que o Relicário enviar.

### Liberar o envio à Lixeira (só no Windows)

No Windows, o envio vem **bloqueado**. Uma prova precisa confirmar, no seu computador, que o Windows não apaga arquivos de vez. Ela usa um disco virtual de 1 GB, na letra `R:`, e só arquivos criados por ela.

Em um PowerShell **como administrador**, crie o disco:

```powershell
powershell -ExecutionPolicy Bypass -File prova\disco_descartavel.ps1 criar
```

Em um PowerShell comum, rode a prova. Se o Windows perguntar se quer excluir algo, não responda: a pergunta fecha sozinha.

```powershell
& $py -m prova.prova_lixeira --disco R
```

De novo como administrador, remova o disco:

```powershell
powershell -ExecutionPolicy Bypass -File prova\disco_descartavel.ps1 remover
```

A prova precisa ser refeita se `relicario/lixeira.py` mudar.

## Saiba mais

- [Como contribuir](CONTRIBUTING.md)
- [Escopo e comportamento](docs/brief-relicario.md), [arquitetura](docs/arquitetura.md), [decisões](docs/adr/) e [decisões menores](docs/decisoes.md)
- [Glossário](GLOSSARY.md)
- [O que o protótipo ensinou](docs/APRENDIZADOS.md)

## Licença

[Apache-2.0](LICENSE). As bibliotecas e os modelos têm licenças próprias, listadas em [LICENCAS.md](LICENCAS.md).
