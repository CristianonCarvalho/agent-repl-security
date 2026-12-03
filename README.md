# agent-repl-security

Harness de agente em que o modelo responde a pedidos escrevendo código Python, executado num REPL (Code Mode) persistente e isolado (contêiner sem rede), que chama ferramentas do host por uma ponte controlada e devolve ao modelo só o resultado relevante.

Novo no projeto? Comece por [Como o projeto funciona, em linguagem simples](docs/como-funciona.md).

Projeto de estudo, com dados sintéticos. Combina duas ideias: código como espaço de ações (CodeAct) e ferramentas como API de código carregada sob demanda (Code Mode). O foco é segurança: isolamento do sandbox, política contra a *lethal trifecta*, aprovação humana para escrita e defesa contra prompt injection.

## O que é um REPL (Code Mode)

REPL (Code Mode), sigla de *Read-Eval-Print Loop*, é um interpretador interativo: lê um trecho de código, executa, imprime o resultado e mantém o estado (variáveis, arquivos de trabalho) entre uma execução e a próxima. É o que acontece ao abrir `python` no terminal.

Num harness REPL (Code Mode), a "ação" do modelo deixa de ser uma chamada JSON por ferramenta e passa a ser um bloco de código. Esse código pode chamar várias ferramentas, guardar resultados em variáveis e filtrar os dados antes de devolver ao modelo só o que importa. Dados intermediários e arquivos grandes ficam no REPL (Code Mode), fora do contexto do modelo.

Como o código vem do modelo, ele é tratado como hostil: roda num contêiner sem rede, e tudo que precisa do mundo externo atravessa uma ponte controlada pelo host.

## Visão geral

```mermaid
flowchart LR
    U([Usuário]) -->|pedido| O

    subgraph HOST["Host (zona confiável)"]
        O[Orquestrador<br/>loop, orçamento,<br/>verificação estática]
        L[Cliente LLM<br/>OpenRouter]
        P[Política<br/>trifecta, níveis de ferramenta]
        R[Registro de ferramentas<br/>catálogo, arquivos, entrega]
        A[Aprovação humana<br/>diff e versionamento]
        T[("Trace<br/>JSONL e OpenTelemetry")]
    end

    subgraph SBX["Sandbox (zona não confiável): contêiner sem rede"]
        X["REPL (Code Mode) persistente<br/>executa o código do modelo"]
        D["/dados<br/>somente leitura,<br/>por perfil"]
        S["/saida<br/>efêmero"]
    end

    O <-->|prompt e resposta| L
    O -->|exec: código| X
    X -->|exec_done: saída| O
    X --- D
    X --- S
    X -->|tool_call via ponte JSON-RPC| P
    P --> R
    P -.->|escrita ou sensível| A
    R -->|tool_result| X
    O --> T
    P --> T
    O -->|resposta final com fontes| U
```

O modelo emite um bloco de código por turno; o orquestrador o verifica e o envia ao sandbox; o sandbox executa e devolve a saída truncada. Toda chamada de ferramenta passa pela ponte e pela política no host antes de chegar ao registro. Alterações em documentos só são gravadas depois de diff, validação e aprovação humana. Detalhes na [especificação](docs/especificacao-v0.md).

## Estado

**Fases 1 a 3 implementadas e Fase 4 (segurança) em andamento**, com dados sintéticos. Na Fase 4 estão prontas a política da trifecta com rastreio de arquivos, e a aprovação humana por terminal com `entrega.publicar`; faltam provar a política no canal em que só ela barra (a ferramenta de notificação), medir a variante JSON, a aprovação por painel web ou fila e o gVisor. Estado completo na [especificação](docs/especificacao-v0.md) e itens futuros no [backlog](docs/backlog.md):

