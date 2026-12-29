# ADR 0004: Sem arquivamento no MVP

**Situação:** aceita. Decidida pelo dono do produto; registrada em 28/12/2026.

## Contexto

O acervo do usuário fica no OneDrive, em pastas por ano e evento. Depois da revisão, alguém precisa levar para lá o que ficou.

## Opções

| Opção | A favor | Contra |
|---|---|---|
| Só revisar e descartar | Escopo menor; o que fica não é tocado | Levar ao acervo continua manual |
| Organizar por ano e evento | Entrega o fluxo completo | Exige mover arquivos, tratar nomes repetidos e definir eventos |

## Decisão

O MVP não move, copia, renomeia nem organiza o que fica. O usuário leva o resultado ao acervo por conta própria.

## Consequências

- A única operação do programa sobre arquivos do usuário é enviar descartes à lixeira.
- O programa não precisa conhecer o acervo nem o conceito de evento.
- O trabalho manual depois da revisão continua. A organização por ano e evento fica para depois do MVP.

**Fontes:** [brief](../brief-relicario.md), seções 3, 4, 7, 9 e 10.
