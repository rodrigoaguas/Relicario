# ADR 0009: Funcionar também no Linux

**Situação:** aceita. Decidida pelo dono do produto em 29/12/2026.

## Contexto

O programa foi definido só para Windows ([ADR 0006](0006-aplicativo-desktop-em-qt.md)). Com o código aberto, apareceu interesse de quem usa Linux. A análise e a revisão já funcionavam lá. Faltavam o envio à lixeira e os ícones, que dependiam de uma fonte do Windows 11.

Quem usa Linux espera a lixeira: GNOME, KDE e outros ambientes seguem o mesmo [padrão da freedesktop.org](https://specifications.freedesktop.org/trash/1.0/), com opção de restaurar.

## Opções

| Opção | A favor | Contra |
|---|---|---|
| Só analisar e revisar no Linux | Um único caminho de descarte para proteger | A pessoa decide e depois precisa apagar tudo à mão |
| Módulo próprio, pelo padrão | Controle total: só move, nunca copia nem apaga; sem dependência nova | Mais código para manter e testar |
| Send2Trash | Pronto | Já recusado no Windows, porque pode apagar de vez sem avisar |
| Comando `gio trash` | Mantido pelo GNOME | Nem todo sistema tem; não informa onde o arquivo ficou |

## Decisão

O Relicário funciona no Windows e no Linux. No Linux, `relicario/lixeira_linux.py` envia pelo padrão da freedesktop.org, com as mesmas garantias do Windows: testar antes, confirmar a chegada de cada arquivo e recusar na dúvida.

## Consequências

- O arquivo só é movido dentro do mesmo sistema de arquivos. Onde isso não é possível, como em pastas de rede, o programa recusa e o arquivo fica.
- Não há prova prévia como a do Windows: ela existe por causa do limite de tamanho da Lixeira do Windows, que o padrão do Linux não tem.
- O WSL continua sem enviar. O que fosse enviado não apareceria na Lixeira do Windows.
- `relicario/lixeira.py` não mudou. As provas já feitas no Windows continuam válidas.
- No Linux, o ONNX Runtime envia telemetria pela internet. O programa a impede antes de a biblioteca ser carregada, e um teste confere.
- Os testes rodam nos dois sistemas a cada envio ao GitHub. No Linux, incluem um disco ext4 e um FAT, como o de um pen drive.
- O macOS continua fora: não foi testado, e o envio é recusado.

**Fontes:** [Trash Specification 1.0](https://specifications.freedesktop.org/trash/1.0/) e [privacidade do ONNX Runtime 1.32.0](https://github.com/microsoft/onnxruntime/blob/v1.32.0/docs/Privacy.md), lidas em 29/12/2026; [arquitetura](../arquitetura.md), seção 4.
