import math
import re
from collections import Counter
from pathlib import Path

import yaml

from codeguard.contexto import anexar, ler
from codeguard.modelos import Candidato, Regra

LINGUAGENS = {".py": "py", ".js": "js", ".jsx": "js", ".ts": "ts", ".tsx": "ts",
              ".php": "php", ".java": "java"}
# casa toda string da linha (curta ou longa) para não juntar o fim de uma com o início da outra
LITERAL = re.compile(r"([\"'])((?:\\.|(?!\1).)*)\1")


def carregar_regras(caminho):
    with open(caminho, encoding="utf-8") as f:
        regras = [Regra.model_validate(r) for r in yaml.safe_load(f)]
    for r in regras:
        if r.detector == "regex" and r.padrao is None:
            raise ValueError(f"regra {r.id} sem 'padrao' em {caminho}")
    return regras


def entropia(s):
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in Counter(s).values()) if n else 0.0


def binario(p):
    with open(p, "rb") as f:
        return b"\0" in f.read(1024)


def arquivos(cfg, caminho):
    sc = cfg["scanner"]
    raiz = Path(caminho)
    if raiz.is_file():
        lista = [raiz]
    else:
        ignorar = set(sc["ignorar"])
        lista = sorted(p for p in raiz.rglob("*")
                       if p.is_file() and not ignorar & set(p.relative_to(raiz).parts[:-1]))
    return [p for p in lista
            if p.suffix in sc["extensoes"]
            and p.stat().st_size <= sc["tamanho_max_kb"] * 1024
            and not binario(p)]


def literais(texto):
    return [m.group(2) for m in LITERAL.finditer(texto)]


def aleatorios(texto, entropia_min):
    return [s for s in literais(texto) if len(s) >= 20 and entropia(s) >= entropia_min]


def casar(regra, texto, linhas, entropia_min):
    if regra.detector == "entropia":
        return [i for i, l in enumerate(linhas, 1) if aleatorios(l, entropia_min)]
    if regra.multilinha:
        return [texto.count("\n", 0, m.start()) + 1 for m in regra.padrao.finditer(texto)]
    return [i for i, l in enumerate(linhas, 1) if regra.padrao.search(l)]


def analisar(texto, arquivo, regras, entropia_min=4.0):
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    linhas = texto.split("\n")
    ling = LINGUAGENS.get(Path(arquivo).suffix)
    pares = sorted({(n, i) for i, r in enumerate(regras) if ling in r.linguagens
                    for n in casar(r, texto, linhas, entropia_min)})
    return [Candidato(id=k, regra_id=regras[i].id, arquivo=arquivo, linha=n,
                      trecho=linhas[n - 1].strip())
            for k, (n, i) in enumerate(pares, 1)]


def segredos(candidatos, regras, entropia_min=4.0):
    por_id = {r.id: r for r in regras}
    achados = set()
    for c in candidatos:
        r = por_id[c.regra_id]
        if not r.segredo:
            continue
        if r.detector == "entropia":
            achados.update(aleatorios(c.trecho, entropia_min))
        else:
            for m in r.padrao.finditer(c.trecho):
                achados.update(literais(m.group(0)) or [m.group(0)])
    # strings muito curtas não são mascaradas: trocá-las em todo o log o deixaria ilegível
    return {s for s in achados if len(s) > 4}


def escanear(cfg, caminho, regras=None, log=None):
    sc = cfg["scanner"]
    regras = regras or carregar_regras(sc["regras"])
    candidatos = []
    for p in arquivos(cfg, caminho):
        texto = ler(p)
        cands = analisar(texto, p.as_posix(), regras, sc["entropia_min"])
        cands = anexar(texto.split("\n"), cands, regras, sc["janela_contexto"])
        if log:
            log.ocultar(segredos(cands, regras, sc["entropia_min"]))
            for c in cands:
                log.linha("regex.jsonl", {**c.model_dump(exclude={"contexto"}),
                                          "contexto_linhas": len(c.contexto.split("\n")) - c.contexto.count("\n...\n")})
        candidatos += cands
    return candidatos
