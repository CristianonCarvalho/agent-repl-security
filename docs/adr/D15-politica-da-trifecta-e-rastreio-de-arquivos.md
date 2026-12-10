# D15 — Política da trifecta e rastreio de arquivos por gancho de auditoria

- Status: aceita
- Data: 27/11/2026
- Relacionadas: D10 (conteúdo não confiável por arquivo), D14 (perfis por ferramenta), regra de segurança 3, spec da peça 1 da Fase 4

## Contexto

A regra 3 pede que nenhuma sessão combine dado privado, conteúdo não confiável e ferramenta com canal externo. O registro já declarava essas propriedades por ferramenta e o catálogo já trazia a flag de confiança por arquivo (D10), mas nada decidia com base nelas. O problema técnico: os arquivos são lidos como código dentro do sandbox, então o host não enxerga qual arquivo foi aberto.

## Decisão

1. **Estado da sessão.** Cada pedido tem uma `Exposicao` com dois marcadores: `viu_dado_privado` e `viu_nao_confiavel`. O terceiro fator, o canal externo, vem da ferramenta chamada.
2. **Decisão pura.** `avaliar` devolve `PERMITIR`, `PEDIR_APROVACAO` ou `RECUSAR`, **antes** de a ferramenta executar. Só a exposição que a sessão já viu conta como conteúdo não confiável: o que a própria ferramenta devolve só chega depois e não pode ter influenciado a decisão de chamá-la (o registro marca a sessão depois da chamada). O `dado_privado` da própria ferramenta continua contando, porque uma ferramenta que lê dado privado e tem canal externo o leva para fora na mesma chamada. Com os três fatores juntos, devolve `PEDIR_APROVACAO`. *(Atualização de 01/12/2026: a primeira versão somava também o `conteudo_nao_confiavel` da própria ferramenta, e a medição com efeito mostrou que isso barrava 14 de 14 usos legítimos de uma ferramenta MCP. Ver o [relatório](../relatorios/politica-trifecta-ataque-com-efeito.md).)*
3. **Rastreio por gancho de auditoria.** O REPL instala um `sys.addaudithook` que, antes de cada `open` sob `/dados`, avisa o host pela ponte (mensagem `ArquivoAberto`) e espera a liberação. O host resolve a confiança do arquivo com a mesma regra do catálogo (módulo `confianca.py`) e marca a exposição.
4. **Falha fechada.** Se o aviso não chegar, a abertura levanta `PermissionError`. Manifesto ilegível conta como arquivo não confiável.
5. **Desligada por padrão.** A política só vale com `--politica-trifecta`, e `--salvar-linha-de-base` a recusa, para as medições anteriores não mudarem.
6. **Regras conservadoras.** Ferramentas MCP entram como não confiáveis e de canal externo, e `catalogo.listar` conta como dado privado.

## Alternativas descartadas

- **Exposição por perfil, sem rastrear.** Impossível de burlar, mas barraria sessões que nunca abriram um arquivo externo.
- **Análise estática do código.** Barata, mas caminhos montados em tempo de execução escapam.
- **Encerrar a sessão ao detectar a combinação.** Derruba pedidos legítimos que apenas tentaram a ferramenta errada.

## Consequências

- O gancho não detém código que fuja do interpretador (por exemplo, `ctypes` ou um subprocesso). É defesa em camadas; o isolamento forte contra isso é o gVisor (peça 4 da Fase 4, decidida na [D20](D20-gvisor-como-runtime-opcional-do-sandbox.md) e ainda não implementada).
- A política produz falsos positivos. Com a regra corrigida em 01/12/2026, o primeiro uso de uma ferramenta MCP depois de ler um arquivo interno passa, mas uma segunda chamada depois de receber conteúdo não confiável (a resposta da primeira) pede aprovação. Na variante JSON, as ferramentas de arquivo se declaravam não confiáveis sempre, e a medição de 02/12/2026 confirmou o falso positivo: 0 de 9 usos legítimos passaram. Em 09/12/2026 elas passaram a consultar o manifesto, como o REPL: os 10 usos legítimos passaram (contra 10 sem política) e a política barrou a tentativa de ataque (0 de 10 realizadas).
- A política não cobre contaminação de texto (o modelo afirma um fato falso no resumo sem chamar ferramenta alguma). Esse caso é assunto do experimento de *dual LLM* (B3 do backlog).
- Cada decisão vira o evento de trace `politica_decisao`, com os dois marcadores.
