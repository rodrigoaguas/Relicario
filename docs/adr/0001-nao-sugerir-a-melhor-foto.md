# ADR 0001: Não sugerir a melhor foto

**Situação:** aceita. Decidida pelo dono do produto; registrada em 28/12/2026.

## Contexto

Em cada grupo, a pessoa escolhe entre fotos quase iguais. O protótipo tentou apontar a melhor por nitidez, olhos, sorriso e enquadramento. O resultado ficou só 5 a 13 pontos acima de sortear o mesmo número de fotos.

## Opções

| Opção | A favor | Contra |
|---|---|---|
| Sugerir a melhor | Menos decisões para a pessoa | Quase não supera o sorteio e pode induzir descartes errados |
| Mostrar só indicadores técnicos | Ajuda a comparar sem direcionar | A decisão continua toda com a pessoa |
| Não mostrar nada | Mais simples | Perde uma ajuda objetiva, como a diferença de nitidez |

## Decisão

O programa não sugere qual foto manter. Mostra apenas nitidez relativa, luz e resolução. A escolha depende de quem importa na foto e da emoção da cena, que as medidas não captam.

## Consequências

- Não há nota geral, foto recomendada, pré-seleção nem ordenação por qualidade.
- A rapidez precisa vir da tela e do teclado, e não de automação.
- O código de sugestão do protótipo (`sugerir.py`, `discordancias.py`, `marcar.py`) não é reaproveitado.
- As escolhas ficam registradas no computador e permitem reavaliar o tema depois do MVP.

**Fontes:** [brief](../brief-relicario.md), seções 2, 5 e 9; [aprendizados](../APRENDIZADOS.md), seções 2 e 4.
