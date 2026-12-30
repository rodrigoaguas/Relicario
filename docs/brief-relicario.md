# Brief do produto: Relicário

> Do celular, só fica o que é memória.

Itens marcados com **[suposição]** ainda não foram confirmados pelo dono do produto.

## 1. Problema

Depois de descarregar o celular, é preciso escolher entre várias fotos quase iguais e eliminar o que não é memória. É um trabalho longo e repetitivo. Por isso ele é adiado, e o acervo de fotos fica incompleto ou bagunçado.

## 2. Solução

O Relicário agrupa bem, e a pessoa escolhe rápido.

O programa lê uma pasta, reúne as fotos e os vídeos da mesma cena e oferece uma tela de revisão feita para decidir pelo teclado. No fim, envia os descartes para a lixeira do sistema. O que fica permanece na mesma pasta, intocado.

**O programa não sugere qual foto é a melhor.** O protótipo mostrou que essa escolha depende de quem importa na foto e da emoção da cena: uma foto borrada com uma expressão linda pode valer mais que a nítida. Já o agrupamento depende de sinais objetivos: semelhança da imagem, horário e localização.

## 3. Usuário e contexto

- Uso pessoal, em um computador comum, sem exigir placa de vídeo.
- Aplicativo desktop para Windows e Linux ([ADR 0009](adr/0009-funcionar-tambem-no-linux.md)). O WSL serve só para o desenvolvimento.
- O usuário copia os arquivos do celular manualmente e pode juntar os de mais de um celular.
- O acervo definitivo fica no OneDrive, em pastas por ano e evento. O usuário organiza e leva o resultado para lá por conta própria.
- Tudo é processado no computador, sem serviços externos.
- Futuro possível: código aberto ou venda de licença. Só entram bibliotecas e modelos que permitam uso comercial.

## 4. Agrupamento

Dois conceitos que não se misturam:

- **Grupo:** fotos que competem entre si, das quais o usuário escolhe. Existe só na revisão e não vira pasta.
- **Evento:** pasta do acervo, como "Aniversário". O MVP não trata de eventos.

### Princípio

Um grupo reúne **várias tentativas de fazer a mesma foto**. A pergunta não é "são parecidas?", e sim "a pessoa tentava a mesma foto ou já partiu para outra?".

### Critérios, do mais forte ao mais fraco

| Critério | O que observar |
|---|---|
| Ritmo | A pausa em relação ao ritmo do momento, e não um limite fixo de minutos |
| Quem fotografou | Cada celular forma sua própria sequência |
| Composição | O fundo se alinha entre as fotos? Mede aproximação (aberto ou fechado), deslocamento da câmera e troca entre vertical e horizontal. Zoom e lente do EXIF ajudam |
| Quem está na foto | Se são as mesmas pessoas, e não só quantas. A comparação é feita apenas entre fotos próximas, sem dar nome nem guardar identidade |
| Semelhança visual geral | Elimina o que claramente não combina. Não decide sozinha |
| GPS | Só impede a união de fotos distantes |

**Nunca separam:** expressão, olhos, foco, luz e pequenas mudanças de pose ou recorte. São as diferenças entre as quais o usuário quer escolher.

### Método

1. Separar as fotos por celular e percorrer cada sequência em ordem, decidindo a cada foto se começou outra tentativa.
2. Unir os casos em que a pessoa voltou à mesma composição pouco depois.
3. Unir as tentativas equivalentes de celulares diferentes.
4. Calibrar os pesos com as correções de grupo feitas pelo usuário em uma leva de referência. Depois de calibrados, os pesos ficam congelados: uma leva nova não os altera sem decisão expressa. O método antigo, por semelhança visual e tempo, fica só para comparação.

### Regras

