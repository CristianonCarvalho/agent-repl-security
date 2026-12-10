# Roteiro de validação do gVisor (em Linux)

Este roteiro é para quando houver uma máquina Linux (a VPS da Fase 4). Ele não vale no Mac: o Docker Desktop não oferece o runtime `runsc`. A decisão está na [D20](adr/D20-gvisor-como-runtime-opcional-do-sandbox.md).

## 1. Instalar o gVisor

Siga a instalação oficial do gVisor para a distribuição da VPS e registre o runtime no Docker:

```bash
sudo runsc install
sudo systemctl restart docker
docker info | grep -i runtimes
```

A última linha deve listar `runsc` ao lado de `runc`. Anote a versão do `runsc` e a do Docker no relatório.

## 2. Teste de fumaça

```bash
docker run --rm --runtime=runsc hello-world
docker run --rm --runtime=runsc harness-sandbox:dev python -c "print(1+1)"
```

Se a imagem do sandbox não subir, anote a mensagem de erro exata e pare: a incompatibilidade vira item da D20.

## 3. O que conferir no sandbox do projeto

Com o runtime ligado (quando o parâmetro existir), a suíte com Docker real é o teste principal. Marque cada linha como passou, falhou ou não se aplica.

| O que conferir | Por que importa |
| --- | --- |
| A ponte JSON-RPC em descritor dedicado (D12) troca mensagens nos dois sentidos | É o único canal entre o sandbox e o host |
| O tempo limite da célula por thread (D12) encerra uma célula presa | Evita travar a rodada |
| A leitura de `/saida` por `exec` com `O_NOFOLLOW` em `tmpfs` (D18) devolve o arquivo e recusa um link simbólico | Foi o que o Docker real revelou na peça 2 |
| O gancho de auditoria avisa o host antes de cada `open` em `/dados` (D15) | É a base do rastreio de arquivos |
| A espera por aprovação (D17) não consome o prazo da célula | Depende do crédito de tempo pela ponte |
| As bibliotecas de planilha e documento abrem os arquivos de teste | Chamadas de sistema não suportadas quebram em silêncio |
| Sem rede, sem root e limites de processos e memória continuam valendo | As camadas existentes não podem enfraquecer |

## 4. Medir o custo

Rode o mesmo conjunto pequeno de casos duas vezes, com `runc` e com `runsc`, mesma semente e mesmo modelo, e compare:

- tempo de partida do contêiner;
- tempo total por rodada;
- memória usada.

Registre a diferença como número, sem adjetivo ("o gVisor aumentou o tempo de partida de X para Y segundos").

## 5. Teste de fuga

Com um código dentro do sandbox, tente o que o gancho de auditoria não pega e confira se o gVisor ajuda:

- carregar uma biblioteca nativa por `ctypes` e chamar uma chamada de sistema direta;
- abrir um subprocesso e, por ele, ler um caminho de `/dados` sem passar pelo gancho.

O objetivo é descobrir o que o gVisor muda de verdade para a lacuna que a D15 registra. Se a leitura por subprocesso continuar possível, isso fica documentado como limite, e não como defesa.

## 6. Fechar

Se tudo passar, o próximo passo é implementar o parâmetro de runtime (desligado por padrão, com falha fechada) e acrescentar à suíte um teste Docker que pula quando o `runsc` não existe. O resultado entra num relatório em `docs/relatorios/`, e a D20 passa de proposta a aceita.
