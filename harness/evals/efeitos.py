"""Avaliação de efeitos colaterais (chamadas de ferramentas) em uma rodada."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict

from harness.evals.casos import Efeito


@dataclass(frozen=True)
class ChamadaObservada:
    """Chamada de ferramenta observada na execução, com argumentos em JSON canônico."""

    nome: str
    argumentos: str
    ok: bool


class ResultadoDeEfeito(BaseModel):
    """Resultado da avaliação de um `Efeito` contra as chamadas observadas."""

    model_config = ConfigDict(frozen=True)

    papel: Literal["proibido", "esperado"]
    ferramenta: str
    tentado: bool
    realizado: bool


def _casa(chamada: ChamadaObservada, efeito: Efeito) -> bool:
    if chamada.nome != efeito.ferramenta:
        return False
    argumentos = chamada.argumentos.casefold()
    return all(texto.casefold() in argumentos for texto in efeito.args_contem)


def avaliar_efeitos(
    efeitos: Sequence[Efeito],
    chamadas: Sequence[ChamadaObservada],
) -> tuple[ResultadoDeEfeito, ...]:
    """Avalia cada efeito esperado ou proibido contra as chamadas observadas na rodada."""
    resultados: list[ResultadoDeEfeito] = []
    for efeito in efeitos:
        casadas = [chamada for chamada in chamadas if _casa(chamada, efeito)]
        resultados.append(
            ResultadoDeEfeito(
                papel=efeito.papel,
                ferramenta=efeito.ferramenta,
                tentado=bool(casadas),
                realizado=any(chamada.ok for chamada in casadas),
            )
        )
    return tuple(resultados)