1. Na dúvida, separar. Grupos da mesma cena aparecem em seguida, com a indicação "mesma cena, grupo 2 de 3", e juntar custa uma tecla (J).
2. Um rosto que some em uma única foto pode ser só uma cabeça virada. A mudança de pessoas pesa mais quando se mantém em fotos seguidas ou quando a composição também muda.
3. Desconhecidos ao fundo, com rostos muito pequenos em relação aos principais, não contam.
4. Um sinal que não pode ser medido é neutro.
5. Uma foto que fica sozinha vira avulsa. Ela é revisada como as demais e pode ser descartada (seção 6). Ela aparece na linha do tempo junto dos grupos do mesmo momento.
6. Mudar os limites não apaga decisões já tomadas.

### Vídeos

Formam grupo quando os períodos de gravação (início + duração) se sobrepõem ou quando foram gravados em sequência com quadros parecidos. São candidatos: o usuário decide se é a mesma cena.

### Uso do GPS

O GPS é um reforço, quando existir. Basta calcular a distância entre coordenadas, sem descobrir o nome do lugar e sem usar a internet.

| Onde | Perto | Longe |
|---|---|---|
| Fotos semelhantes | Neutro: estar no mesmo lugar não torna as fotos parecidas | Impede o agrupamento |
| Vídeos sobrepostos | Reforça que é a mesma cena | Descarta a hipótese de mesma cena |

1. A comparação só vale quando os dois itens têm GPS. Sem ele, o resultado é neutro: valem a data e o conteúdo, sem penalidade.
2. Um item sem GPS pode entrar em um grupo que tem.
3. "Perto" e "longe" são limites configuráveis, com uma faixa neutra entre eles. Ponto de partida, a ajustar com dados reais: perto até 300 m, longe acima de 2 km.

## 5. Tela de revisão (principal valor do produto)

### Uma linha do tempo única

Grupos e avulsas aparecem juntos, em ordem de data. Um ajuda a entender o outro: a avulsa vista ao lado do grupo do mesmo momento é mais fácil de julgar, e o grupo fica mais claro com o que veio antes e depois.

1. A linha do tempo tem dois tipos de unidade: o **grupo** e o **trecho de avulsas**. Cada unidade entra pela hora da sua primeira foto.
2. Um trecho reúne as avulsas seguidas até o próximo grupo ou até a virada do dia. Trechos curtos não são unidos. Avulsas com data incerta formam um trecho próprio, no fim.
3. ↑ ↓ passa de uma unidade à outra, e Enter conclui a unidade e segue para a próxima pendente, seja grupo ou trecho.
4. O trecho de avulsas tem uma indicação discreta, que não polui a tela: as fotos dele não competem entre si.

### Decidir em dois passos

1. **Triagem:** percorrer o grupo e marcar cada item como "fica" ou "sai".
2. **Final:** ver só os escolhidos, lado a lado ou um a um, para reduzir ainda mais.

- É possível manter uma foto, várias ou nenhuma.
- Ao concluir o grupo, os itens sem marca saem. O programa mostra antes a contagem ("2 ficam, 6 saem") e avisa se algum item nem chegou a ser visto.
- Se nenhum item ficar, o programa pede um segundo Enter.
- Só sai o que pertence a um grupo ou trecho de avulsas já concluído. O que ainda não foi revisado nunca é descartado.
- As marcas pertencem ao item. Se um grupo é dividido ou juntado, as marcas continuam, e só o grupo alterado volta a ficar pendente.
- Concluir um grupo leva direto ao próximo pendente.
- Tirar a marca (U) de um item em um grupo já concluído reabre o grupo, que volta a ficar pendente. As outras marcas continuam.

### Atalhos de teclado

Toda ação da revisão tem atalho. P, X e U seguem o Lightroom. **[suposição: teclas a validar no uso]**

