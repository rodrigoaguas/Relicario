# ADR 0007: O programa pode limpar o acervo no OneDrive

**Situação:** aceita. Decidida pelo dono do produto e registrada em 28/12/2026.

## Contexto

O acervo do usuário fica no OneDrive, em pastas por ano, com fotos soltas e pastas de eventos. Até aqui, o programa só tratava pastas recém-saídas do celular. O objetivo final é economizar espaço também no acervo, e o espaço que mais importa é o do OneDrive.

## Decisão

- O programa pode enviar à lixeira descartes que estão no acervo.
- O acervo só é usado com uma versão da `master`, com os testes aprovados. Depois de uma mudança na lógica de decisão ou de envio, o primeiro uso é em cópias, fora do OneDrive. É regra do fluxo de trabalho; não há trava no programa.
- Um arquivo que está só na nuvem não é descartado sem antes ser baixado.

## Consequências

- Continua valendo o ADR 0004: nada é movido, renomeado nem organizado.
- O descarte some também na nuvem e para quem compartilha a pasta. O espaço do OneDrive só volta quando a lixeira dele também é esvaziada.
- Baixado, o arquivo passa pela lixeira do Windows e pela do OneDrive. Só na nuvem, passaria apenas pela segunda.

**Fontes:** suporte da Microsoft sobre [arquivos sob demanda](https://support.microsoft.com/en-us/onedrive/save-disk-space-with-onedrive-files-on-demand-for-windows) e [armazenamento](https://support.microsoft.com/onedrive/microsoft-storage-faqs).
