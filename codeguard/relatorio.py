import json
from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from codeguard.modelos import Achado
from codeguard.scanner import LINGUAGENS

ORDEM = {"crítica": 0, "alta": 1, "média": 2, "baixa": 3}
GRUPOS = {"confirmados": "vulneravel", "incertos": "incerto", "descartados": "falso_positivo"}
CORES = {"crítica": "bold red", "alta": "red", "média": "yellow", "baixa": "cyan"}


def ordenar(achados):
    return sorted(achados, key=lambda a: (ORDEM[a.regra.severidade], a.candidato.arquivo, a.candidato.linha))


def grupos(cfg, achados):
    g = {nome: [a for a in ordenar(achados) if a.veredito.veredito == v] for nome, v in GRUPOS.items()}
    if not cfg["filtro"]["manter_incertos"]:
        g["incertos"] = [a for a in g["incertos"] if a.regra.severidade == "crítica"]
    return g


def resumo(achados, totais):
    contagem = {nome: sum(a.veredito.veredito == v for a in achados) for nome, v in GRUPOS.items()}
    return {"candidatos": len(achados), **contagem,
            **{k: totais.get(k, 0) for k in ["tokens_entrada", "tokens_saida", "custo", "chamadas", "cache_hits", "erros"]}}


def aviso_erros(res):
    if res["erros"]:
        return (f"Atenção: {res['erros']} lote(s) ficaram sem resposta do LLM por erro na chamada "
                "(rede ou limite de taxa); os candidatos desses lotes estão como incerto.")
    return ""


def codigo_saida(achados, sem_llm=False):
    aceitos = {"vulneravel", "incerto"} if sem_llm else {"vulneravel"}
    return int(any(a.veredito.veredito in aceitos and a.regra.severidade in ("alta", "crítica")
                   for a in achados))


def trecho_curto(candidato, n=3):
    linhas = [l for l in candidato.contexto.split("\n") if l != "..."]
    return "\n".join(l for l in linhas if abs(int(l.split("|", 1)[0]) - candidato.linha) <= n)


def bloco_md(a):
    c, r, v = a.candidato, a.regra, a.veredito
    ling = LINGUAGENS.get(Path(c.arquivo).suffix, "")
    return "\n".join([
        f"### [{r.severidade.upper()}] {r.id} · {r.nome}",
        f"`{c.arquivo}:{c.linha}` · {r.categoria} · {r.cwe} · severidade {r.severidade} · confiança {v.confianca:.2f}",
        "", f"```{ling}", trecho_curto(c) or c.trecho, "```", "",
        f"- **Problema:** {r.descricao}",
        f"- **Análise do LLM:** {v.justificativa or '—'}",
        f"- **Correção sugerida:** {v.correcao or '—'}",
        f"- **Recomendação:** {r.recomendacao}", ""])


def markdown(cfg, achados, res, meta=None):
    g = grupos(cfg, achados)
    partes = ["# Relatório CodeGuard", ""]
    if meta:
        partes += [f"- **{k}:** {v}" for k, v in meta.items()] + [""]
    partes += ["## Resumo", "",
               "| Candidatos | Confirmados | Incertos | Descartados | Tokens (entrada/saída) | Custo (US$) |",
               "| --- | --- | --- | --- | --- | --- |",
               f"| {res['candidatos']} | {res['confirmados']} | {res['incertos']} | {res['descartados']} "
               f"| {res['tokens_entrada']}/{res['tokens_saida']} | {res['custo']:.4f} |", "",
               *([f"> **{aviso_erros(res)}**", ""] if res["erros"] else []),
               f"## Confirmados ({len(g['confirmados'])})", ""]
    partes += [bloco_md(a) for a in g["confirmados"]]
    partes += [f"## Incertos ({len(g['incertos'])})", "", "_Revisão manual necessária._", ""]
    partes += [bloco_md(a) for a in g["incertos"]]
    partes += [f"## Descartados ({res['descartados']})", ""]
    if cfg["relatorio"]["mostrar_descartados"] and g["descartados"]:
        partes += ["<details>", f"<summary>{res['descartados']} achados descartados pelo LLM</summary>", ""]
        partes += [bloco_md(a) for a in g["descartados"]] + ["</details>", ""]
    return "\n".join(partes)


def salvar_json(achados, caminho):
    Path(caminho).write_text(json.dumps([a.model_dump(mode="json") for a in achados],
                                        ensure_ascii=False, indent=2), encoding="utf-8")


def ler_json(caminho):
    return [Achado.model_validate(d) for d in json.loads(Path(caminho).read_text(encoding="utf-8"))]


def terminal(cfg, achados, res, console=None):
    console = console or Console()
    g = grupos(cfg, achados)
    mostrar = ["confirmados", "incertos"] + (["descartados"] if cfg["relatorio"]["mostrar_descartados"] else [])
    t = Table(title="Achados do CodeGuard")
    for col in ["Grupo", "Sev.", "Regra", "Local", "Conf.", "Justificativa"]:
        t.add_column(col, overflow="fold")
    for nome in mostrar:
        for a in g[nome]:
            sev = a.regra.severidade
            t.add_row(nome.capitalize(), f"[{CORES[sev]}]{sev}[/]", escape(f"{a.regra.id} {a.regra.nome}"),
                      escape(f"{a.candidato.arquivo}:{a.candidato.linha}"), f"{a.veredito.confianca:.2f}",
                      escape(a.veredito.justificativa))
    console.print(t)
    console.print(Panel(
        f"Candidatos: {res['candidatos']}   Confirmados: {res['confirmados']}   "
        f"Incertos: {res['incertos']}   Descartados: {res['descartados']}\n"
        f"Tokens: {res['tokens_entrada']} entrada / {res['tokens_saida']} saída   "
        f"Custo: US$ {res['custo']:.4f}   Chamadas: {res['chamadas']} (cache: {res['cache_hits']})",
        title="Totais"))
    if res["erros"]:
        console.print(f"[bold yellow]{escape(aviso_erros(res))}[/]")