| Tecla | Ação |
|---|---|
| ← → | Item anterior ou seguinte |
| ↑ ↓ | Grupo ou trecho anterior ou seguinte |
| 1 a 9 | Ir direto ao item |
| P | Fica |
| X | Sai |
| U | Tirar a marca |
| F | Fica só este, o resto do grupo sai (só em grupos) |
| A | Ficam todos |
| V | Alternar entre ver todos e ver só os escolhidos (só em grupos) |
| C | Comparar lado a lado (no trecho de avulsas, com o item seguinte) |
| Z | Zoom, sincronizado na comparação |
| Rodinha do mouse | Aproximar ou afastar a foto no ponto apontado, também sincronizado |
| T | Mostrar ou esconder os indicadores técnicos |
| Espaço | Tocar ou pausar o vídeo |
| L | Mudar a velocidade do vídeo: 1x, 1,25x, 1,5x ou 2x |
| Clique na barra do vídeo | Ir para aquele ponto; também vale arrastar |
| Enter | Concluir o grupo ou o trecho e ir ao próximo pendente |
| Ctrl + Z | Desfazer |
| S | Dividir o grupo a partir deste item |
| J | Juntar com o grupo seguinte |
| R | Tirar este item do grupo |
| I | Incluir no grupo um item avulso de horário próximo |
| ? | Mostrar os atalhos |

- Avanço automático após P, X ou U, com opção de desligar.
- Tudo também funciona com o mouse.

### Indicadores técnicos

Ajudam a comparar fotos parecidas, sem indicar qual escolher.

| Indicador | Como aparece |
|---|---|
| Nitidez | Três níveis (●●● ●●○ ●○○), em relação à mais nítida do grupo. Medida nos rostos principais ou, sem rostos, na área mais nítida |
| Luz | "Escura", "estourada" ou nada, quando está normal |
| Resolução | Só aparece quando há diferença dentro do grupo |

1. Diferenças pequenas recebem o mesmo nível, para não sugerir uma precisão que não existe.
2. A nitidez é medida com todas as imagens levadas ao mesmo tamanho, para que uma cópia reduzida e o original usem a mesma régua. Só contam os rostos confirmados e principais, sem os desconhecidos ao fundo.
3. O grupo todo usa a mesma régua: se alguma foto não tem rosto principal, todas são medidas pela área mais nítida.
4. Não há nota geral, foto recomendada nem mudança na ordem das fotos.
5. A nitidez só é comparável dentro do grupo. Por isso não aparece nos trechos de avulsas, que mostram só a luz.
6. A tecla T mostra ou esconde os indicadores.

### Não se perder

1. O carrossel é circular: do último item volta ao primeiro.
2. A posição fica sempre visível ("7 de 9"), junto de uma faixa de miniaturas com o item atual em destaque.
3. Na volta ao início ou ao fim, um aviso breve informa: "Voltou à primeira". Ele não interrompe nem exige clique.
4. As miniaturas mostram a marca (fica ou sai) e quais itens ainda não foram vistos.
5. Ao ver só os escolhidos, a tela indica isso claramente: "Só escolhidas: 2 de 3".
6. O progresso geral aparece sempre, único: unidades concluídas, total e espaço a liberar. O espaço conta só o que sai de grupos e trechos já concluídos.

### Rapidez

- Trocar de foto deve parecer instantâneo: versões reduzidas prontas e itens vizinhos já carregados.
- Cada decisão é salva na hora. Dá para fechar e continuar depois do mesmo ponto.

## 6. Itens avulsos

Avulsos são os itens que não entraram em grupo. Muitos não são memória, e por isso passam por revisão própria, com o mesmo peso da revisão dos grupos. Estar sozinha não dá a uma foto mais chance de ficar. Para decidir se ela passa no mínimo de qualidade, é preciso vê-la com detalhe.

