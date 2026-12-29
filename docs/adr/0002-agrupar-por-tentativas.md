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

O programa percorre a sequência de cada aparelho e decide, foto a foto, se começou outra tentativa. Depois une as tentativas próximas no tempo cujas fotos, em média, combinam: retornos à mesma composição e fotos equivalentes de outro aparelho. Na dúvida, separa.

## Consequências

- Os pesos e limiares calibrados ficam congelados. Uma leva nova não os altera sem decisão expressa.
- Juntar grupos é a correção esperada e precisa custar uma tecla (J).
- A análise compara pares de fotos próximas (composição e pessoas), o que custa mais do que comparar só vetores.
- O método vale para fotos. Vídeos têm regra própria no brief.

## Recalibração de 29/12/2026

Decidida pelo dono do produto e feita do zero, com um gabarito montado às cegas: 1.198 fotos e 146 vídeos. Os pesos usam cerca de 70% dos itens. Os números abaixo são dos dias reservados, que nenhum ajuste usou.

| Parte reservada | Pesos do protótipo | Pesos novos |
|---|---|---|
| Fotos: grupos idênticos ao gabarito (87) | 47 | 64 |
| Fotos: correções | 44 | 23 |
| Vídeos: grupos idênticos ao gabarito (9) | 6 | 7 |
| Vídeos: correções | 7 | 4 |

- **União de tentativas:** antes, um único par parecido juntava dois grupos inteiros. Agora vale a chance média dos pares próximos entre eles.
- **Vídeos:** até 10 minutos entre gravações e semelhança de 0,6, em vez de 5 minutos e 0,75. Com 9 grupos reservados, o ganho é só um indício.
- **Meta:** são 2,6 correções a cada 10 grupos de fotos. A meta é 1.
- Sinais extras (rostos ao fundo, tamanho dos rostos, semelhança relativa) não melhoraram o resultado.
- Um modelo visual maior também não: na parte de ajuste, em dias que o modelo não viu, foram 53 correções com o DINOv2 pequeno atual, 55 com o médio e 50 com o pequeno em 448 px. A diferença cabe no acaso, e a etapa visual levaria de 2 a 10 vezes mais tempo.
- A parte reservada já foi usada. Outra recalibração pede um gabarito novo para a conferência final.

**Como conferir:** `prova/gabarito.py`, `prova/calibrar.py` e `prova/avaliacao.py`.

**Fontes:** [brief](../brief-relicario.md), seções 4 e 12; [aprendizados](../APRENDIZADOS.md), seções 1 e 3.
