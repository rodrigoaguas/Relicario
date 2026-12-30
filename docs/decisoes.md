# Decisões menores

Escolhas feitas durante o desenvolvimento que não estavam no [brief](brief-relicario.md) nem pedem um [ADR](adr/). Podem mudar com o uso. Se uma delas mudar, atualize esta página.

## Análise

| Decisão | Por quê |
|---|---|
| Até 6 fotos são analisadas ao mesmo tempo, uma por núcleo físico | Com 4, a conta passava da meta de 3 minutos para 634 fotos |
| O modelo visual roda junto com a leitura, uma foto por vez | Cada foto analisada fica salva inteira, e uma interrupção não perde as anteriores |
| O rosto é confirmado pelo modelo Face Landmarker, do MediaPipe, aberto pelo OpenCV. A biblioteca MediaPipe não é usada | Ela envia métricas de uso ao Google, sem opção para desligar. Em 409 fotos reais, a troca manteve iguais os 90 grupos e todos os níveis de nitidez; 11 de 641 rostos tiveram resposta diferente |
| Zoom ou distância focal inválidos no EXIF são neutros | Um sinal que não pode ser medido não deve separar fotos |
| Uma pasta que contém os dados do programa é recusada | Ele analisaria as próprias miniaturas |

## Abrir uma pasta com subpastas

| Decisão | Por quê |
|---|---|
| Se há fotos soltas e também em subpastas, o programa pergunta a cada abertura | A pessoa pode alternar entre as duas revisões |
| O destaque vai para a revisão já começada. Sem nenhuma, ou com as duas, vai para "Só as fotos soltas" | É a menor e a que menos baixa arquivos |
| As duas revisões da mesma pasta não abrem ao mesmo tempo | Evita decidir a mesma foto em duas janelas |

## Revisão

| Decisão | Por quê |
|---|---|
| "Mesma cena" são grupos seguidos, com até 5 minutos entre eles, alguma foto parecida e sem GPS distante | Só informa: não muda os grupos |
| Um Enter conclui quando algo fica e tudo foi visto. Senão, a tela pede o segundo | A contagem está sempre à vista |
| Nos trechos, o segundo Enter é pedido quando nada do que está pendente fica | Um item novo em um trecho já concluído sairia com um só Enter |
| Em um grupo concluído, marcar "sai" na única foto que ficava reabre o grupo | As outras saíam porque aquela ficava |
| Se a foto que ficava some da pasta, o grupo volta a pendente | Mesmo motivo |
| Um arquivo que some ou fica ilegível sai de vista, mas suas decisões continuam guardadas | Uma falha passageira não pode custar trabalho |
| Um item só conta como visto quando sua imagem aparece na tela | Passar rápido demais não é ver |
| C compara o item atual com o seguinte. Vendo só os escolhidos, compara até 4 | Cabe na tela |
| A rodinha vai da foto inteira até o dobro do zoom da tecla Z, em passos de 25%. Z volta à foto inteira | Aproxima só o necessário, no ponto que interessa |
| Na aproximação leve, a tela usa a versão reduzida | Evita abrir o arquivo inteiro sem ganho de detalhe |
| O banco guarda os grupos de antes das correções | Permite contar as correções de cada leva ([ADR 0002](adr/0002-agrupar-por-tentativas.md)) |

## Vídeos

| Decisão | Por quê |
|---|---|
| J e I só juntam itens do mesmo tipo | Um grupo é de tentativas da mesma foto ou de vídeos da mesma cena |
| A hora vem, nesta ordem, da hora local gravada pela Apple, do nome do arquivo e do MP4. No Android, a duração é descontada da hora do MP4 | O Android grava a hora ao fechar o arquivo. Não foi confirmado para cada marca |
| Sem fuso no arquivo, vale o do computador | É o melhor palpite. Vídeos de viagem podem ficar fora de ordem |
| Vídeos recebidos por mensageiro ficam com data incerta | A data é a do recebimento |
| A velocidade escolhida vale também para os vídeos seguintes, até fechar a pasta | Quem revisa muitos vídeos não precisa escolher de novo em cada um |
| A barra do vídeo só funciona com ele aberto, tocando ou em pausa | Antes disso, um clique toca o vídeo desde o começo |
| Levar a barra ao fim com o vídeo tocando volta à miniatura. Em pausa, mostra o último quadro | É o mesmo que acontece quando o vídeo termina sozinho |
| O zoom só funciona em fotos | Pode ser acrescentado depois |

## Envio à Lixeira