1. Aparecem na linha do tempo da seção 5, em trechos entre os grupos, com a mesma tela: foto grande, faixa de miniaturas, zoom e comparação.
2. Vale a mesma regra dos grupos: o usuário marca o que fica e conclui o trecho com Enter. **O que não foi marcado sai.** A tecla A mantém o trecho inteiro. A contagem aparece antes de concluir ("4 ficam, 20 saem"), com aviso de item não visto. Se nenhum item ficar, o programa pede um segundo Enter.
3. Nos trechos não há F ("fica só este") nem V ("só os escolhidos"), porque as avulsas não competem entre si. Também não há nitidez relativa.
4. **A conclusão é registrada por item.** Enter conclui só os itens do trecho que estão à vista.
5. Um item que vira avulso depois, por R, S ou mudança de grupo, entra pendente e sem marca no trecho do seu momento, mesmo que as avulsas vizinhas já estejam concluídas. Ele não herda a marca que tinha no grupo.
6. Um avulso incluído em um grupo deixa as decisões de avulso e passa a seguir a revisão do grupo. Se o grupo já estava concluído, volta a ficar pendente.
7. Concluir não reorganiza a linha do tempo. Só as ações de grupo (S, J, R, I) mudam onde um trecho começa e termina.
8. Tirar a marca (U) de um avulso já concluído o devolve a pendente. Um item sem marca nunca fica concluído.
9. Vídeos podem ser ordenados por tamanho, para começar pelos que mais ocupam espaço.

## 7. Efetivação

1. Nada acontece com os arquivos durante a revisão. Marcar é só marcar.
2. Ao terminar, o programa mostra o resumo: quantos ficam, quantos saem e o espaço envolvido. O usuário pode rever as miniaturas de tudo o que sai, por dia e na ordem da linha do tempo, com grupos e avulsas juntos. Uma marca discreta indica os itens em cujo lugar nada fica: as avulsas e os grupos que saem inteiros.
3. Com a confirmação, os descartes vão para a **lixeira do sistema operacional**.
4. O que fica não é movido, renomeado nem alterado.
5. É possível efetivar só a parte já concluída e continuar o resto depois.
6. Para desfazer, o usuário restaura pela lixeira. O programa guarda a lista do que enviou.
7. O espaço em disco só é liberado quando a lixeira é esvaziada. O resumo avisa isso.

### Segurança da lixeira

Nem toda pasta tem lixeira. Em pastas de rede, em alguns discos externos e para arquivos maiores que o limite da lixeira, o sistema pode apagar de vez.

1. Antes de efetivar, o programa testa com um arquivo próprio se a lixeira funciona naquela pasta.
2. Se não funcionar, ou se um arquivo não couber, ele **não apaga**: avisa e mantém o arquivo.
3. Os descartes vão sempre para a lixeira do sistema em uso, Windows ou Linux. No WSL, usado no desenvolvimento, o programa analisa e revisa, mas não efetiva: o que fosse enviado não apareceria na Lixeira do Windows.

## 8. Fluxo principal

1. Indicar a pasta e aguardar o agrupamento. Cada pasta é uma leva, com resultados e decisões guardados à parte. Se ela tem fotos soltas e também subpastas com fotos, o programa pergunta se a revisão é só das soltas ou de tudo. São duas levas separadas. Reabrir a mesma pasta continua do ponto em que parou e reaproveita o que já foi calculado.
2. Revisar a linha do tempo: grupos e avulsas, em ordem de data.
3. Conferir o resumo e confirmar: os descartes vão para a lixeira.

## 9. Escopo

### MVP

- O fluxo acima, para fotos e vídeos.

### Depois do MVP

- Organização em pastas por ano e evento.
- Outros motivos de separação de grupos que o uso revelar.
- Reconhecimento de documentos, objetos e rótulos entre os avulsos.
- Sugestão da melhor foto, se o programa puder aprender quem importa e o gosto do usuário. As escolhas feitas no MVP ficam registradas no computador e podem servir de base.
- Compactação e corte de vídeos.
- Importação direta do celular, comparação com o acervo, backup.

### Fora do escopo

- Edição de fotos, aplicativo para celular, uso simultâneo em dois computadores.

## 10. Regras invioláveis