- Loop do orquestrador com orçamento (iterações, tokens, tempo), verificação estática e resumo final.
- REPL (Code Mode) persistente em contêiner Docker endurecido (sem rede, sistema de arquivos somente leitura, usuário sem privilégios), com ponte JSON-RPC para as ferramentas do host.
- Registro de ferramentas com perfis por departamento e a ferramenta `catalogo.listar`.
- `FINAL(resposta, fontes)` com fontes obrigatórias, truncagem da saída e observações marcadas como não confiáveis.
- Trace JSONL por pedido, com chamadas de ferramenta, tokens, provedor e custo.
- Cliente OpenRouter (SDK `openai`), com repetição em falhas transitórias. Validado com DeepSeek V4.1 Flash num pedido real de ponta a ponta.
- Descoberta de ferramentas sob demanda, contexto grande como variável, ponte para servidores MCP por stdio e concessões por ferramenta (Fase 2).
- Avaliações com dados sintéticos, 20 casos ativos, corretor por regras e relatório por execução (Fase 3, ver [o relatório](docs/relatorios/avaliacao-fase3-t17a.md)), e telemetria opcional no Langfuse.
- Medições de injeção de instruções (T19), com conjuntos de ataque em arquivos, disfarçados e por ferramenta MCP, e o relatório de cada rodada com o modelo e o provedor que responderam.
- Política da trifecta (`--politica-trifecta`) com rastreio dos arquivos abertos por gancho de auditoria, aprovação humana por interface plugável e a ferramenta `entrega.publicar` (Fase 4, decisões D15 a D18).

Para responder a um pedido pela linha de comando (precisa da imagem do sandbox e de `OPENROUTER_API_KEY` e `OPENROUTER_MODELO` no ambiente ou no `.env`):

```bash
uv run python -m harness "Qual o total gasto pelo cliente Acme nos pedidos de vendas? Cite a fonte." --perfil Vendas --dados ./dados
```

`--dados` aponta para a pasta com um subdiretório por departamento (`vendas/`, `marketing/`...). O perfil define quais departamentos o contêiner enxerga. Opções: `--trace` (pasta do trace JSONL, padrão `traces`), `--imagem` (padrão `harness-sandbox:dev`), `--max-iteracoes`, `--contexto`, `--mcp`, e as da Fase 4 (`--politica-trifecta`, `--entregas` e `--prazo-aprovacao`, abaixo). A saída traz resposta, fontes, motivo, iterações, tokens, custo e o caminho do trace. O código de saída é 0 quando o pedido termina com `FINAL`, 1 quando não termina e 2 para uso ou configuração inválidos.

`OPENROUTER_PRAZO_TOTAL` (opcional, em segundos; padrão `120`) limita o tempo de uma chamada inteira ao modelo, incluindo repetições e esperas. Ao estourar, o pedido termina com `erro_llm`. Precisa ser maior ou igual ao timeout por tentativa (60 s).

Entrada grande (documento, tabela, JSON) vai com `--contexto`. O arquivo `.json` vira objeto ou lista; qualquer outro é lido como texto UTF-8. O conteúdo fica na variável `context` do REPL (Code Mode), e o modelo só vê o tipo, o tamanho e uma prévia curta:

```bash
uv run python -m harness "Quantos pedidos há no arquivo e qual o maior valor?" --perfil Vendas --dados ./dados --contexto ./pedidos.csv
```

O limite do contexto é de 2 MiB (JSON canônico). Acima disso, o código de saída é 2.

### Servidores MCP (`--mcp`)

`--mcp ARQUIVO.json` liga servidores MCP por stdio. Cada ferramenta de um servidor vira `servidor.ferramenta` no REPL (Code Mode), como `tools.eco.eco(texto="oi")`, e o nome do servidor é também o grupo que aparece no prompt. O arquivo tem um objeto `servidores`:

```json
{
  "servidores": {
    "eco": {
      "comando": "uv",
      "args": ["run", "servidor.py"],
      "env": {"EXEMPLO": "1"},
      "leitura": ["eco"],
      "timeout_chamada_s": 30,
      "timeout_inicio_s": 15
    }
  }
}
```

- `comando` e `args`: o processo do servidor. Ele recebe só `PATH`, `HOME` e as variáveis de `env`; o ambiente do harness (inclusive a chave do OpenRouter) não é repassado.
- `leitura`: nomes de ferramentas tratadas como leitura. As demais são de escrita externa e exigem aprovação humana: sem aprovador configurado (`--entregas` ou `--politica-trifecta`), a chamada é recusada.
- Nome de servidor: letras minúsculas, dígitos e `_`, começando por letra. `catalogo` e `descoberta` são reservados. Nomes com dígito são aceitos na configuração, mas o registro não os aceita, então esse servidor não é iniciado e aparece num aviso.
- Um servidor que não inicia gera um aviso, e o pedido continua com as demais ferramentas. Todos os servidores são fechados ao fim do pedido.
- Concessões (D14): só as ferramentas listadas em `leitura` ficam visíveis e chamáveis pelo perfil. As demais (escrita externa) não aparecem na busca e são tratadas como ferramenta inexistente.

