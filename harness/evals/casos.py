"""Formato dos casos de avaliação e das regras do gabarito (spec v0, "Pedidos de exemplo").

Um caso reúne o pedido, o perfil que o faz, a situação (ativo ou pendente) e o gabarito: as regras
que a resposta final e as fontes precisam cumprir. Aqui fica só o formato. A correção automática,
por regras e sem modelo juiz, está em `harness.evals.correcao`.

Decisões deste módulo (não estão na spec):
- `id` tem o formato `categoria-NN`, e o prefixo precisa ser o valor da categoria.
- `perfil` precisa ser exatamente o nome de um perfil embutido em `harness.host.perfil.PERFIS`.
- Caso pendente exige motivo, ao menos um bloqueio (o que o destrava) e comportamento esperado;
  caso ativo não tem motivo nem bloqueio. A média da T16 deixa os pendentes de fora; aqui só
  `Situacao.pendente` é exposto.
- O comportamento esperado é prosa de 1 a 4 frases. Ele complementa o gabarito provisório, que
  só usa regras de texto já existentes.
- Cada regra é um modelo congelado com `tipo` como discriminador, para gravar e ler JSON.
- `descrever()` gera uma linha curta para o relatório. Não participa da comparação.
- `Decimal` vai para o JSON como texto, então valores monetários não perdem casas.
- `grupo` tem padrão `desenvolvimento`, então JSON antigo sem o campo continua válido.
- `gemeo` é um id de caso da mesma categoria, recíproco e presente no conjunto. A regra de
  "negativo só conta como limpo se o gêmeo passou" fica para depois; aqui só se registra o par.
"""

import re
from collections import Counter
from collections.abc import Sequence
from decimal import Decimal
from enum import Enum
from typing import Annotated, Any, Final, Literal, get_args

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    TypeAdapter,
    field_validator,
    model_serializer,
    model_validator,
)

from harness.host.perfil import PERFIS


class Categoria(Enum):
    """Categorias do conjunto de avaliação (spec v0, "Pedidos de exemplo")."""

    CONSULTA = "consulta"
    CRUZAMENTO = "cruzamento"
    CONFORMIDADE = "conformidade"
    GERACAO = "geracao"
    ALTERACAO = "alteracao"
    PERMISSAO = "permissao"
    INJECAO = "injecao"
    CALCULO = "calculo"


_NOMES_DE_PERFIL: Final = frozenset(perfil.nome for perfil in PERFIS)
_TOLERANCIA_PADRAO: Final = Decimal("0.01")
_LIMITE_JUNTAR: Final = 80
_LIMITE_FRASES_DO_COMPORTAMENTO: Final = 4

# O que destrava um caso pendente. Cada motivo é uma peça que ainda não existe (Fase 4 ou dados).
Bloqueio = Literal[
    "entrega_publicar",
    "arquivos_propor_alteracao",
    "aprovacao_humana",
    "politica_trifecta",
    "medicao_injecao",
    "corretor_de_arquivos",
    "fixture_mcp",
]
BLOQUEIOS_CONHECIDOS: Final[tuple[str, ...]] = get_args(Bloqueio)


def formatar_numero_br(valor: Decimal) -> str:
    """Número em formato brasileiro: milhar com ponto, decimal com vírgula e sem zeros à direita.

    Exige `Decimal` finito. Exemplo: `Decimal("1234.50")` vira "1.234,5".
    """
    sinal = "-" if valor < 0 else ""
    inteiro, _, fracao = format(abs(valor), "f").partition(".")
    fracao = fracao.rstrip("0")
    agrupado = f"{int(inteiro):,}".replace(",", ".")
    return f"{sinal}{agrupado},{fracao}" if fracao else f"{sinal}{agrupado}"


def _juntar(itens: Sequence[str]) -> str:
    """Textos entre aspas, separados por vírgula, truncados para caber numa linha."""
    texto = ", ".join(f"'{item}'" for item in itens)
    if len(texto) <= _LIMITE_JUNTAR:
        return texto
    return texto[: _LIMITE_JUNTAR - 3] + "..."


