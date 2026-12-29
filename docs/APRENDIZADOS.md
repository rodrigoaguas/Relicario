# Relicário: aprendizados do protótipo

Protótipo encerrado em 28/12/2026. Este documento resume o que funcionou, o que foi abandonado e por quê, os números finais, as medidas e os pesos do agrupamento e as licenças. O código do protótipo não faz parte deste repositório. O produto em si está descrito em `brief-relicario.md`. Não há fotos nem nomes de arquivos de fotos aqui.

Foram usadas duas levas de teste, cópias de fotos reais:

| | Leva 1 | Leva 2 |
|---|---|---|
| Fotos | 634 (604 JPG, 30 PNG) e 12 vídeos | 634 JPG |
| Aparelhos | 1 principal (586 fotos), 1 secundário (9), 39 sem marca (PNG e cópias) | 1 |
| Com data no EXIF | 623 | 634 |
| Com GPS | 597 | 634 |
| Abaixo de 2 MP | 7 | 0 |

## 1. O que funcionou

### Agrupamento por "tentativas da mesma foto"
A pergunta certa não é "são parecidas?", e sim "a pessoa tentava a mesma foto ou já partiu para outra?". Percorrer a sequência de cada aparelho e decidir, foto a foto, se começou outra tentativa funcionou bem melhor que juntar por semelhança.

Para medir, o usuário corrigiu os grupos e essa versão virou o gabarito. Ele foi dividido em duas partes por sorteio fixo de dias: a de ajuste (62 grupos e 415 fotos) e a reservada (31 grupos e 219 fotos), que só foi usada uma vez, no fim.

| Correções até o gabarito (dividir, juntar, tirar, incluir) | Método antigo | Método novo |
|---|---|---|
| Parte de ajuste (62 grupos) | 76 | 30 |
| **Parte reservada (31 grupos)** | **38** (10 dividir, 28 tirar) | **22** (5 juntar, 10 tirar, 7 incluir) |
| Grupos formados na parte reservada (gabarito: 31) | 28 | 36 |
| Avulsas na parte reservada (gabarito: 49) | 21 | 50 |

- **Erra para o lado certo.** Na parte reservada, o método novo nunca precisou dividir um grupo: ele separa mais, como pede a regra "na dúvida, separar". O antigo junta demais, com grupos de 17 a 47 fotos.
- **Decisões entre fotos seguidas:** 191 de 211 corretas.
- **Erros mais comuns:** separar o que era a mesma tentativa (15 casos, 11 deles por causa do sinal de pessoas) e juntar tentativas diferentes depois de uma pausa curta (5 casos).

### Tela de revisão feita para o teclado
- **Linha do tempo única:** grupos e trechos de avulsas, em ordem de data. Ver a avulsa ao lado do grupo do mesmo momento ajuda a decidir as duas.
- **Marcação:** P (fica), X (sai), U (tira a marca), F (fica só este, só nos grupos) e A (ficam todos). Avanço automático, carrossel circular e contagem antes de concluir.
- **Proteções:** segundo Enter quando nada fica, desfazer (Ctrl+Z) em tudo, inclusive nas ações de grupo, e posição lembrada ao reabrir.
- **Ajuste dos grupos na própria tela:** S divide, J junta, R tira e I inclui. As marcas pertencem ao item: mudar um grupo não apaga decisões, só deixa o grupo alterado pendente.
- **Avulsas na mesma tela dos grupos:** foto grande, faixa de miniaturas e zoom. A conclusão é registrada por item. Um item que vira avulso depois entra pendente e sem marca; um avulso incluído num grupo passa a seguir o grupo.

### Indicadores técnicos sem recomendação
Nitidez em três níveis, relativa à mais nítida do grupo, mais luz e resolução. Eles ajudam a comparar sem dizer qual foto escolher. Na leva 2, 58 de 105 grupos têm diferença de nitidez.

### Lixeira como forma de efetivar
Testada só com arquivos sintéticos, incluindo um de 2 GiB, numa pasta do Windows (`/mnt/c`) e numa do Linux:
- todos foram enviados, saíram da pasta e foram restaurados com o SHA-256 idêntico;
- no Windows, o arquivo de 2 GiB levou 2,0 s para ir à lixeira e 1,3 s para voltar.

Também foram recusados, mantendo o arquivo no lugar: o arquivo que mudou desde a análise, o maior que o limite da lixeira (com limite simulado) e a pasta onde não se consegue criar o arquivo de teste. A lixeira do C: tem limite de 25,8 GiB.

