# D17 — A espera por aprovação humana não conta no prazo da célula nem no orçamento do pedido

- Status: aceita
- Data: 27/11/2026
- Relacionadas: D12 (substitui o item 3), D16 (aprovação humana)

## Contexto

A D12 dizia, no item 3, que o tempo bloqueado em `tool_call` esperando aprovação humana "não conta no limite de 30 s da célula, mas conta no tempo total do pedido (5 min), a calibrar". Uma pessoa não responde em 30 s, então a célula precisa ser protegida. Dois fatos mudaram a decisão:

1. O primeiro desenho creditava o tempo na **resposta** da ferramenta (`espera_s` no `tool_result`). Um teste com Docker real mostrou que isso não funciona: o prazo da célula vence **durante** a espera, antes de a resposta chegar, e a célula é interrompida.
2. Se a espera contasse no orçamento total de 5 minutos, uma aprovação lenta consumiria o orçamento e derrubaria pedidos legítimos por demora que não é do assistente.

## Decisão

1. **O host avisa o sandbox.** Nova mensagem host → sandbox, `EsperaHumana(ativa)`: `ativa=True` quando a espera por aprovação começa e `ativa=False` quando termina. O `Registro` a dispara ao redor da chamada do aprovador, com o aviso de fim num `finally`; o orquestrador liga o registro ao `avisar_espera` do `DockerSandbox`.
2. **Crédito em tempo real na ponte.** A `Ponte` do sandbox guarda o instante em que a espera abriu, e `credito_s` soma o crédito fechado ao tempo decorrido da espera aberta. `run_cell` o lê a cada 50 ms, então o prazo da célula cresce enquanto a espera dura. Uma espera que o host esqueceu de fechar é fechada quando o `tool_result` chega.
3. **`espera_s` serve só ao host.** O campo continua no `tool_result` e o `DockerSandbox` o soma ao próprio prazo. O orquestrador o **subtrai** do orçamento de tempo do pedido (item que muda a D12). Os orçamentos de iterações e de tokens não mudam.
4. **Teto próprio.** A espera tem limite de 120 s (`prazo_aprovacao_s`); passou, `EXPIRADO`.
5. **O código do modelo não pede crédito.** `EsperaHumana` só chega pelo canal do host, e `espera_s` só vem dentro de um `tool_result` montado pelo registro.

## Alternativas descartadas

- **Crédito só na resposta da ferramenta:** foi o primeiro desenho e falhou, pelo motivo do contexto.
- **Excluir do prazo toda espera por ferramenta:** mudaria o significado do limite da célula para todas as ferramentas, não só as que esperam uma pessoa.
- **Contar a espera no orçamento total (como dizia a D12):** pune o assistente por uma demora humana.

## Consequências

- O protocolo ganha um tipo de mensagem, e o `Repl` e o `DockerSandbox` ficam um pouco mais complexos.
- Um aprovador que demorar mais que 120 s expira como recusa, sem derrubar a célula.
- A D12 permanece válida nos itens 1 e 2; o item 3 passa a valer como descrito aqui.
