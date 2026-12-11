import re
from typing import Literal

from pydantic import BaseModel, Field


class Exemplos(BaseModel):
    positivo: list[str] = []
    negativo: list[str] = []


class Regra(BaseModel):
    id: str
    nome: str
    categoria: str
    cwe: str
    severidade: Literal["baixa", "média", "alta", "crítica"]
    linguagens: list[str]
    detector: Literal["regex", "entropia"] = "regex"
    padrao: re.Pattern | None = None
    descricao: str
    recomendacao: str
    contexto_extra: bool = False
    segredo: bool = False
    multilinha: bool = False
    exemplos: Exemplos = Exemplos()


class Candidato(BaseModel):
    id: int
    regra_id: str
    arquivo: str
    linha: int
    trecho: str
    contexto: str = ""


class Veredito(BaseModel):
    id: int
    veredito: Literal["vulneravel", "falso_positivo", "incerto"]
    confianca: float = Field(ge=0, le=1)
    justificativa: str = ""
    correcao: str = ""


class RespostaFiltro(BaseModel):
    resultados: list[Veredito]


class Achado(BaseModel):
    candidato: Candidato
    regra: Regra
    veredito: Veredito