### Organização por leva
Cada pasta de fotos é uma leva, com resultados e decisões guardados à parte, e uma nova rodada reaproveita o que já foi calculado. Na leva 1, reprocessar leva 11 s.

## 2. O que foi abandonado, e por quê

| Abandonado | Por quê |
|---|---|
| **Sugerir a melhor foto** (nitidez, olhos, sorriso, enquadramento, pesos ajustáveis) | Ficou só 5 a 13 pontos acima de sortear o mesmo número de fotos. O único sinal claro foi o sorriso: a foto mantida tinha mais sorriso que a descartada em 64% dos pares. Nitidez, olhar e olhos fechados ficaram perto de 50%. A escolha depende de quem importa na foto e da emoção da cena, o que as medidas não captam. Os primeiros 94% de acerto eram ilusórios: a regra sugeria quase tudo |
| Ajuste automático dos pesos por busca aleatória | Decorou ruído. Na validação cruzada, as fotos mantidas sugeridas para descarte subiram de 8,5% para 14,6%, e a busca zerou critérios que faziam sentido |
| **Agrupar por semelhança visual e tempo, em estrela** | Juntava demais: na leva 1 eram 58 grupos, e foram precisas 118 correções até o gabarito. Ficou só para comparação |
| Favorita | Opcional e sem uso na decisão. Virou F, "fica só este, o resto do grupo sai" |
| Avulsas "ficam por padrão" | Muitas avulsas não são memória. Passaram a seguir a regra dos grupos: o que não foi marcado sai |
| Avulsas em grade, depois em páginas de 24, depois em blocos por dia | A grade não permite julgar a qualidade. A página de 24 cortava momentos de forma arbitrária. Os blocos por dia separavam as avulsas dos grupos. Venceu a linha do tempo única |
| Abas separadas para grupos e avulsas | O contexto entre os dois ajuda a decidir |
| Filtro "Provavelmente não veio da câmera" | Eliminado por decisão do usuário. Na leva 2 ele viria vazio |
| SFace (reconhecimento facial) | O README não informa a base de treino, que pode ter termos não comerciais. As pessoas foram comparadas pelo DINOv2 com recorte de rosto e tronco |
| pillow-heif (HEIC) | Os binários distribuídos são GPLv2. Nenhuma leva tinha HEIC |

## 3. Medidas e pesos do agrupamento (método adotado)

**Medidas por foto e por par de fotos próximas.** Cada foto é comparada com até 6 anteriores do mesmo aparelho, em até 15 minutos, e com fotos de outro aparelho em até 2 minutos:

| Sinal | Como é medido |
|---|---|
| Intervalo e ritmo | Tempo entre as fotos, e esse tempo dividido pela mediana das pausas vizinhas (ritmo local) |
| Semelhança visual | DINOv2 pequeno, foto inteira sem recorte, lado maior com 224 px e lados múltiplos de 14. Média do cosseno do CLS e da média dos patches |
| Composição | Pontos SIFT fora dos rostos e corpos, em 1024 px, com ajuste RANSAC. Mede pontos alinhados, proporção, escala (aproximação), deslocamento e giro. Mais a troca de orientação e de zoom (EXIF: zoom digital × distância focal equivalente) |
| Pessoas | Rostos pelo YuNet, confirmados pelo MediaPipe. Pessoa principal: área de pelo menos 25% do maior rosto. Recorte de rosto e tronco comparado pelo DINOv2, só entre fotos próximas, sem nome e sem guardar identidade |
| GPS | Só impede a união acima de 2 km |

**Pesos.** Regressão logística com os atributos padronizados; um peso positivo favorece "mesma tentativa". Foram calibrados só com a parte de ajuste e estão congelados em `config_tentativas.json`:

| Atributo | Peso | Atributo | Peso |
|---|---|---|---|
| semelhança visual | +0,68 | deslocamento | −0,30 |
| intervalo (log) | −0,53 | pontos de fundo alinhados | +0,23 |
| semelhança das pessoas | +0,44 | sem pessoas para comparar | −0,23 |
| troca de zoom | −0,40 | troca de orientação | −0,21 |
| mudança na quantidade de pessoas | −0,40 | proporção de pontos alinhados | +0,18 |
| ritmo | −0,36 | sem alinhamento possível | +0,14 |
| giro | −0,14 | aproximação (escala) | −0,05 |

