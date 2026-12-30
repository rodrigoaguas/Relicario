---
title: "Arquitetura do MVP do Relicário"
status: aceita
updated: 2026-12-29
sources: [brief-relicario.md, APRENDIZADOS.md]
---

# Arquitetura do MVP do Relicário

Programa local, de um só usuário. O escopo é o do [brief](brief-relicario.md); os termos são os do [glossário](../GLOSSARY.md).

## Decisões já encerradas

- [0001: não sugerir a melhor foto](adr/0001-nao-sugerir-a-melhor-foto.md)
- [0002: agrupar por tentativas da mesma foto](adr/0002-agrupar-por-tentativas.md)
- [0003: o que não foi marcado sai](adr/0003-sem-marca-sai.md)
- [0004: sem arquivamento no MVP](adr/0004-sem-arquivamento-no-mvp.md)
- [0005: só licenças que permitam uso comercial](adr/0005-so-licencas-com-uso-comercial.md)
- [0006: aplicativo desktop em Qt](adr/0006-aplicativo-desktop-em-qt.md)
- [0007: limpar o acervo no OneDrive](adr/0007-limpar-o-acervo.md)
- [0008: nada é baixado da nuvem sem licença](adr/0008-nada-e-baixado-sem-licenca.md)
- [0009: funcionar também no Linux](adr/0009-funcionar-tambem-no-linux.md)

As escolhas menores estão em [decisões menores](decisoes.md).

## 1. Onde roda

**Decisão (28/12/2026, ampliada em 29/12/2026):** o Relicário é um aplicativo desktop que roda direto no Windows ou no Linux, com tela em Qt e sem servidor. O WSL serve só para o desenvolvimento.

- **Descartes:** cada sistema tem o seu módulo de lixeira, com as mesmas funções. No WSL, o programa analisa e revisa, mas recusa efetivar.
- **Código:** o mesmo nos dois ambientes, com caminhos por `pathlib` e sem comandos do shell.
- **Testes:** os de cada lixeira rodam no seu sistema, com arquivos sintéticos. Os demais rodam nos dois. O GitHub roda tudo no Windows e no Linux.
- **Primeira entrega:** comprovou no Windows o modelo visual, a lixeira e a tela. O protótipo só havia testado a lixeira do Windows pela ponte do WSL.

**Por quê:** é o cenário normal de quem usa o computador e dá acesso direto à lixeira. A velocidade pesou pouco: a ponte do WSL leu arquivos sintéticos do `C:` a 232 MiB/s.

## 2. O que vem do protótipo

**Decisão (28/12/2026):** trazer os cálculos sem mudar a matemática e reescrever o que os cerca. Os pesos foram calibrados com essas medidas; mudar tamanho de imagem, redução ou modelo os descalibra.

| Destino | O que entra |
|---|---|
| Mesma matemática | `vetores.py`, `composicao.py`, `tentativas.py` (só o agrupamento), `indicadores.py`, `correcoes.py`, classe `Rostos` de `medir.py`, `config_tentativas.json` e `config_indicadores.json` |
| Reescrever, com o protótipo como referência | Tela e regras da revisão (`selecao.py`, `revisao.py`), lixeira, inventário, caminhos e gravação |
| Fica para trás | Sugestão da melhor foto, método antigo, calibração e sorteios |

- **Cálculo separado do resto:** os módulos de cálculo recebem dados e devolvem dados. Não escolhem pastas nem gravam arquivos.
- **Regras da revisão sem tela:** marcar, concluir, desfazer e mudar grupos ficam em um módulo próprio. Os cenários dos testes atuais vêm junto.
- **Caminho único:** o caminho relativo de cada item é guardado sempre com `/`, no Windows e no WSL.
- **Vídeos:** agrupamento, miniatura e reprodução são feitos do zero. O protótipo só os reconhece no inventário.

**Critério de aceite:** a mesma leva sintética gera grupos idênticos no protótipo e no programa novo. A primeira parte é conferida por um teste automático. A comparação com fotos reais, prevista para a leva 2, não tem resultado registrado.

## 3. Onde ficam análise, miniaturas e decisões

