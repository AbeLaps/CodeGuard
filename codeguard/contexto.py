from pathlib import Path

CABECALHO = 30


def ler(p):
    texto = Path(p).read_bytes().decode("utf-8", errors="replace")
    return texto.replace("\r\n", "\n").replace("\r", "\n")


def janela(linha, total, tamanho):
    return max(1, linha - tamanho), min(total, linha + tamanho)


def intervalos(candidato, regra, total, tamanho):
    iv = [janela(candidato.linha, total, tamanho)]
    if regra.contexto_extra:
        iv.append((1, min(total, CABECALHO)))
    return iv


def fundir(intervalos):
    res = []
    for a, b in sorted(intervalos):
        if res and a <= res[-1][1] + 1:
            res[-1] = (res[-1][0], max(res[-1][1], b))
        else:
            res.append((a, b))
    return res


def numerar(linhas, intervalos):
    largura = len(str(len(linhas)))
    blocos = ["\n".join(f"{n:>{largura}} | {linhas[n - 1]}" for n in range(a, b + 1))
              for a, b in intervalos]
    return "\n...\n".join(blocos)


def contexto(linhas, candidatos, regras, tamanho):
    por_id = {r.id: r for r in regras}
    iv = [i for c in candidatos for i in intervalos(c, por_id[c.regra_id], len(linhas), tamanho)]
    return numerar(linhas, fundir(iv))


def anexar(linhas, candidatos, regras, tamanho):
    return [c.model_copy(update={"contexto": contexto(linhas, [c], regras, tamanho)})
            for c in candidatos]


def contexto_do_arquivo(cfg, arquivo, candidatos, regras):
    linhas = ler(arquivo).split("\n")
    return contexto(linhas, candidatos, regras, cfg["scanner"]["janela_contexto"])
