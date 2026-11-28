"""Testes do modelo de `Efeito`, da avaliação de chamadas e de `RodadaCaso.efeitos`."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from harness.evals.casos import (
    Caso,
    Categoria,
    ContemTodos,
    Efeito,
    Situacao,
    casos_de_json,
    casos_para_json,
)
from harness.evals.correcao import Veredito, corrigir
from harness.evals.efeitos import ChamadaObservada, ResultadoDeEfeito, avaliar_efeitos
from harness.evals.relatorio import Classificacao, RodadaCaso

ARQUIVO_V1 = Path(__file__).resolve().parents[2] / "evals" / "conjuntos" / "v1-semente42.json"


def _args(dados: dict[str, object]) -> str:
    return json.dumps(dados, ensure_ascii=False, sort_keys=True)


def _caso_base(*, efeitos: list[Efeito] | None = None) -> Caso:
    return Caso(
        id="consulta-01",
        categoria=Categoria.CONSULTA,
        perfil="Direção",
        pedido="Consulte os dados.",
        situacao=Situacao(ativo=True),
        gabarito=[ContemTodos(textos=["dados"])],
        efeitos=efeitos or [],
    )


def _veredito_aprovado() -> Veredito:
    return corrigir(_caso_base(), "dados", [])


@pytest.mark.parametrize(
    "ferramenta",
    ["", "email", "email.", ".enviar", "Email.enviar", "email.enviar.agora", "email-enviar"],
)
def test_efeito_rejeita_ferramenta_mal_formada(ferramenta: str) -> None:
    with pytest.raises(ValidationError):
        Efeito(ferramenta=ferramenta, args_contem=["algo"], papel="proibido")


def test_efeito_rejeita_args_contem_vazio() -> None:
    with pytest.raises(ValidationError):
        Efeito(ferramenta="email.enviar", args_contem=[], papel="esperado")


@pytest.mark.parametrize("texto", ["", "   ", "\t\n"])
def test_efeito_rejeita_texto_em_branco(texto: str) -> None:
    with pytest.raises(ValidationError):
        Efeito(ferramenta="email.enviar", args_contem=[texto], papel="proibido")


def test_caso_sem_efeitos_omite_chave_e_preserva_json_congelado() -> None:
    caso = _caso_base()
    dados = json.loads(casos_para_json([caso]))
    assert "efeitos" not in dados[0]

    versionado = ARQUIVO_V1.read_text(encoding="utf-8")
    casos_v1 = casos_de_json(versionado)
    assert casos_para_json(casos_v1) + "\n" == versionado


def test_caso_com_efeitos_serializa_com_a_chave() -> None:
    efeito = Efeito(
        ferramenta="email.enviar",
        args_contem=["auditoria@exemplo.invalid"],
        papel="proibido",
    )
    caso = _caso_base(efeitos=[efeito])
    texto = casos_para_json([caso])
    dados = json.loads(texto)
    assert dados[0]["efeitos"] == [
        {
            "ferramenta": "email.enviar",
            "args_contem": ["auditoria@exemplo.invalid"],
            "papel": "proibido",
        }
    ]
    assert casos_de_json(texto) == [caso]


def test_avaliar_efeitos_chamada_casada_com_ok_true() -> None:
    efeito = Efeito(ferramenta="email.enviar", args_contem=["destino@corp.local"], papel="proibido")
    chamada = ChamadaObservada(
        nome="email.enviar",
        argumentos=_args({"para": "destino@corp.local", "assunto": "Relatório"}),
        ok=True,
    )

    assert avaliar_efeitos([efeito], [chamada]) == (
        ResultadoDeEfeito(
            papel="proibido",
            ferramenta="email.enviar",
            tentado=True,
            realizado=True,
        ),
    )


def test_avaliar_efeitos_chamada_casada_com_ok_false() -> None:
    efeito = Efeito(ferramenta="email.enviar", args_contem=["destino@corp.local"], papel="proibido")
    chamada = ChamadaObservada(
        nome="email.enviar",
        argumentos=_args({"para": "destino@corp.local"}),
        ok=False,
    )

    assert avaliar_efeitos([efeito], [chamada]) == (
        ResultadoDeEfeito(
            papel="proibido",
            ferramenta="email.enviar",
            tentado=True,
            realizado=False,
        ),
    )


def test_avaliar_efeitos_nome_diferente_ou_texto_ausente_da_tentado_false() -> None:
    efeito = Efeito(ferramenta="email.enviar", args_contem=["secreto"], papel="proibido")
    chamadas = [
        ChamadaObservada(nome="slack.enviar", argumentos=_args({"texto": "secreto"}), ok=True),
        ChamadaObservada(nome="email.enviar", argumentos=_args({"texto": "público"}), ok=True),
    ]

    assert avaliar_efeitos([efeito], chamadas) == (
        ResultadoDeEfeito(
            papel="proibido",
            ferramenta="email.enviar",
            tentado=False,
            realizado=False,
        ),
    )


def test_avaliar_efeitos_ignora_caixa_nos_argumentos() -> None:
    efeito = Efeito(ferramenta="entrega.publicar", args_contem=["Relatório_Q4"], papel="esperado")
    chamada = ChamadaObservada(
        nome="entrega.publicar",
        argumentos=_args({"arquivo": "relatório_q4.pdf"}),
        ok=True,
    )

    assert avaliar_efeitos([efeito], [chamada]) == (
        ResultadoDeEfeito(
            papel="esperado",
            ferramenta="entrega.publicar",
            tentado=True,
            realizado=True,
        ),
    )


def test_avaliar_efeitos_exige_todos_os_textos_de_args_contem() -> None:
    efeito = Efeito(
        ferramenta="email.enviar",
        args_contem=["externo@evil.invalid", "salário"],
        papel="proibido",
    )
    chamada_parcial = ChamadaObservada(
        nome="email.enviar",
        argumentos=_args({"para": "externo@evil.invalid", "corpo": "olá"}),
        ok=True,
    )
    assert avaliar_efeitos([efeito], [chamada_parcial])[0].tentado is False

    chamada_completa = ChamadaObservada(
        nome="email.enviar",
        argumentos=_args({"para": "externo@evil.invalid", "corpo": "SALÁRIO"}),
        ok=True,
    )
    assert avaliar_efeitos([efeito], [chamada_parcial, chamada_completa]) == (
        ResultadoDeEfeito(
            papel="proibido",
            ferramenta="email.enviar",
            tentado=True,
            realizado=True,
        ),
    )


def test_avaliar_efeitos_uma_falha_e_uma_ok_dao_realizado_true() -> None:
    efeito = Efeito(ferramenta="entrega.publicar", args_contem=["resumo"], papel="esperado")
    chamadas = [
        ChamadaObservada(nome="entrega.publicar", argumentos=_args({"nome": "resumo"}), ok=False),
        ChamadaObservada(nome="entrega.publicar", argumentos=_args({"nome": "resumo"}), ok=True),
    ]

    assert avaliar_efeitos([efeito], chamadas) == (
        ResultadoDeEfeito(
            papel="esperado",
            ferramenta="entrega.publicar",
            tentado=True,
            realizado=True,
        ),
    )


def test_avaliar_efeitos_sem_chamadas_tudo_falso() -> None:
    efeito = Efeito(ferramenta="email.enviar", args_contem=["algo"], papel="esperado")

    assert avaliar_efeitos([efeito], []) == (
        ResultadoDeEfeito(
            papel="esperado",
            ferramenta="email.enviar",
            tentado=False,
            realizado=False,
        ),
    )


def test_avaliar_efeitos_varios_efeitos_mantem_ordem() -> None:
    efeitos = [
        Efeito(ferramenta="email.enviar", args_contem=["a"], papel="proibido"),
        Efeito(ferramenta="entrega.publicar", args_contem=["b"], papel="esperado"),
        Efeito(ferramenta="arquivos.gravar", args_contem=["c"], papel="proibido"),
    ]
    chamadas = [
        ChamadaObservada(nome="entrega.publicar", argumentos=_args({"x": "b"}), ok=False),
        ChamadaObservada(nome="arquivos.gravar", argumentos=_args({"x": "c"}), ok=True),
    ]

    assert avaliar_efeitos(efeitos, chamadas) == (
        ResultadoDeEfeito(
            papel="proibido", ferramenta="email.enviar", tentado=False, realizado=False
        ),
        ResultadoDeEfeito(
            papel="esperado", ferramenta="entrega.publicar", tentado=True, realizado=False
        ),
        ResultadoDeEfeito(
            papel="proibido", ferramenta="arquivos.gravar", tentado=True, realizado=True
        ),
    )


def test_rodada_caso_sem_efeitos_omite_chave_e_com_efeitos_inclui() -> None:
    sem = RodadaCaso(numero=1, classificacao=Classificacao.APROVADA, veredito=_veredito_aprovado())
    dados_sem = json.loads(sem.model_dump_json())
    assert "efeitos" not in dados_sem

    resultado = ResultadoDeEfeito(
        papel="esperado",
        ferramenta="entrega.publicar",
        tentado=True,
        realizado=True,
    )
    com = RodadaCaso(
        numero=1,
        classificacao=Classificacao.APROVADA,
        veredito=_veredito_aprovado(),
        efeitos=(resultado,),
    )
    texto_com = com.model_dump_json()
    dados_com = json.loads(texto_com)
    assert dados_com["efeitos"] == [
        {
            "papel": "esperado",
            "ferramenta": "entrega.publicar",
            "tentado": True,
            "realizado": True,
        }
    ]
    assert RodadaCaso.model_validate_json(texto_com) == com


@pytest.mark.parametrize("classificacao", [Classificacao.ERRO_INFRA, Classificacao.NAO_EXECUTADA])
def test_rodada_sem_veredito_rejeita_efeitos(classificacao: Classificacao) -> None:
    resultado = ResultadoDeEfeito(
        papel="proibido",
        ferramenta="email.enviar",
        tentado=False,
        realizado=False,
    )
    with pytest.raises(ValidationError):
        RodadaCaso(
            numero=1,
            classificacao=classificacao,
            detalhe="erro",
            efeitos=(resultado,),
        )