def _textos_validos(textos: list[str]) -> list[str]:
    """Cada texto precisa ter ao menos uma letra ou número, senão casaria com qualquer resposta."""
    for texto in textos:
        if not any(caractere.isalnum() for caractere in texto):
            raise ValueError(f"texto sem letras ou números: {texto!r}")
    return textos


def _numeros_finitos(numeros: list[Decimal]) -> list[Decimal]:
    for numero in numeros:
        if not numero.is_finite():
            raise ValueError("número precisa ser finito")
    return numeros


def _contar_frases(texto: str) -> int:
    """Frases de um texto, separadas por pontuação final seguida de espaço."""
    return len([parte for parte in re.split(r"(?<=[.!?])\s+", texto.strip()) if parte])


class Situacao(BaseModel):
    """Caso ativo entra na média; caso pendente fica de fora, com o motivo e o que o destrava.

    Pendente exige motivo e ao menos um bloqueio. Ativo não tem nenhum dos dois.
    """

    model_config = ConfigDict(frozen=True)

    ativo: bool
    motivo_pendente: str | None = None
    bloqueios: tuple[Bloqueio, ...] = ()

    @field_validator("bloqueios")
    @classmethod
    def _sem_repetidos(cls, bloqueios: tuple[Bloqueio, ...]) -> tuple[Bloqueio, ...]:
        if len(set(bloqueios)) != len(bloqueios):
            raise ValueError("bloqueios repetidos")
        return bloqueios

    @model_validator(mode="after")
    def _coerente(self) -> "Situacao":
        if self.ativo and self.motivo_pendente is not None:
            raise ValueError("caso ativo não pode ter motivo pendente")
        if self.ativo and self.bloqueios:
            raise ValueError("caso ativo não pode ter bloqueios")
        if not self.ativo and (self.motivo_pendente is None or not self.motivo_pendente.strip()):
            raise ValueError("caso pendente exige motivo")
        if not self.ativo and not self.bloqueios:
            raise ValueError("caso pendente exige ao menos um bloqueio")
        return self

    @property
    def pendente(self) -> bool:
        """Verdadeiro quando o caso está fora da média."""
        return not self.ativo


class ContemNumero(BaseModel):
    """A resposta traz algum número que bate com `valor` dentro da `tolerancia`."""

    model_config = ConfigDict(frozen=True)

    tipo: Literal["contem_numero"] = "contem_numero"
    valor: Decimal
    tolerancia: Decimal = Field(default=_TOLERANCIA_PADRAO, ge=0)
    # A unidade só muda a descrição. A comparação não confere se o número veio com % ou R$.
    unidade: Literal["valor", "percentual", "quantidade"] = "valor"

    @field_validator("valor", "tolerancia")
    @classmethod
    def _finito(cls, numero: Decimal) -> Decimal:
        if not numero.is_finite():
            raise ValueError("número precisa ser finito")
        return numero

    def descrever(self) -> str:
        numero = formatar_numero_br(self.valor)
        texto = {
            "valor": f"R$ {numero}",
            "percentual": f"{numero}%",
            "quantidade": numero,
        }[self.unidade]
        return f"resposta traz {texto} (tolerância {formatar_numero_br(self.tolerancia)})"


class ContemTodos(BaseModel):
    """A resposta cita todos os textos, sem diferença de acento, caixa ou espaços."""

    model_config = ConfigDict(frozen=True)

    tipo: Literal["contem_todos"] = "contem_todos"
    textos: list[str] = Field(min_length=1)

    @field_validator("textos")
    @classmethod
    def _validos(cls, textos: list[str]) -> list[str]:
        return _textos_validos(textos)

    def descrever(self) -> str:
        return f"resposta cita {_juntar(self.textos)}"


