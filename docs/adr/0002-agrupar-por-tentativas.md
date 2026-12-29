# ADR 0002: Agrupar por tentativas da mesma foto

**Situação:** aceita. Decidida pelo dono do produto; registrada em 28/12/2026.

## Contexto

O grupo deve reunir fotos que competem entre si. Fotos parecidas nem sempre competem: a pessoa pode já ter partido para outra foto no mesmo lugar.

## Opções

| Opção | Correções na parte reservada (31 grupos) | Tipo de erro |
|---|---|---|
| Semelhança visual e tempo | 38 | Junta demais, com grupos de até 47 fotos |
| Tentativas da mesma foto | 22 | Separa demais; nunca precisou dividir um grupo |

## Decisão

O programa percorre a sequência de cada aparelho e decide, foto a foto, se começou outra tentativa. Depois une os retornos à mesma composição e as tentativas equivalentes de aparelhos diferentes. Na dúvida, separa.

## Consequências

- Os pesos e limiares calibrados no protótipo ficam congelados. Uma leva nova não os altera sem decisão expressa.
- Juntar grupos é a correção esperada e precisa custar uma tecla (J).
- A análise compara pares de fotos próximas (composição e pessoas), o que custa mais do que comparar só vetores.
- Ainda são 22 correções em 31 grupos, longe da meta de 1 em cada 10 grupos. O uso real dirá se é preciso recalibrar.
- O método vale para fotos. Vídeos têm regra própria no brief, que o protótipo não testou.

**Como conferir:** contar as correções de cada leva (S, J, R e I).

**Fontes:** [brief](../brief-relicario.md), seções 4 e 12; [aprendizados](../APRENDIZADOS.md), seções 1 e 3.
