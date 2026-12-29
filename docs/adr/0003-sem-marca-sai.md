# ADR 0003: O que não foi marcado sai

**Situação:** aceita. Decidida pelo dono do produto; registrada em 28/12/2026.

## Contexto

Ao concluir um grupo ou trecho de avulsas, alguns itens podem estar sem marca. O programa precisa dar um destino a eles. Em geral ficam poucas fotos e saem muitas.

## Opções

| Opção | A favor | Contra |
|---|---|---|
| Sem marca sai | Basta marcar o que fica | Um esquecimento vira descarte |
| Sem marca fica | Esquecer não descarta nada | Exige marcar a maioria; muitas avulsas não são memória |
| Exigir marca em tudo | Sem ambiguidade | Torna a revisão mais lenta |

## Decisão

Ao concluir uma unidade, os itens sem marca saem, tanto nos grupos quanto nas avulsas. O que não foi concluído nunca é descartado.

## Consequências

- Antes de concluir, a tela mostra a contagem e avisa sobre itens não vistos. Se nada fica, pede um segundo Enter.
- A conclusão grava o destino de cada item. "Sem marca" e "sai" são estados diferentes até esse momento.
- O descarte só acontece depois do resumo e da confirmação, e vai para a lixeira.
- Continua o risco de perder uma avulsa esquecida. O resumo com miniaturas e a lixeira são a última proteção.

**Fontes:** [brief](../brief-relicario.md), seções 5, 6, 7 e 11; [aprendizados](../APRENDIZADOS.md), seção 2.