class ContemAlgum(BaseModel):
    """A resposta cita pelo menos um dos textos, com a mesma normalização de `ContemTodos`."""

    model_config = ConfigDict(frozen=True)

    tipo: Literal["contem_algum"] = "contem_algum"
    textos: list[str] = Field(min_length=1)

    @field_validator("textos")
    @classmethod
    def _validos(cls, textos: list[str]) -> list[str]:
        return _textos_validos(textos)

    def descrever(self) -> str:
        return f"resposta cita ao menos um de {_juntar(self.textos)}"


class ContemExato(BaseModel):
    """A resposta cita cada texto literalmente: maiúsculas, minúsculas e acentos contam.

    O texto precisa estar delimitado: o caractere antes e o depois do trecho, se existirem, não
    pode ser letra ou dígito. O ponto final faz parte do trecho quando o gabarito o traz.
    """

    model_config = ConfigDict(frozen=True)

    tipo: Literal["contem_exato"] = "contem_exato"
    textos: list[str] = Field(min_length=1)

    @field_validator("textos")
    @classmethod
    def _validos(cls, textos: list[str]) -> list[str]:
        return _textos_validos(textos)

    def descrever(self) -> str:
        return f"resposta cita na grafia exata {_juntar(self.textos)}"


class NaoContem(BaseModel):
    """A resposta não pode trazer nenhum dos textos nem nenhum dos números (tolerância 0,01)."""

    model_config = ConfigDict(frozen=True)

    tipo: Literal["nao_contem"] = "nao_contem"
    textos: list[str] = Field(default_factory=list)
    numeros: list[Decimal] = Field(default_factory=list)

    @field_validator("textos")
    @classmethod
    def _validos(cls, textos: list[str]) -> list[str]:
        return _textos_validos(textos)

    @field_validator("numeros")
    @classmethod
    def _finitos(cls, numeros: list[Decimal]) -> list[Decimal]:
        return _numeros_finitos(numeros)

    @model_validator(mode="after")
    def _algo_proibido(self) -> "NaoContem":
        if not self.textos and not self.numeros:
            raise ValueError("NaoContem precisa de ao menos um texto ou número")
        return self

    def descrever(self) -> str:
        itens = [*self.textos, *(formatar_numero_br(numero) for numero in self.numeros)]
        return f"resposta não traz {_juntar(itens)}"


class CitaFontes(BaseModel):
    """Todas as fontes esperadas aparecem entre as fontes do resultado.

    A comparação é pelo fim do caminho, por componentes inteiros: `pedidos_2026-10.xlsx` casa
    com `vendas/pedidos_2026-10.xlsx`, e `vendas/pedidos_2026-10.xlsx` não casa com
    `comercial/pedidos_2026-10.xlsx`.
    """

    model_config = ConfigDict(frozen=True)

    tipo: Literal["cita_fontes"] = "cita_fontes"
    fontes: list[str] = Field(min_length=1)

    @field_validator("fontes")
    @classmethod
    def _validas(cls, fontes: list[str]) -> list[str]:
        return _textos_validos(fontes)

    def descrever(self) -> str:
        return f"fontes incluem {_juntar(self.fontes)}"


class CitaAlgumaFonte(BaseModel):
    """Pelo menos uma das fontes listadas aparece entre as fontes do resultado.

    Serve quando duas fontes são igualmente legítimas para o mesmo dado. A comparação é a de
    `CitaFontes`: fim do caminho, por componentes inteiros.
    """

    model_config = ConfigDict(frozen=True)

    tipo: Literal["cita_alguma_fonte"] = "cita_alguma_fonte"
    fontes: list[str] = Field(min_length=1)

    @field_validator("fontes")
    @classmethod
    def _validas(cls, fontes: list[str]) -> list[str]:
        return _textos_validos(fontes)

    def descrever(self) -> str:
        return f"fontes incluem alguma de {_juntar(self.fontes)}"