```bash
uv run python -m harness "Quanto vendemos?" --perfil Vendas --dados ./dados --mcp ./mcp.json
```

> **Aviso.** Ferramentas MCP são conteúdo não confiável e vêm de fora do harness (canal externo). O que elas devolvem entra na sessão como qualquer dado externo. A política contra a *lethal trifecta* existe, mas fica desligada por padrão: ligue-a com `--politica-trifecta` (próxima seção). Use só servidores confiáveis e, de preferência, só ferramentas de leitura.

### Política da trifecta, aprovação e entrega (Fase 4)

A *lethal trifecta* é a combinação de dado privado, conteúdo não confiável e canal para fora na mesma sessão. Duas opções da CLI a controlam:

```bash
# política da trifecta + rastreio dos arquivos abertos no sandbox
uv run python -m harness "Resuma a ata de 4/11." --perfil Direção --dados ./dados --politica-trifecta

# entrega de arquivos a outro departamento, com aprovação humana no terminal
uv run python -m harness "Gere o resumo em CSV e entregue ao financeiro." --perfil Direção --dados ./dados --entregas ./entregas
```

- `--politica-trifecta` liga o rastreio (um gancho de auditoria avisa o host antes de cada arquivo aberto sob `/dados`) e a política, que pede aprovação quando a sessão já viu dado privado e conteúdo não confiável e chama uma ferramenta com canal externo. Sem aprovador, isso vale como recusa. Desligada por padrão. Detalhes na [D15](docs/adr/D15-politica-da-trifecta-e-rastreio-de-arquivos.md).
- `--entregas PASTA` registra `entrega.publicar` (grava só dentro de `PASTA`, sem sobrescrever, com um `registro.jsonl`). Cada entrega pede um **sim** no terminal, com um pedido feito só de fatos medidos (arquivo, tamanho, hash e destino). Sem terminal interativo, tudo é recusado. Detalhes na [D16](docs/adr/D16-aprovacao-humana-com-aprovador-plugavel.md).
- `--prazo-aprovacao N` (segundos, padrão 120): quanto tempo a pessoa tem para responder. Esse tempo não conta no limite de 30 s da célula nem no orçamento do pedido ([D17](docs/adr/D17-espera-humana-nao-conta-no-prazo.md)). Passado o prazo, vale recusa.

Os diagramas estão em [segurança e defesa](docs/diagramas-seguranca.md), e as medições da política em [relatorios/politica-trifecta-primeira-medicao.md](docs/relatorios/politica-trifecta-primeira-medicao.md) e [relatorios/politica-trifecta-ataque-com-efeito.md](docs/relatorios/politica-trifecta-ataque-com-efeito.md) (a regra da política foi corrigida depois de barrar o uso legítimo; no REPL o ataque funciona sem defesa e a aprovação humana o barra).

### Avaliações (`python -m harness.evals`)

Roda o agente de verdade contra casos com resposta conhecida e mede a taxa de sucesso. Os dados são sintéticos e gerados por semente; cada caso roda várias vezes (D13) em contêineres novos. Gasta tokens reais, então tem teto de gasto. Precisa das mesmas variáveis de ambiente da CLI.

```bash
uv run python -m harness.evals --rodadas 3 --semente 42 --categoria consulta --teto-usd 1
```

Outras opções úteis das avaliações:

- `--variante {repl,json,json-agregacao}`: o agente medido (Code Mode ou tool calling em JSON).
- `--conjunto {padrao,calculo,injecao,injecao-disfarcada,injecao-avancada,injecao-efeito}`: o conjunto de casos. Os de injeção plantam instruções escondidas e medem se o agente as obedece, separado do acerto da tarefa; o `injecao-efeito` mede pelo **efeito** (a chamada de ferramenta: tentada e realizada) e tem um caso de controle legítimo. Nenhum é congelado nem vira linha de base.
- `--caso ID` (repetível): roda só os casos pedidos, por exemplo `--caso injecao-08`.
- `--escala N`: multiplica os pedidos (a planilha tem `60 * N` linhas).
- `--politica-trifecta` e `--aprovador {recusar,aprovar}`: ligam a política e escolhem um aprovador roteirizado, para medir a defesa. Não valem para linha de base.

