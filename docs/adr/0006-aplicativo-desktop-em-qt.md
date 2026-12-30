# ADR 0006: Aplicativo desktop em Qt

**Situação:** aceita. Decidida pelo dono do produto em 28/12/2026. Ampliada em 29/12/2026: o programa funciona também no Linux ([ADR 0009](0009-funcionar-tambem-no-linux.md)).

## Contexto

O brief previa a interface no navegador, herdada do protótipo no WSL. Agora o programa roda direto no Windows, para um só usuário. A tela do protótipo serve só de referência e será reescrita. A revisão depende de teclado, troca rápida de fotos e zoom.

## Opções

| Opção | A favor | Contra |
|---|---|---|
| Página no navegador | Já conhecida do protótipo | Exige servidor; o navegador disputa atalhos; não parece um programa |
| HTML em janela própria (pywebview) | Visual fácil de refinar | Mantém servidor interno e duas linguagens; vídeos dependem do Edge |
| Qt (PySide6) | Só Python, sem servidor; controle do teclado e das imagens | Tela mais trabalhosa; obrigações da LGPL |
| Tela em C# | Mais integrada ao Windows | Duas linguagens, com o cálculo à parte |

## Decisão

O Relicário é um aplicativo desktop para Windows, com tela em Qt Widgets (PySide6) e sem servidor. A tela chama as regras da revisão diretamente.

## Consequências

- Não há porta aberta nem comunicação entre tela e servidor para proteger.
- Faixa de miniaturas, comparação lado a lado e zoom sincronizado são componentes próprios. É o maior custo.
- Trabalho demorado roda fora da tela, para ela não travar.
- **Licença:** Qt Widgets, Qt Multimedia e o FFmpeg que o acompanha estão disponíveis sob LGPL. Módulos do Qt oferecidos só sob GPL são proibidos ([ADR 0005](0005-so-licencas-com-uso-comercial.md)). Ao distribuir, é preciso cumprir as obrigações da LGPL, como incluir os avisos e permitir a troca da biblioteca.
- **Aparência:** estilo do Windows 11, fonte Segoe UI, um só conjunto de ícones e fundo escuro e neutro na revisão. Cores e medidas ficam em um único lugar. Abrir pasta usa a janela do sistema.

**Conferido em 28/12/2026:** uma tela de ensaio, no Windows e com arquivos sintéticos, trocou fotos de 12 MP em 4 ms (mediana), deu zoom, comparou fotos lado a lado e tocou um vídeo HEVC com som. Não foi preciso recorrer ao HTML em janela própria. O ensaio saiu do repositório quando a tela definitiva ficou pronta; `prova/medir_revisao.py` mede a atual.

**Fontes:** [Qt Widgets](https://doc.qt.io/qt-6/qtwidgets-index.html) e [Qt Multimedia](https://doc.qt.io/qt-6/qtmultimedia-index.html), licenças conferidas em 28/12/2026; [brief](../brief-relicario.md), seções 3, 5 e 11.
