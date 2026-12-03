# D16 — Aprovação humana por interface plugável, com pedido feito só de fatos medidos

- Status: aceita
- Data: 27/11/2026
- Relacionadas: D12 e D17 (espera), D15 (política), regra de segurança 4, spec da peça 2 da Fase 4

## Contexto

A regra 4 exige aprovação humana por chamada para escrita externa, e a política da trifecta (D15) devolve `PEDIR_APROVACAO`. Até aqui o registro recusava tudo o que não era leitura com a mensagem "a aprovação ainda não existe". Era preciso uma pessoa que responde, e uma primeira ação com efeito real para a regra proteger.

## Decisão

1. **Interface `Aprovador`.** Recebe um `PedidoDeAprovacao` e um prazo, e devolve `APROVADO`, `RECUSADO` ou `EXPIRADO`. Implementações: `AprovadorDeTerminal`, `sempre_aprova` e `sempre_recusa` (as duas últimas para as avaliações e os testes). Outras formas de aprovar (arquivo de pendências, painel web) entram pela mesma interface.
2. **Pedido só de fatos medidos.** As linhas que a pessoa vê (arquivo, tamanho, hash, destinatário) são montadas pelo host. Nenhum texto escrito pelo modelo entra, e todo valor passa por `limpar_para_exibicao` (sem caracteres de controle nem escapes ANSI, no máximo 200 caracteres). Isso impede o modelo de induzir a pessoa a aprovar.
3. **Uma pergunta por chamada.** O registro calcula os motivos (`nivel`, `trifecta`) e pergunta uma vez, mesmo quando a chamada cai nos dois. A aprovação vale uma chamada, sem "lembrar a escolha".
4. **Falha segura.** Aprovador que levanta exceção conta como recusa, e `EXPIRADO` e a entrada sem terminal também recusam.
5. **Sem aprovador, nada muda.** O comportamento e as mensagens anteriores continuam para quem não configura um.
6. **Primeira ação com efeito: `entrega.publicar`.** Valida caminho, destinatário, extensão, tamanho e macros **antes** de pedir a aprovação, e grava exatamente o conteúdo que a pessoa viu, sem sobrescrever, com um registro em `registro.jsonl`.

## Alternativas descartadas

- **Arquivo de pedidos pendentes** e **painel web:** servem a aprovação fora do terminal, mas são peças de infraestrutura e de interface maiores do que a medição exige. Ficam para depois, pela mesma interface.
- **Decidir no modelo:** o modelo não pode aprovar a si mesmo.

## Consequências

- Sem terminal interativo, o aprovador recusa tudo. É seguro, mas deixa `entrega.publicar` inutilizável até haver outro aprovador.
- Quem aprova por hábito anula a regra. O pedido curto e verificado reduz o risco, e a medição com `--aprovador aprovar` mostra o efeito de uma aprovação descuidada.
- Eventos de trace `aprovacao_pedida` e `aprovacao_resposta`, só com decisão e tempo de espera, nunca com o conteúdo do arquivo.