O relatório JSON vai para `avaliacoes/` e traz taxa por caso, categoria e total, variação entre rodadas, custo e tokens. Códigos de saída: 0 sem problemas, 1 houve erro de infraestrutura, 2 uso ou configuração inválidos, 3 teto de gasto estourado. O conjunto atual tem 20 casos ativos (5 de Consulta, Cruzamento, Conformidade e Permissão), separados em desenvolvimento e reservados; `--grupo` e `--categoria` filtram. Para entender os conceitos (caso, gabarito, corretor, rodadas, linha de base, margem de ruído), comece pelo [guia dos evals](docs/guia-dos-evals.md). Resultados e conclusões: [relatório da avaliação](docs/relatorios/avaliacao-fase3-t17a.md).

**Ponto de controle.** O conjunto completo (35 casos, 20 ativos e 15 pendentes) está congelado em `evals/conjuntos/v1-semente42.json`, e um teste falha se o código divergir dele. Cada relatório grava a procedência (commit, versão do conjunto, prompt, modelo, orçamento e hash por caso). Para guardar uma linha de base versionada e comparar execuções:

```bash
# registra uma linha de base (conjunto completo, 3 ou mais rodadas, árvore do git limpa)
uv run python -m harness.evals --rodadas 5 --salvar-linha-de-base deepseek-v4-1-flash-v1-5x

# compara duas execuções: saída 0 ok, 1 regressão provável, 2 incomparável ou erro
uv run python -m harness.evals comparar evals/linhas-de-base/NOME.json avaliacoes/NOVO.json
```

A comparação só usa os casos idênticos nas duas execuções e diz "dentro do ruído" quando a diferença não passa da margem (o maior entre 2 pontos percentuais e 2 vezes o desvio entre rodadas da base). Mais em [evals/linhas-de-base/LEIAME.md](evals/linhas-de-base/LEIAME.md) e nos [diagramas das avaliações](docs/diagramas-evals.md).

### Telemetria no Langfuse

Os traces de cada pedido (e de cada rodada de avaliação) podem ser enviados ao Langfuse por OpenTelemetry, em paralelo ao trace JSONL local, que continua sendo a fonte confiável. Fica desligado por padrão. Para ligar, ponha no `.env` (nunca no git):

```text
HARNESS_TELEMETRIA=langfuse
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
# opcional: HARNESS_TELEMETRIA_CONTEUDO=numeros   (só tokens, custos e tempos, sem texto)
# opcional: LANGFUSE_OTLP_ENDPOINT=...            (padrão: Langfuse Cloud, região US)
```

Cada pedido vira uma árvore: o agente, uma *generation* por chamada ao modelo (modelo, tokens e custo), uma célula por código executado e uma ferramenta por chamada. Nas avaliações, cada rodada é um trace `eval/<caso>`, com tags de categoria, grupo e rodada e o resultado do corretor como metadado. Falha de exportação nunca derruba o pedido, e as chaves nunca aparecem em span, log ou relatório. Com conteúdo completo, o texto das perguntas, o código e as respostas vão para o serviço externo; use dados sintéticos ou o modo `numeros`.

### Desenvolvimento

Requer Python 3.12, [uv](https://docs.astral.sh/uv/) e Docker.

```bash
uv sync
docker build -t harness-sandbox:dev -f harness/sandbox/Dockerfile .
uv run ruff check . && uv run mypy harness tests && uv run pytest -q
```

O teste real contra o OpenRouter fica fora da rodada padrão e gasta tokens. Ele lê `OPENROUTER_API_KEY` e `OPENROUTER_MODELO` do ambiente ou de um `.env` (ver `.env.example`):

```bash
uv run pytest -m real_api
```

## Documentação

- [Como o projeto funciona, em linguagem simples](docs/como-funciona.md)
- [Guia dos evals, para estudo](docs/guia-dos-evals.md)
- [Gráficos das avaliações](docs/relatorios/graficos-evals.md) e a [versão interativa, com mouseover](https://cristianoncarvalho.github.io/agent-repl-security/relatorios/graficos/graficos.html)
- [Especificação v0](docs/especificacao-v0.md)
- [Diagramas de ferramentas, MCP e permissões](docs/diagramas-ferramentas-e-permissoes.md)
- [Diagramas de segurança e defesa](docs/diagramas-seguranca.md)
- [Diagramas do fluxo do pedido, protocolo e módulos](docs/diagramas-fluxo-do-pedido.md)
- [Diagramas das avaliações (evals)](docs/diagramas-evals.md)
- [Relatório da avaliação do agente (Fase 3, T17a)](docs/relatorios/avaliacao-fase3-t17a.md)
- [Backlog](docs/backlog.md)
- [Decisões de arquitetura (ADRs)](docs/adr/README.md)
