# D18 — Ler arquivos de `/saida` por `exec` dentro do contêiner

- Status: aceita
- Data: 27/11/2026
- Relacionadas: D16 (aprovação e entrega), spec da peça 2 da Fase 4

## Contexto

`entrega.publicar` precisa ler, no host, um arquivo que o código do modelo gravou em `/saida`. O desenho inicial usava `container.get_archive`, a API de arquivo do Docker (equivalente a `docker cp`). Um teste com Docker real mostrou que ela devolve 404 mesmo com o arquivo lá: **`docker cp` não enxerga tmpfs**, e o `/saida` é um tmpfs (efêmero, `noexec`, sem persistir no disco). Os testes unitários, que usavam um tar em memória, não pegaram o problema.

## Decisão

`DockerSandbox.ler_saida(nome, limite_bytes)` lê o arquivo por um `exec` dentro do contêiner:

1. O nome passa por `[A-Za-z0-9._-]+` antes de qualquer coisa. O caminho e o limite vão como argumentos do processo, nunca por shell.
2. Um programa Python curto abre o caminho com `O_NOFOLLOW`, confere por `fstat` que é arquivo regular e que cabe no limite, e escreve o conteúdo na saída. Códigos de saída: 0 (ok), 2 (não existe), 3 (link simbólico, diretório ou outro tipo) e 4 (acima do limite).
3. `_interpretar_leitura` traduz o código em `SandboxErro` com mensagem curta e confere o tamanho de novo no host.

## Alternativas descartadas

- **Trocar `/saida` por uma pasta do host montada no contêiner:** `get_archive` funcionaria, mas a escrita do contêiner passaria a tocar o disco do host, afrouxando o isolamento.
- **Uma mensagem de protocolo para exportar o arquivo:** viável, mas exigiria mais código no runner e uma superfície nova na ponte.

## Consequências

- O host roda um processo extra, curto, dentro do contêiner a cada leitura. O `O_NOFOLLOW` e o `fstat` impedem que um link simbólico em `/saida` exporte, por esse caminho, um arquivo de `/dados` que o código já enxergava.
- Só arquivo regular, de um nível, dentro do limite (5 MiB para a entrega).
- A lição geral: mudanças que dependem do comportamento real do Docker pedem teste de integração com o Docker real, não só simulação.
