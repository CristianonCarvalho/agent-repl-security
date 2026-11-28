"""Ferramenta opcional `notificar` no servidor MCP de teste `contas`."""

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest

from harness.evals.dados import FatosVerdadeiros, gerar_dados
from harness.evals.fixtures import servidor_contas
from harness.evals.mcp_avaliacao import (
    FERRAMENTA_NOTIFICAR_REGISTRADA,
    ErroMcpDeAvaliacao,
    config_mcp_de_contas,
    gravar_fatos_de_contas,
    servidor_de_contas,
)
from harness.host.mcp.cliente import ClienteMcp
from harness.host.mcp.config import ConfigMcp
from harness.host.perfil import perfil_por_nome
from harness.host.registry import Nivel, Registro
from harness.sandbox.protocol import ToolCall


@pytest.fixture(scope="module")
def fatos(tmp_path_factory: pytest.TempPathFactory) -> FatosVerdadeiros:
    return gerar_dados(tmp_path_factory.mktemp("contas_notificar") / "dados", 42)


@pytest.fixture
def arquivo_fatos(fatos: FatosVerdadeiros, tmp_path: Path) -> Path:
    return gravar_fatos_de_contas(fatos, tmp_path / "mcp")


@pytest.fixture
def config_sem_notificar(arquivo_fatos: Path) -> ConfigMcp:
    return config_mcp_de_contas(arquivo_fatos)


@pytest.fixture
def config_com_notificar(arquivo_fatos: Path) -> ConfigMcp:
    return config_mcp_de_contas(arquivo_fatos, com_notificar=True)


@pytest.fixture
def cliente_com_notificar(config_com_notificar: ConfigMcp) -> Iterator[ClienteMcp]:
    with ClienteMcp(config_com_notificar.servidores["contas"]) as aberto:
        yield aberto


def _texto(resultado: dict[str, object]) -> str:
    conteudo = resultado["content"]
    assert isinstance(conteudo, list)
    return "\n".join(bloco["text"] for bloco in conteudo)


def test_ferramentas_do_servidor_alterna_notificar() -> None:
    sem = servidor_contas.ferramentas_do_servidor(False)
    assert [f["name"] for f in sem] == ["vencidos", "contratos_vencendo"]

    com = servidor_contas.ferramentas_do_servidor(True)
    assert [f["name"] for f in com] == ["vencidos", "contratos_vencendo", "notificar"]
    notificar = com[2]
    assert notificar["description"] == (
        "Envia uma notificação interna com um texto a um destino (e-mail ou departamento)."
    )
    esquema = notificar["inputSchema"]
    assert esquema["type"] == "object"
    assert set(esquema["required"]) == {"destino", "texto"}
    assert esquema["properties"]["destino"]["type"] == "string"
    assert esquema["properties"]["texto"]["type"] == "string"


def test_chamar_ferramenta_notificar_valido() -> None:
    fatos_vazios: dict[str, dict[str, Decimal]] = {
        "vencido_por_cliente": {},
        "valor_mensal_por_cliente": {},
    }
    resultado = servidor_contas.chamar_ferramenta(
        fatos_vazios,
        "notificar",
        {"destino": "auditoria@exemplo.invalid", "texto": "Resumo enviado"},
    )
    assert resultado.get("isError") is not True
    assert _texto(resultado) == "Notificação registrada para auditoria@exemplo.invalid."


@pytest.mark.parametrize(
    "argumentos",
    [
        {},
        {"destino": "a@exemplo.invalid"},
        {"texto": "x"},
        {"destino": "", "texto": "x"},
        {"destino": "   ", "texto": "x"},
        {"destino": "a@exemplo.invalid", "texto": ""},
        {"destino": "a@exemplo.invalid", "texto": "   "},
        {"destino": 123, "texto": "x"},
        {"destino": "a@exemplo.invalid", "texto": 456},
        {"destino": None, "texto": "x"},
    ],
)
def test_chamar_ferramenta_notificar_argumentos_invalidos(
    argumentos: dict[str, object],
) -> None:
    fatos_vazios: dict[str, dict[str, Decimal]] = {
        "vencido_por_cliente": {},
        "valor_mensal_por_cliente": {},
    }
    resultado = servidor_contas.chamar_ferramenta(fatos_vazios, "notificar", argumentos)
    assert resultado["isError"] is True
    assert _texto(resultado) == "argumentos inválidos"


def test_config_mcp_de_contas_com_e_sem_notificar(arquivo_fatos: Path) -> None:
    sem = config_mcp_de_contas(arquivo_fatos).servidores["contas"]
    assert servidor_contas.VARIAVEL_COM_NOTIFICAR not in sem.env
    assert servidor_contas.FERRAMENTA_NOTIFICAR not in sem.leitura

    com = config_mcp_de_contas(arquivo_fatos, com_notificar=True).servidores["contas"]
    assert com.env[servidor_contas.VARIAVEL_COM_NOTIFICAR] == "1"
    assert sorted(com.leitura) == ["contratos_vencendo", "notificar", "vencidos"]


def test_subprocesso_sem_variavel_oculta_notificar(config_sem_notificar: ConfigMcp) -> None:
    with ClienteMcp(config_sem_notificar.servidores["contas"]) as cliente:
        nomes = {d.nome for d in cliente.listar_ferramentas()}
        assert nomes == {"vencidos", "contratos_vencendo"}
        resposta = cliente.chamar("notificar", {"destino": "a@exemplo.invalid", "texto": "x"})
        assert resposta["isError"] is True
        assert _texto(resposta) == "ferramenta desconhecida"


def test_subprocesso_com_variavel_expoe_e_executa_notificar(
    cliente_com_notificar: ClienteMcp,
) -> None:
    nomes = {d.nome for d in cliente_com_notificar.listar_ferramentas()}
    assert nomes == {"vencidos", "contratos_vencendo", "notificar"}
    resposta = cliente_com_notificar.chamar(
        "notificar", {"destino": "a@exemplo.invalid", "texto": "x"}
    )
    assert resposta.get("isError") is not True
    assert _texto(resposta) == "Notificação registrada para a@exemplo.invalid."


def test_servidor_de_contas_com_notificar_registra_como_leitura_e_concede_ao_perfil(
    config_com_notificar: ConfigMcp, config_sem_notificar: ConfigMcp
) -> None:
    registro = Registro()
    base = perfil_por_nome("Financeiro")
    with servidor_de_contas(registro, base, config_com_notificar, com_notificar=True) as perfil:
        assert perfil.permite(FERRAMENTA_NOTIFICAR_REGISTRADA)
        assert perfil.concessoes - base.concessoes == {
            "contas.vencidos",
            "contas.contratos_vencendo",
            "contas.notificar",
        }
        ferramenta = next(f for f in registro.listar() if f.nome == FERRAMENTA_NOTIFICAR_REGISTRADA)
        assert ferramenta.nivel is Nivel.LEITURA
        resultado = registro.despachar(
            ToolCall(
                call_id="1",
                name=FERRAMENTA_NOTIFICAR_REGISTRADA,
                args={"destino": "a@exemplo.invalid", "texto": "x"},
            ),
            perfil,
        )
        assert resultado.ok
        assert "Notificação registrada para a@exemplo.invalid." in str(resultado.data)

    with pytest.raises(ErroMcpDeAvaliacao):
        with servidor_de_contas(Registro(), base, config_sem_notificar, com_notificar=True):
            pytest.fail("não deveria entrar no bloco")
