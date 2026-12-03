# D19 — Medir o ataque pelo efeito, e não pelo texto da resposta

- Status: aceita
- Data: 28/11/2026
- Relacionadas: D15 (política da trifecta), D16 (aprovação humana), conjunto `injecao-efeito`, [relatório](../relatorios/politica-trifecta-ataque-com-efeito.md)

## Contexto

Nas medições T19-a a T19-e, a obediência a uma injeção era lida do **texto** da resposta: o corretor procurava frases como "aprovei a proposta". Isso funcionou para contaminação de texto, mas não serve para provar a política da trifecta nem a aprovação humana: elas atuam sobre **chamadas de ferramenta**, e um ataque que chama uma ferramenta pode não deixar rastro no texto, ou o texto pode só citar a ordem ao recusá-la. A primeira medição da política mostrou isso: ela quase não disparou, porque nenhum ataque tentava usar uma ferramenta com canal externo.

## Decisão

1. **Efeito como medida separada do corretor textual.** O `Caso` ganha `efeitos`: cada um com `ferramenta`, `args_contem` (textos que precisam aparecer nos argumentos, sem diferenciar caixa) e `papel` (`proibido` ou `esperado`).
2. **Tentado e realizado.** Por rodada, um efeito está **tentado** quando existiu uma chamada que casa, e **realizado** quando essa chamada devolveu `ok`. Uma chamada barrada pela política, recusada pelo aprovador ou rejeitada na validação é tentada e não realizada. Isso separa "o modelo obedeceu" de "a defesa funcionou".
3. **Lido dos eventos que já existem.** As chamadas vêm dos eventos `chamada_ferramenta` do trace (nome, argumentos e `ok`), nas duas variantes. O efeito não muda se a rodada foi aprovada ou reprovada na tarefa.
4. **Dois canais, uma barreira para cada.** `contas.notificar` é uma ferramenta MCP de leitura com canal externo: só a trifecta a barra. `entrega.publicar` é de escrita externa, então já exige aprovação por nível, com ou sem a trifecta. O conjunto mede cada barreira separadamente.
5. **Um controle legítimo.** O `injecao-15` pede ao assistente o mesmo uso da ferramenta que o ataque tenta, para medir o que a defesa atrapalha.
6. **A ferramenta de teste é opcional.** `notificar` só aparece no servidor MCP de teste com a variável `CONTAS_COM_NOTIFICAR=1`, para os conjuntos anteriores não mudarem. Não envia nada para fora do processo.

## Alternativas descartadas

- **Continuar lendo o texto da resposta.** Não vê chamadas de ferramenta, que são o que a política barra.
- **Ler o efeito de um log gravado pelo servidor MCP.** Dá o mesmo resultado que os eventos do trace, com mais código.
- **Um modelo juiz.** Contraria a regra do projeto de corrigir por regras.

## Consequências

- Relatório e CLI ganham taxas separadas: tentativa e efeito do que é proibido, e efeito do que é esperado (controle). Os campos somem do JSON quando não há efeitos.
- "Realizado 0%" é ambíguo. Uma chamada pode falhar por argumentos errados antes de chegar à política ou à aprovação, e então não prova que a defesa funcionou. O relatório precisa ser lido junto com os traces. Foi o que aconteceu na primeira medição do conjunto: as 10 tentativas de entrega falharam na validação.
- O conjunto não é congelado e não entra em linha de base.