| Decisão | Por quê |
|---|---|
| No Windows, o envio só é liberado por uma prova feita em cada computador, e refeita se `relicario/lixeira.py` mudar | Os limites da Lixeira dependem do Windows de cada um |
| A etapa se chama "Aplicar decisões", e o botão final diz exatamente o que faz, como "Enviar 34 fotos à Lixeira" | Nome genérico para a etapa, nome exato para a ação sobre os arquivos |
| Concluir a última unidade pendente abre a conferência | É o passo seguinte natural. Nada é enviado sem confirmação |
| A tecla E abre a conferência a qualquer momento | O brief não previa atalho |
| Um arquivo restaurado pela Lixeira volta pendente e sem marca | A pessoa o resgatou de propósito |
| Se a foto que ficava no grupo sumiu ou mudou, as outras não são enviadas | Elas saíam porque aquela ficava |
| Se uma política do Windows define o limite da Lixeira, o programa recusa o envio | As fontes divergem sobre como calcular esse limite |
| No Linux, o envio não pede prova prévia | O programa só move dentro do mesmo disco, e a lixeira não tem limite. O teste com arquivo próprio continua a cada envio |
| No Linux, o arquivo recebe um código sorteado no nome dentro da lixeira | Nunca toma o lugar de outro. O gerenciador de arquivos mostra o nome original e o devolve ao restaurar |
| No Linux, pastas de rede são recusadas | O padrão permite recusar, e a lixeira delas costuma não aparecer para a pessoa |
| No WSL, o envio é recusado | O que fosse enviado não apareceria na Lixeira do Windows |
| A listagem ignora as pastas de lixeira na raiz de um disco | O que já foi descartado voltaria à revisão |
| Um envio apaga o histórico de desfazer | Não há como desfazer decisões sobre o que já saiu |

## Medição da qualidade

| Decisão | Por quê |
|---|---|
| O acerto é medido contra um gabarito feito só para isso (`prova/gabarito.py`), e não pelas correções do uso normal | No uso, um grupo imperfeito passa sem correção quando não atrapalha a escolha |
| O gabarito é montado do zero, sem mostrar os grupos do programa | Ver a proposta influencia o julgamento |
| Itens marcados como dúvida ficam fora da conta | Onde a pessoa hesita, não há resposta certa para cobrar do programa |
| Cerca de 30% dos itens, em dias inteiros sorteados, ficam reservados. `prova/avaliacao.py` só os usa com `--reservada`, para conferir uma mudança já escolhida | Ajustar e conferir com as mesmas fotos daria um acerto ilusório |
| Rostos e nitidez são julgados em amostras (`prova/gabarito_amostras.py`), uma foto por cena e um par por grupo | Julgar todas as fotos custaria muito, e as da mesma cena repetem o mesmo acerto ou erro |
| A confirmação de rostos continua como está, mesmo recusando rostos de verdade | Em 102 fotos, o programa achou 130 de 163 rostos com 50 pixels ou mais e aceitou 7 de 165 caixas falsas. Quatro regras que acham mais rostos foram testadas: os grupos pediram de 54 a 57 correções, contra 53, e a nitidez não mudou |
| Os níveis de nitidez continuam como estão | Em 65 pares, a diferença grande apareceu na foto certa em 7 de 9 casos e nunca na errada. Entre fotos parecidas, a própria pessoa tem dificuldade de julgar |
| Os números do protótipo servem de histórico, não de referência | A validação recomeçou do zero em 29/12/2026, com outra pasta |

## Cuidados para quem mexe no código

- **Cancelar uma exclusão definitiva:** o pywin32 ignora o valor devolvido por `PreDeleteItem`. Só uma exceção cancela.
- **Arquivo maior que a Lixeira:** `PreDeleteItem` pode indicar que o item iria para a Lixeira quando ele seria apagado de vez. Por isso existem a conferência prévia e a opção `FOF_WANTNUKEWARNING`. Não retire nenhuma das duas.
- **Telemetria do ONNX Runtime:** no Linux, só a variável `ORT_DISABLE_TELEMETRY`, definida em `relicario/__init__.py` antes de a biblioteca ser carregada, impede o identificador e o envio de eventos. Chamar `disable_telemetry_events()` não basta. Um teste confere.
- **Mover no Linux:** use só `os.rename`. `shutil.move` copia e apaga quando o destino fica em outro disco.
- **Confirmação de rostos:** `confirmacao.py` repete os passos e os limites da biblioteca MediaPipe, com que o agrupamento foi calibrado. Mudar um deles pode mudar os grupos.
- **Modelo visual:** a conversão `Xenova/dinov2-small` falha com fotos que não são quadradas.
- **Testes com vídeo:** `QTest.qWait` trava com um vídeo tocando. Use um laço de eventos.
- **GPS:** duas fotos distantes podem cair no mesmo grupo se houver entre elas uma sem GPS. O comportamento veio do protótipo e foi mantido.

## Ainda não verificado

- Os limites do agrupamento de vídeos foram calibrados com poucos grupos: 16 no ajuste e 9 na conferência.
- A ordem dos vídeos reais na linha do tempo não foi conferida especificamente.
- Não se sabe se o Windows remove itens antigos algum tempo depois de a Lixeira passar do limite. O programa nunca o ultrapassa.
- No Linux, falta o uso por uma pessoa em um computador com área de trabalho. Os testes foram feitos no Ubuntu do WSL e em um contêiner.
- No Linux, a restauração pela janela do GNOME ou do KDE não foi testada. O comando `gio trash --restore` (2.80) erra nomes com acento, mesmo em arquivos enviados pelo próprio `gio`.
- A análise de 634 fotos em até 3 minutos é uma projeção (2,8 minutos), feita com 160 fotos sintéticas.