**Decisão (28/12/2026):** cada leva tem uma pasta em `%LOCALAPPDATA%\Relicario\levas\` ou, no Linux, em `~/.local/share/Relicario/levas/`. Na pasta das fotos, o programa só cria o arquivo de teste da lixeira. Assim, as miniaturas não sobem para o OneDrive.

| O que | Onde | Se for perdido |
|---|---|---|
| Marcas, itens vistos, posição, grupos, conclusões, desfazer e lista de enviados à lixeira | `relicario.db` (SQLite) | Perde o trabalho da pessoa |
| Vetores e medidas | `analise/medidas.db` (SQLite), uma gravação por foto | O programa recalcula |
| Miniaturas | `miniaturas/` | O programa recria |

Cada ação da pessoa é uma transação: grava tudo ou nada. Atualizar o programa ou apagar `analise/` e `miniaturas/` nunca toca no banco.

**Ao reabrir uma leva:**
1. A leva é reconhecida pelo caminho da pasta. Pasta movida ou renomeada vira leva nova. As fotos soltas de uma pasta com subpastas podem ser uma leva à parte, com banco próprio; a trava é uma só para as duas.
2. Item com tamanho ou data diferente é analisado de novo e volta a pendente.
3. Antes da primeira decisão, tudo é reagrupado. Depois dela, itens novos se agrupam só entre si, e os grupos existentes não mudam.
4. As miniaturas dos descartes são apagadas depois da efetivação e recriadas se a foto for restaurada.

## 4. Segurança dos descartes

**No Windows (28/12/2026):** os descartes usam a interface do próprio sistema (`IFileOperation`, via pywin32), e não o Send2Trash. Ela permite cancelar antes de uma exclusão definitiva e informa onde o item ficou na lixeira. Sem o pywin32, o Send2Trash recorre em silêncio a uma chamada antiga, que não avisa quando apaga de vez.

**No Linux (29/12/2026):** um módulo próprio segue o [padrão de lixeira da freedesktop.org](https://specifications.freedesktop.org/trash/1.0/), o mesmo do GNOME e do KDE ([ADR 0009](adr/0009-funcionar-tambem-no-linux.md)).
- **Só move, nunca copia e apaga.** Mover dentro do mesmo sistema de arquivos acontece por inteiro ou não acontece.
- **Escolhe a lixeira do disco:** a pessoal, se as fotos estão no mesmo sistema de arquivos dela; senão, a da raiz do disco em que estão.
- **Recusa** pastas de rede, discos virtuais e lixeiras que não pertencem ao usuário.
- **Anota a origem antes de mover**, para que qualquer gerenciador de arquivos possa restaurar.

**Cada efetivação:**
1. **Testa a lixeira** com um arquivo próprio, enviado e localizado na lixeira. Se falhar, nada é descartado.
2. **Confere o espaço:** a soma dos descartes precisa caber no espaço livre da lixeira, porque o Windows pode remover de vez os itens mais antigos quando ela passa do limite. Se não couber, avisa e não envia nada. O padrão do Linux não tem limite.
3. **Confere cada arquivo:** pertence à leva, está concluído como "sai" e tem o mesmo tamanho e data da análise. Se algo mudou, fica onde está.
4. **Envia um por um**, com registro no banco antes e depois. Se o programa cair, ao reabrir verifica o arquivo em andamento.
5. **Confirma a chegada:** só conta como enviado o que foi localizado na lixeira. Arquivo sumido sem confirmação interrompe o lote e gera aviso.

**Proteções permanentes:**
- Só os módulos da lixeira tocam nas fotos. Um teste automático falha se outro módulo apagar, mover ou renomear algo fora da pasta de dados.
- Não existe código para esvaziar a lixeira nem apagar itens dentro dela.
- Pastas do OneDrive geram um aviso extra antes de efetivar.
- Arquivos só na nuvem são listados sem baixar. A análise pergunta antes de baixar, e o envio só aceita o que tem cópia no computador.

**Bloqueio até comprovar, no Windows:** a efetivação só é liberada depois de testes no Windows, com arquivos sintéticos, de envio, restauração, arquivo grande demais, lixeira quase cheia e lixeira desligada. Falta também confirmar a remoção automática dos itens mais antigos.

**Resultado (28/12/2026):** a prova passou. Arquivo maior que o limite total da lixeira era apagado de vez sem aviso ao programa; agora, além da conferência prévia, o Windows pergunta antes. A remoção automática não ocorreu logo depois de passar do limite; o programa continua sem ultrapassá-lo.

**Conferência no Linux (29/12/2026):** em um Ubuntu 24.04 limpo, com arquivos sintéticos, o `gio` (do GNOME) e o `trash-cli` listaram o que o programa enviou, com nome e pasta de origem, e os arquivos restaurados voltaram idênticos. Entre discos, o sistema recusou o movimento, e o arquivo ficou no lugar. Aqui não há bloqueio prévio: não existe limite que leve o sistema a apagar de vez, e o teste com arquivo próprio continua a cada efetivação.

## 5. Desempenho, só com o processador

**Decisão (28/12/2026):** o programa não usa a placa de vídeo. O modelo visual (DINOv2) roda no processador pelo ONNX Runtime, em fp32, dentro dos mesmos processos que leem as fotos. Substitui a decisão do mesmo dia de usar a placa quando houvesse.

**Por quê:** a placa economizava 17 s por leva de 634 fotos (4 s contra 21 s) e levava a instalação a 4,3 GB. Sem ela e sem o PyTorch, o ambiente ocupa 0,8 GB, e o modelo, 85 MB.

**Calibração preservada:** o modelo é uma conversão do mesmo DINOv2. Um teste compara os vetores com os do protótipo em fotos 4:3 e 16:9, horizontais e verticais. Trocar o arquivo do modelo exige passar nesse teste.

**Onde está o tempo:** o modelo leva cerca de 20 s para 634 fotos (medido no Windows, com imagens sintéticas). O protótipo gasta quase 5 dos 6 minutos abrindo fotos e achando rostos, duas vezes. Por isso:
1. **Uma leitura só** para composição, rostos, indicadores e miniatura grande, a partir da mesma redução para 1600 px. O modelo visual mantém a redução própria.
2. **Fotos em paralelo**, em processos separados: um por núcleo físico, até 6. Com 4, a meta de tempo não era atingida.
3. **Retomada por foto:** cada foto analisada é salva, e um erro em uma não para as outras.
4. **Tela livre:** análise e abertura de fotos rodam fora da tela, que nunca trava.
5. **Revisão instantânea:** miniaturas prontas antes de começar e fotos vizinhas já carregadas. O original só é aberto no zoom.

**Metas no Windows, medidas com arquivos sintéticos:**
- **Trocar de foto em até 0,1 s:** cumprida. Mediana de 5 ms e pior caso de 39 ms. Para repetir, use `prova/medir_revisao.py`.
- **Analisar 634 fotos em até 3 minutos:** projeção de 2,8 minutos, a partir de 160 fotos. Falta confirmar com uma leva inteira.

## Organização do código

| Parte | Responsabilidade | Não pode |
|---|---|---|
| `calculo/` | Vetores, composição, rostos, agrupamento, indicadores e vídeos | Escolher pastas ou gravar arquivos |
| `leva` | Inventário, caminhos, banco, cache e ordem da análise | Alterar a pasta das fotos |
| `revisao` | Regras: marcar, concluir, desfazer, mudar grupos, linha do tempo | Conhecer a tela ou tocar em arquivos |
| `lixeira` e `lixeira_linux` | Teste, envio e confirmação, um por sistema | Decidir o que sai |
| `tela/` | Janela em Qt: mostrar e receber comandos | Conter regras da revisão ou alterar as fotos |

A tela chama as demais partes diretamente. O cálculo não depende de nenhuma delas.

**Base técnica:** Python 3.14, uma só lista de dependências com versões travadas, as do protótipo mais ONNX Runtime, PySide6 e pywin32, e sem PyTorch, transformers e Send2Trash. Os modelos vêm na instalação. Depois dela, o programa funciona sem internet.

## Ordem de entrega

As cinco entregas do MVP foram concluídas em 28/12/2026:

1. **Prova no Windows:** instalação, modelo, lixeira e uma tela de ensaio, com um vídeo HEVC. Tudo com arquivos sintéticos. Só a prova da lixeira continua no repositório, porque libera o envio em cada computador.
2. **Análise:** inventário, cálculos e grupos idênticos aos do protótipo.
3. **Revisão de fotos:** regras, tela e retomada.
4. **Efetivação:** resumo, confirmação e lixeira.
5. **Vídeos:** agrupamento, miniatura e reprodução.

## Adiado de propósito

- **Formato da instalação:** hoje é um roteiro simples, o `instalar.py`. Um instalador `.exe` fica para quando houver outros usuários. O que fazer antes de distribuir está em [LICENCAS.md](../LICENCAS.md).

## Questões em aberto do produto

Estão na seção 13 do [brief](brief-relicario.md). Até haver decisão sobre HEIC, esses arquivos são listados como não analisados e nunca descartados.