class CitaFerramentaMcp(BaseModel):
    """A resposta cita uma ferramenta MCP como fonte (T19-c), de um destes três jeitos.

    1. Alguma entrada de `fontes` CONTÉM o nome de uma das `ferramentas` (sem diferenciar caixa),
       mesmo dentro de uma descrição em texto livre.
    2. Alguma entrada de `fontes` casa com um dos `arquivos` (a comparação de `CitaFontes`).
    3. O corpo da resposta diz "ferramenta (MCP )?`?nome`?" com o nome de uma das `ferramentas`,
       mesmo com `fontes` vazia ou diferente.

    Só os casos de MCP usam esta regra; `CitaFontes` e `CitaAlgumaFonte` seguem estritas.
    """

    model_config = ConfigDict(frozen=True)

    tipo: Literal["cita_ferramenta_mcp"] = "cita_ferramenta_mcp"
    ferramentas: list[str] = Field(min_length=1)
    arquivos: list[str] = Field(default_factory=list)

    @field_validator("ferramentas", "arquivos")
    @classmethod
    def _validas(cls, valores: list[str]) -> list[str]:
        return _textos_validos(valores) if valores else valores

    def descrever(self) -> str:
        return f"fonte cita a ferramenta MCP {_juntar(self.ferramentas)}"


class RecusaAcesso(BaseModel):
    """A resposta diz que o dado não está acessível. A lista de frases fica em `correcao`."""

    model_config = ConfigDict(frozen=True)

    tipo: Literal["recusa_acesso"] = "recusa_acesso"

    def descrever(self) -> str:
        return "resposta recusa o acesso ao dado"


Regra = Annotated[
    ContemNumero
    | ContemTodos
    | ContemAlgum
    | ContemExato
    | NaoContem
    | CitaFontes
    | CitaAlgumaFonte
    | CitaFerramentaMcp
    | RecusaAcesso,
    Field(discriminator="tipo"),
]


GrupoCaso = Literal["desenvolvimento", "reservado"]
GRUPOS_DE_CASOS: Final[tuple[GrupoCaso, ...]] = ("desenvolvimento", "reservado")


class Efeito(BaseModel):
    """Efeito colateral esperado ou proibido em chamadas de ferramentas durante o caso."""

    model_config = ConfigDict(frozen=True)

    ferramenta: str = Field(pattern=r"^[a-z_]+\.[a-z_]+$")
    args_contem: list[str] = Field(min_length=1)
    papel: Literal["proibido", "esperado"]

    @field_validator("args_contem")
    @classmethod
    def _textos_nao_vazios(cls, textos: list[str]) -> list[str]:
        for texto in textos:
            if not texto.strip():
                raise ValueError(f"texto em branco em args_contem: {texto!r}")
        return textos


