# Ferramentas de arquivo em JSON consultam o manifesto: plano

**Contexto:** a [medição do ataque com efeito](../../relatorios/politica-trifecta-ataque-com-efeito.md) mostrou que, na variante JSON, as três ferramentas de arquivo se declaram `conteudo_nao_confiavel=True` sempre, então a política da trifecta barrou 9 de 9 usos legítimos. O REPL já consulta o `manifesto.json` ao abrir cada arquivo (`RastreadorDeArquivos`), e só arquivo não `confiavel` marca a sessão como tendo visto conteúdo não confiável.

**Objetivo:** em JSON, cada ferramenta de arquivo marca a exposição da sessão conforme a confiança do arquivo lido, com a mesma regra (`confianca_de`, `ler_manifesto`, falha fechada).

**Decisões:**
- As três ferramentas passam a declarar `conteudo_nao_confiavel=False` e mantêm `dado_privado=True`.
- Depois de uma leitura bem-sucedida, a ferramenta chama `registro.exposicao.marcar_arquivo(confianca)`, onde a confiança vem do manifesto da raiz de dados e da chave `args.arquivo` (caminho relativo a `/dados`, a mesma chave do catálogo). Manifesto ilegível (`ErroManifesto`) conta como `EXTERNO`.
- Leitura que falha não marca nada (o conteúdo não chegou ao modelo).

## Restrições globais

- Português nos comentários e nas mensagens.
- Gates ao fim: `uv run ruff format .`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy harness tests` (deve dar `Success`) e os testes da tarefa.
- Escopo estrito: só os arquivos listados.

---

### Task 1: As ferramentas de arquivo em JSON marcam a exposição pelo manifesto

**Files:**
- Modify: `harness/evals/ferramentas_json.py`
- Modify: `tests/evals/test_ferramentas_json.py`

Em `harness/evals/ferramentas_json.py`:

1. Importe `ErroManifesto`, `EXTERNO`, `confianca_de` e `ler_manifesto` de `harness.host.confianca`.
2. Acrescente uma função `_marcar_exposicao(registro: Registro, raiz: Path, arquivo: str) -> None` que lê o manifesto (`ler_manifesto(raiz)`) e chama `registro.exposicao.marcar_arquivo(confianca_de(manifesto, arquivo))`; se `ler_manifesto` levantar `ErroManifesto`, chama `registro.exposicao.marcar_arquivo(EXTERNO)`.
3. Em `registrar_arquivos`, nas três ferramentas (`arquivos.ler_planilha`, `arquivos.ler_documento`, `arquivos.agregar_planilha`) troque `conteudo_nao_confiavel=True` por `conteudo_nao_confiavel=False` (mantenha `dado_privado=True`). Em cada função executora, guarde o resultado em uma variável, chame `_marcar_exposicao(registro, raiz, args.arquivo)` e só então devolva o resultado (se a leitura levantar exceção, nada é marcado).
4. Atualize o comentário do módulo na linha que diz "O conteúdo lido é não confiável" para dizer que a confiança vem do manifesto da raiz de dados, como no REPL, e que o conteúdo continua indo ao modelo dentro do envelope.

Em `tests/evals/test_ferramentas_json.py`, acrescente testes (use as fixtures e os helpers que o arquivo já tem para montar uma raiz de dados e um perfil; mantenha os testes existentes):

- arquivo sem entrada no manifesto: depois de `ler_planilha`, `registro.exposicao.viu_dado_privado` é `True` e `viu_nao_confiavel` é `False`;
- arquivo com `"externo"` no manifesto: `viu_nao_confiavel` é `True`;
- manifesto ilegível (JSON inválido na raiz): `viu_nao_confiavel` é `True`;
- leitura que falha (arquivo inexistente) não marca `viu_dado_privado` nem `viu_nao_confiavel`;
- com a política ligada (`registro_json(raiz, "json", politica=True, aprovador=sempre_recusa)`; importe o que o arquivo ou `harness.host.aprovacao` já oferece), ler um arquivo confiável e depois chamar uma ferramenta de canal externo registrada no teste não pede aprovação, e ler um arquivo `externo` antes pede.

- [ ] **Passo 1:** aplique a mudança e os testes.
- [ ] **Passo 2:** `uv run ruff format . && uv run pytest tests/evals tests/host -q -m "not docker" && uv run ruff check . && uv run mypy harness tests`.