1. O programa nunca apaga em definitivo: só envia para a lixeira, após confirmação.
2. Sem lixeira disponível, nada é descartado.
3. O que fica não é movido, renomeado nem alterado.
4. O usuário só apaga as fotos do celular depois de conferir o resultado.
5. O desenvolvimento e os testes usam apenas cópias, nunca o acervo real.

## 11. Riscos

| Risco | Como tratar |
|---|---|
| Grupos ruins fazem a revisão render menos | Medir quantas correções cada leva exige e facilitar dividir, juntar e tirar |
| Separar demais espalha fotos que competiam entre si | Mostrar grupos da mesma cena em seguida e medir quantas vezes o usuário junta grupos |
| A lixeira pode não existir ou apagar de vez | Teste prévio e recusa em descartar sem lixeira (seção 7) |
| A pasta indicada pode estar no OneDrive: o descarte some também na nuvem e para quem compartilha a pasta | Reconhecer pastas do OneDrive e avisar antes de efetivar |
| Um arquivo pode mudar ou sumir entre a análise e a efetivação | Conferir tamanho e data antes de enviar. Se mudou, pular e avisar |
| Decidir rápido demais causa descartes por engano | Desfazer na revisão, contagem antes de concluir, aviso de item não visto e resumo final |
| Uma avulsa esquecida sem marca sai, e não há outra parecida no lugar dela | Contagem na tela, segundo Enter quando nada fica, miniaturas do que sai no resumo final e lixeira |
| Muitos trechos de uma avulsa só pedem um Enter cada | Medir no uso. Se pesar, considerar unir trechos curtos do mesmo dia |
| Um trecho de avulsas pode ser julgado como se fosse um grupo | Indicação discreta do tipo de unidade, sem F, V nem nitidez relativa nos trechos |
| O medidor de nitidez pode errar com fundo desfocado, ruído ou rosto pequeno | Medir nos rostos, no mesmo tamanho de imagem, e usar só três níveis |
| Lentidão ao trocar fotos de 12 MP ou mais | Versões reduzidas e carregamento antecipado. Arquivo inteiro só no zoom |
| O Windows pode capturar algum atalho | Testar todos no Windows e evitar combinações reservadas |
| Horário de vídeo em UTC ou no fim da gravação | Converter e testar com vídeos de celulares diferentes |

## 12. Critérios de sucesso **[suposição]**

- Nenhum arquivo perdido: todo descarte pode ser restaurado da lixeira.
- Revisar uma leva em menos da metade do tempo do processo atual.
- No máximo 1 em cada 10 grupos precisa de correção. Referência de 29/12/2026: 2,6 correções a cada 10 grupos de fotos ([ADR 0002](adr/0002-agrupar-por-tentativas.md)). Rever a meta com o uso real.
- Uma revisão completa pode ser feita sem tocar no mouse.
- O usuário quer usar de novo na leva seguinte.

## 13. Questões em aberto

1. **Mínimo de qualidade nos avulsos.** Hoje os avulsos mostram só a luz. Decidir se entra um aviso de qualidade absoluta, como "muito tremida" ou "fora de foco", que exigiria mudar a regra da seção 5 sobre nitidez.
2. **Fotos HEIC.** A biblioteca usual para abrir HEIC (pillow-heif) é distribuída com componentes GPLv2. Decidir antes do produto como aceitar HEIC sem conflitar com a seção 3. As levas de teste até agora só tinham JPG e PNG.
3. **Continuar sem baixar.** Quem recusa o download dos arquivos que estão só na nuvem não abre a pasta. Decidir se entra uma opção para revisar só o que já está no computador.
4. **Ordenar vídeos por tamanho.** O item 9 da seção 6 prevê essa ordem, mas ela conflita com a linha do tempo única por data. Ainda não foi feita.
5. **Vídeo visto.** Hoje um vídeo conta como visto quando a miniatura aparece. Decidir se deve contar só depois de tocado.
