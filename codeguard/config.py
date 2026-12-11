import os

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError


class Llm(BaseModel):
    provedor_ativo: str
    temperatura: float
    max_tokens: int
    timeout_s: int
    tentativas: int


class Provedor(BaseModel):
    modelo: str
    api_key_env: str | None = None
    api_base: str | None = None


class Scanner(BaseModel):
    regras: str = "regras.yaml"
    extensoes: list[str] = [".py", ".js", ".ts", ".jsx", ".tsx", ".php", ".java"]
    ignorar: list[str] = [".git", "node_modules", "venv", ".venv", "dist", "build", "__pycache__"]
    tamanho_max_kb: int = 500
    janela_contexto: int = 15
    entropia_min: float = 4.0


class Filtro(BaseModel):
    candidatos_por_chamada: int = 20
    manter_incertos: bool = True
    cache: str = ".codeguard_cache.json"


class Relatorio(BaseModel):
    formatos: list[str] = ["terminal", "markdown", "json"]
    mostrar_descartados: bool = True


class Logs(BaseModel):
    ativo: bool = True
    diretorio: str = "logs"
    salvar_mensagens: bool = True
    mascarar_segredos: bool = True


class Config(BaseModel):
    llm: Llm
    provedores: dict[str, Provedor]
    scanner: Scanner = Scanner()
    filtro: Filtro = Filtro()
    relatorio: Relatorio = Relatorio()
    logs: Logs = Logs()


def carregar(caminho="config.yaml", provedor=None, exigir_chave=True):
    load_dotenv()
    with open(caminho, encoding="utf-8") as f:
        dados = yaml.safe_load(f) or {}
    try:
        cfg = Config.model_validate(dados).model_dump()
    except ValidationError as e:
        raise ValueError(f"{caminho} inválido:\n{e}") from None
    if provedor:
        cfg["llm"]["provedor_ativo"] = provedor
    ativo = cfg["llm"]["provedor_ativo"]
    if ativo not in cfg["provedores"]:
        raise ValueError(f"provedor '{ativo}' não existe em 'provedores' de {caminho}; "
                         f"opções: {', '.join(cfg['provedores'])}")
    env = cfg["provedores"][ativo]["api_key_env"]
    if exigir_chave and env and not os.getenv(env):
        raise ValueError(f"variável de ambiente {env} não definida (provedor '{ativo}'); "
                         f"defina-a no .env")
    return cfg


def provedor(cfg):
    return cfg["provedores"][cfg["llm"]["provedor_ativo"]]