**Limiares:**
- **Nova tentativa:** começa quando a chance de ser a mesma fica abaixo de 0,7.
- **Retorno à mesma composição:** é unido com chance de pelo menos 0,7, em até 5 minutos.
- **Cabeça virada:** o sinal de pessoas é neutralizado quando a foto seguinte volta a ser parecida (diferença de 0,15).
- **Entre aparelhos:** une com semelhança de pelo menos 0,75 e pessoas de pelo menos 0,6.
- **Foto sem hora confiável:** só entra num grupo se for cópia, com semelhança de pelo menos 0,9.

**Método antigo, para comparação:** semelhança de pelo menos 0,62 com a foto central, janela de 15 minutos, 0,85 com data incerta e GPS acima de 2 km.

**Indicadores técnicos** (`config_indicadores.json`):
- **Nitidez:** fotos levadas a 1600 px no lado maior. Variância do laplaciano no miolo dos rostos principais (pelo menos 25% da área do maior e 24 px). Se alguma foto do grupo não tem rosto principal, o grupo todo usa o melhor bloco de uma grade 4×4.
- **Níveis:** ●●● se a raiz da razão para a mais nítida é de pelo menos 0,75, ●●○ se é de pelo menos 0,5, e ●○○ abaixo disso.
- **Luz:** escura com média abaixo de 0,22 ou mais de 15% de pixels escuros; estourada com média acima de 0,78 ou mais de 8% de pixels estourados.
- **Resolução:** aparece quando a menor foto do grupo tem menos de 80% da maior.

## 4. Números finais

**Placa de vídeo (4 GB):**
- usada em fp32, sem nenhum vetor inválido (NaN);
- pico de 146 MiB nos vetores das fotos;
- o modelo processa 634 fotos em cerca de 5 s.

**Tempo de processamento de uma leva nova (leva 2):**

| Etapa | Tempo |
|---|---|
| Vetores | 37 s |
| Composição e pessoas | 178 s (rostos 155 s, pessoas 10 s, pares 13 s) |
| Indicadores | 144 s |
| **Total** | **cerca de 6 minutos** |

O gargalo é ler e reduzir os JPG de 12 MP e detectar rostos no processador.

**Leva 2, método novo, com as correções do usuário:**
- 115 grupos e 153 avulsas, em 70 trechos de avulsas;
- 185 unidades na linha do tempo.

**Sugestão da melhor foto (abandonada), nos 57 grupos de ajuste da leva 1:**

| | Favorita entre as sugeridas | Descartes identificados | Fotos mantidas sugeridas para descarte |
|---|---|---|---|
| Última versão | 83% | 46% | 28% |
| Sorteio do mesmo número de fotos | 71% | 39% | 36% |

## 5. Licenças (detalhes em `LICENCAS.md`)

| Situação | Itens |
|---|---|
| **Adotados** | Pillow (MIT-CMU), PyTorch (BSD-3), transformers (Apache-2.0), DINOv2 pequeno (código e pesos Apache-2.0), OpenCV headless (Apache-2.0, com FFmpeg LGPL), YuNet (MIT), MediaPipe e Face Landmarker (Apache-2.0), SIFT do OpenCV (patente expirada), Send2Trash (BSD-3), lixeira do Windows por APIs do sistema |
| **Recusados** | DINOv3 (licença própria), Cell-DINO e XRay-DINO (não comerciais), dlib 68 pontos e pesos do InsightFace (não comerciais), SuperPoint (restritiva) |
| **Não adotados** | pillow-heif (binários GPLv2), SFace (base de treino desconhecida), LightGlue (desnecessário com SIFT) |

**Atenção:** o MediaPipe instala junto o pacote completo do OpenCV, que embute Qt (LGPLv3). Revisar antes de distribuir.

## 6. Lições de método
- **Separar a parte de avaliação e não olhar para ela** foi o que mostrou que a sugestão não funcionava, e que o agrupamento novo funcionava.
- **Comparar sempre com o sorteio do mesmo número de fotos.** Um percentual alto sozinho enganou na primeira rodada.
- **Com cerca de 30 grupos na avaliação, cada grupo vale uns 3 pontos percentuais.** Diferenças pequenas não significam nada.
- **Guardar resultados intermediários** permitiu mudar regras e limiares em segundos, sem reprocessar as fotos.
- **Testes com levas sintéticas** acharam falhas reais, como uma leva sem pessoas que travava o método novo, sem expor fotos reais.
