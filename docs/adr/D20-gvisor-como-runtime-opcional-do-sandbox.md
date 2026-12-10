# D20 — gVisor como runtime opcional do sandbox, validado em Linux

- Status: proposta (não implementada)
- Data: 10/12/2026
- Relacionadas: D4 (isolamento), D12 (ponte em descritor dedicado), D15 (política da trifecta), D18 (leitura de saída por `exec`), [roteiro de validação](../gvisor-validacao.md)

## Contexto

O código que o modelo escreve roda num contêiner Docker endurecido: sem rede, sem root, sistema de arquivos só de leitura, `no-new-privileges`, limites de processos, CPU e memória. Esse contêiner **compartilha o kernel do host**. Uma falha no kernel permitiria a esse código escapar, e as camadas de cima (o gancho de auditoria da D15, a política, a aprovação) não detêm código que fuja do interpretador, por exemplo via `ctypes` ou um subprocesso.

O gVisor (`runsc`) é um runtime compatível com o Docker que troca o kernel compartilhado por um kernel reimplementado em espaço de usuário. O código do sandbox conversa com ele, e não com o kernel real, o que reduz a superfície de ataque. Na API do Docker a mudança é um parâmetro de criação do contêiner (`runtime="runsc"`).

## Restrição

O gVisor só roda em Linux. O ambiente de desenvolvimento é macOS com Docker Desktop, cujo único runtime é o `runc`. Por isso **nada foi implementado**: sem uma máquina Linux, não há como validar que o sandbox continua funcionando sob o gVisor, e código não validado nessa camada daria falsa sensação de proteção.

## Decisão

1. **Runtime opcional, desligado por padrão.** Quando for implementado, o runtime vira um parâmetro do sandbox (por exemplo `--runtime runsc`), e o padrão continua `runc`, para o Mac e para as medições existentes não mudarem.
2. **Falha fechada.** Se `runsc` for pedido e não existir no Docker, o sandbox recusa subir, em vez de cair para `runc` em silêncio.
3. **Validar antes de confiar.** O gVisor só passa a contar como defesa depois do roteiro de validação em Linux, que confere compatibilidade e custo.
4. **Fora do escopo desta decisão:** ele não substitui as outras camadas. A rede desligada, os limites e a política seguem valendo.

## Hipóteses a verificar na VPS

Não são fatos: ficam como pontos de atenção para o roteiro.

- A ponte em descritor dedicado (D12) funciona sob o gVisor, que reimplementa a passagem de descritores.
- A leitura de saída por `exec` com `O_NOFOLLOW` em `tmpfs` (D18) se comporta igual.
- O gancho de auditoria (`sys.addaudithook`) não muda, porque roda dentro do interpretador.
- As bibliotecas do sandbox (planilhas e documentos) funcionam sem chamadas de sistema não suportadas.
- O tempo de partida do contêiner e o custo por rodada sobem, e é preciso saber quanto.

## Alternativas descartadas

- **Implementar já, sem validar.** Dá a impressão de proteção que ninguém conferiu.
- **Máquina virtual leve (Firecracker ou Kata).** Isolamento ainda mais forte, mas muito mais trabalho e fora do roteiro desta fase.
- **Ficar só com o contêiner.** É o estado atual, e a D15 já registra a limitação.

## Consequências

- A defesa contra fuga do interpretador continua limitada ao contêiner endurecido até a validação em Linux.
- A peça 4 da Fase 4 fica com o estado "decidida, aguardando validação".
