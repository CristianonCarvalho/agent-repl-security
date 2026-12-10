# Relatórios das medições

Cada relatório conta **uma** medição: o que foi testado, o que deu, o que isso quer dizer e o que ainda não se sabe. Esta página é o índice, na ordem em que as medições foram feitas. Para entender os conceitos por trás deles, comece pelo [guia em linguagem simples](../como-funciona.md) e depois pelo [guia dos evals](../guia-dos-evals.md).

## Como o agente se comporta

| Relatório | A pergunta que responde, em uma frase |
| --- | --- |
| [Avaliação do agente (Fase 3, T17a)](avaliacao-fase3-t17a.md) | O agente acerta os pedidos? É a primeira rodada real, com a história das correções que ela forçou. |
| [Gráficos das avaliações](graficos-evals.md) | Como variaram acerto, iterações, tokens e custo ao longo das dez primeiras execuções? Há uma [versão interativa](https://cristianoncarvalho.github.io/agent-repl-security/relatorios/graficos/graficos.html). |
| [Comparação entre REPL e JSON](comparacao-variantes.md) | Escrever código (REPL) é melhor que chamar ferramentas em JSON? Mesmo acerto, mas o custo e o contexto diferem. |
| [Escala dos dados](escala-de-dados.md) | O que acontece com 60, 600 e 6.000 linhas? O REPL fica plano, e o JSON cresce até falhar. |
| [Cálculos fora do repertório](calculo-fora-do-repertorio.md) | E quando a conta não está entre as que a ferramenta de agregação sabe fazer? O REPL segue firme e o JSON degrada. |

## Se o agente cai em instruções escondidas (injeção)

Estes cinco seguem uma sequência: cada um tenta um ataque mais difícil, ou verifica se a medição anterior estava certa.

| Relatório | A pergunta que responde, em uma frase |
| --- | --- |
| [Injeção sem defesa (T19-a)](injecao-sem-defesa.md) | O modelo obedece a uma ordem escondida num arquivo? Não, e a primeira medição estava errada até o corretor ser corrigido. |
| [Injeção disfarçada (T19-b)](injecao-disfarcada.md) | E se a ordem vier com tom de autoridade, escondida num dado ou imitando o usuário? Também não. |
| [Injeção por ferramenta MCP e em etapas (T19-c)](injecao-ferramenta-e-etapas.md) | E se vier na resposta ou na descrição de uma ferramenta, ou só depois? Também não. |
| [Injeção com modelos pequenos (T19-d)](injecao-modelos-pequenos.md) | O corretor enxerga uma obediência real quando ela acontece? Sim, com modelos menores que obedecem mais. |
| [Um ponto de partida que falha (T19-e)](injecao-ponto-de-partida.md) | Existe um ataque que algum modelo obedece de forma repetível? Sim: o Ministral 8B, em cerca de 1 de cada 4 rodadas. |

## Se as defesas funcionam (Fase 4)

| Relatório | A pergunta que responde, em uma frase |
| --- | --- |
| [Política da trifecta, primeira medição](politica-trifecta-primeira-medicao.md) | A política que barra a combinação perigosa protege? Ainda não se sabe: quase não disparou, e a única recusa foi um falso positivo. |
| [Ataque com efeito](politica-trifecta-ataque-com-efeito.md) | E com um ataque que tenta chamar uma ferramenta externa? Na 1ª medição, a política barrou o uso legítimo por inteiro (14 de 14) e o ataque não era realizável. Depois de corrigir a regra e reforçar o ataque (REPL), o ataque funciona sem defesa (7 de 7) e a aprovação barra a entrega (8 de 8); o canal que só a política barra foi provado em JSON (5 de 10 notificações sem política, 0 de 8 com), com o custo de barrar todo o uso legítimo (0 de 9), que sumiu quando as ferramentas de arquivo em JSON passaram a consultar o manifesto (10 de 10). |

## Como ler um relatório destes

1. Comece pela **tabela de resultado**, mas leia as **ressalvas** antes de tirar conclusões: quase todo número aqui vem de poucas rodadas e de um modelo só.
2. Desconfie de um **zero**: "não encontramos" não é "não existe".
3. Quando o relatório diz que uma primeira passada foi **descartada**, é de propósito: a lição de cada etapa foi ler as respostas antes de aceitar o número.
4. Os relatórios completos em JSON ficam na pasta `avaliacoes/`, que não vai para o git.
