# ADR 0008: Nada é baixado da nuvem sem licença

**Situação:** aceita. Em uso desde 28/12/2026; registrada em 29/12/2026.

## Contexto

O OneDrive pode manter arquivos só na nuvem. Eles aparecem na pasta, mas ler o conteúdo os baixa. Analisar uma pasta grande poderia baixar muitos gigabytes sem a pessoa perceber.

## Opções

| Opção | A favor | Contra |
|---|---|---|
| Baixar o que for preciso, sem perguntar | Mais simples | Gasta internet e disco sem aviso |
| Ignorar o que está só na nuvem | Nunca baixa | Deixa de fora parte da pasta |
| Listar sem baixar e perguntar antes | A pessoa decide sabendo o tamanho | Uma pergunta a mais; a análise depende da resposta |

## Decisão

- A lista usa só nome, tamanho e data, que já estão no computador. O tipo do arquivo é o que a análise já viu ou, sem isso, o da extensão.
- Antes de baixar para a análise, o programa mostra quantos arquivos são, o tamanho e o espaço livre. A licença vale por arquivo: se faltar outro depois, ele pergunta de novo.
- Uma pasta já analisada abre sem baixar nada.
- Zoom e vídeo não baixam arquivos. O zoom mostra a versão reduzida, com aviso.
- Um descarte que voltou a ficar só na nuvem é baixado antes do envio, para passar pela Lixeira do Windows. Se não puder ser baixado, fica onde está.
- Sempre sobram 2 GB livres no disco. Sem esse espaço, o programa não baixa.

## Consequências

- Hoje, quem recusa o download não abre a pasta. Uma opção para continuar sem baixar está em aberto (brief, seção 13).
- Depois da revisão, os arquivos baixados continuam no computador. Para devolvê-los à nuvem, use "Liberar espaço" no Explorador de Arquivos.

**Como conferir:** `testes/teste_nuvem.py`, com um provedor de nuvem simulado.

**Fontes:** [ADR 0007](0007-limpar-o-acervo.md); [arquitetura](../arquitetura.md), seção 4.
