# ADR 0005: Só licenças que permitam uso comercial

**Situação:** aceita. Decidida pelo dono do produto; registrada em 28/12/2026.

## Contexto

O uso inicial é pessoal, mas o programa pode virar código aberto ou ter a licença vendida. Trocar um modelo depois obrigaria a recalibrar o agrupamento.

## Opções

| Opção | A favor | Contra |
|---|---|---|
| Aceitar qualquer licença no uso pessoal | Mais modelos disponíveis | Troca e recalibração caras no futuro |
| Aceitar só o que permite uso comercial | Mantém os dois futuros abertos | Exclui opções conhecidas, como os pesos do InsightFace |

## Decisão

Só entram bibliotecas e modelos cuja licença permita uso comercial. A regra vale para o código, os pesos e os componentes embutidos nos pacotes. A conferência é feita na fonte oficial antes da adoção.

## Consequências

- Cada dependência adotada ou recusada é registrada, com versão e fonte.
- Continuam fora: DINOv3, dlib de 68 pontos, pesos do InsightFace e SuperPoint. O SFace não é adotado enquanto a base de treino for desconhecida.
- HEIC segue em aberto: os binários do pillow-heif são GPLv2 (brief, seção 13).
- O pacote completo do OpenCV traz componentes próprios, como o FFmpeg. Revisar antes de distribuir ([licenças](../../LICENCAS.md)).

**Fontes:** [brief](../brief-relicario.md), seções 3 e 13; [aprendizados](../APRENDIZADOS.md), seções 2 e 5.