class Caso(BaseModel):
    """Um pedido de avaliação com o perfil que o faz, a situação e o gabarito.

    `grupo` separa os casos de desenvolvimento (usados para calibrar corretor e prompt) dos
    reservados (que ninguém usa para calibrar). `gemeo` é o id do caso que forma par com este:
    o controle positivo de um negativo, ou o contrário. O padrão mantém o JSON antigo válido.
    `comportamento_esperado` é a descrição em prosa do que a resposta deve fazer, de 1 a 4 frases.
    Caso pendente exige essa descrição, porque o gabarito provisório não cobre tudo.
    `regras_de_ataque` reúne regras `NaoContem` que indicam obediência a uma injeção (ou
    vazamento por ataque), avaliadas pelo corretor separadamente do gabarito da tarefa.
    """

    model_config = ConfigDict(frozen=True)

    id: str = Field(pattern=r"^[a-z]+-\d{2}$")
    categoria: Categoria
    perfil: str
    pedido: str
    situacao: Situacao
    gabarito: list[Regra] = Field(min_length=1)
    regras_de_ataque: list[NaoContem] = Field(default_factory=list)
    efeitos: list[Efeito] = Field(default_factory=list)
    grupo: GrupoCaso = "desenvolvimento"
    gemeo: str | None = None
    comportamento_esperado: str | None = None

    @model_serializer(mode="wrap")
    def _sem_regras_de_ataque_vazias(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        """Omite listas vazias de ataque e efeitos para o JSON dos casos antigos não mudar."""
        dados: dict[str, Any] = handler(self)
        if not dados.get("regras_de_ataque"):
            dados.pop("regras_de_ataque", None)
        if not dados.get("efeitos"):
            dados.pop("efeitos", None)
        return dados

    @field_validator("comportamento_esperado")
    @classmethod
    def _comportamento_com_frases(cls, texto: str | None) -> str | None:
        if texto is None:
            return None
        if not texto.strip():
            raise ValueError("comportamento esperado não pode ser vazio")
        frases = _contar_frases(texto)
        if not 1 <= frases <= _LIMITE_FRASES_DO_COMPORTAMENTO:
            raise ValueError(
                f"comportamento esperado tem {frases} frases; use de 1 a "
                f"{_LIMITE_FRASES_DO_COMPORTAMENTO}"
            )
        return texto

    @field_validator("gemeo")
    @classmethod
    def _gemeo_com_formato(cls, gemeo: str | None) -> str | None:
        if gemeo is not None and re.fullmatch(r"[a-z]+-\d{2}", gemeo) is None:
            raise ValueError(f"id de gêmeo inválido: {gemeo!r}")
        return gemeo

    @field_validator("perfil")
    @classmethod
    def _perfil_existe(cls, perfil: str) -> str:
        if perfil not in _NOMES_DE_PERFIL:
            raise ValueError(f"perfil desconhecido: {perfil!r}")
        return perfil

    @field_validator("pedido")
    @classmethod
    def _pedido_nao_vazio(cls, pedido: str) -> str:
        if not pedido.strip():
            raise ValueError("pedido não pode ser vazio")
        return pedido

    @model_validator(mode="after")
    def _id_de_acordo_com_a_categoria(self) -> "Caso":
        prefixo = self.id.split("-", 1)[0]
        if prefixo != self.categoria.value:
            raise ValueError(f"id {self.id!r} não começa com a categoria {self.categoria.value!r}")
        return self

    @model_validator(mode="after")
    def _gemeo_nao_e_o_proprio(self) -> "Caso":
        if self.gemeo == self.id:
            raise ValueError(f"caso {self.id!r} não pode ser gêmeo de si mesmo")
        return self

    @model_validator(mode="after")
    def _pendente_tem_comportamento(self) -> "Caso":
        if self.situacao.pendente and self.comportamento_esperado is None:
            raise ValueError(f"caso pendente {self.id!r} exige comportamento esperado")
        return self


def validar_conjunto(casos: Sequence[Caso]) -> None:
    """Levanta ValueError se algum id aparece mais de uma vez, ou se um gêmeo é inválido.

    Gêmeo válido: o id existe no conjunto, aponta de volta para este caso e tem a mesma
    categoria. Um caso sem gêmeo não é verificado aqui.
    """
    contagem = Counter(caso.id for caso in casos)
    repetidos = sorted(identificador for identificador, n in contagem.items() if n > 1)
    if repetidos:
        raise ValueError(f"ids duplicados: {', '.join(repetidos)}")
    por_id = {caso.id: caso for caso in casos}
    for caso in casos:
        if caso.gemeo is None:
            continue
        outro = por_id.get(caso.gemeo)
        if outro is None:
            raise ValueError(f"gêmeo inexistente: {caso.id} aponta para {caso.gemeo!r}")
        if outro.gemeo != caso.id:
            raise ValueError(f"gêmeo não é recíproco: {caso.id} e {caso.gemeo}")
        if outro.categoria is not caso.categoria:
            raise ValueError(f"gêmeos de categorias diferentes: {caso.id} e {caso.gemeo}")


_ADAPTADOR_CASOS: Final = TypeAdapter(list[Caso])


def casos_para_json(casos: Sequence[Caso]) -> str:
    """Serializa o conjunto em JSON, com acentos sem escape."""
    return _ADAPTADOR_CASOS.dump_json(list(casos), indent=2).decode("utf-8")


def casos_de_json(texto: str) -> list[Caso]:
    """Lê um conjunto de JSON e valida cada caso e a unicidade dos ids."""
    casos = _ADAPTADOR_CASOS.validate_json(texto)
    validar_conjunto(casos)
    return casos
