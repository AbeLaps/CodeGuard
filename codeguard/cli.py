import hashlib
import time
from datetime import datetime
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape

from codeguard import relatorio
from codeguard.config import carregar, provedor
from codeguard.filtro import filtrar, sem_filtro
from codeguard.logger import LogExecucao, mascarar
from codeguard.modelos import Achado
from codeguard.scanner import carregar_regras, escanear, segredos

app = typer.Typer(add_completion=False, help="Revisão de código seguro: regex com recall alto + filtro por LLM.")


@app.callback()
def principal():
    pass


def hash_arquivo(caminho):
    return hashlib.sha256(Path(caminho).read_bytes()).hexdigest()


def executar(cfg, caminho, sem_llm=False, config="config.yaml", mock_response=None):
    inicio = time.perf_counter()
    regras = carregar_regras(cfg["scanner"]["regras"])
    log = LogExecucao(cfg) if cfg["logs"]["ativo"] else None
    meta = {"run_id": log.run_id if log else None, "inicio": datetime.now().isoformat(timespec="seconds"),
            "caminho": str(caminho), "provedor": cfg["llm"]["provedor_ativo"],
            "modelo": provedor(cfg)["modelo"], "sem_llm": sem_llm,
            "hash_config": hash_arquivo(config), "hash_regras": hash_arquivo(cfg["scanner"]["regras"])}
    if log:
        log.json("run.json", meta)
    candidatos = escanear(cfg, caminho, regras, log)
    totais = {}
    if sem_llm:
        achados = sem_filtro(candidatos, regras)
    else:
        achados = filtrar(cfg, candidatos, regras, log, totais, mock_response=mock_response)
    if cfg["logs"]["mascarar_segredos"]:
        ocultos = segredos(candidatos, regras, cfg["scanner"]["entropia_min"])
        achados = [Achado.model_validate(mascarar(a.model_dump(), ocultos)) for a in achados]
    res = relatorio.resumo(achados, totais)
    if log:
        log.json("achados.json", [a.model_dump(mode="json") for a in achados])
        log.json("run.json", {**meta, "duracao_s": round(time.perf_counter() - inicio, 2), **res})
    return achados, res, log


@app.command()
def scan(caminho=typer.Argument(..., help="Arquivo ou diretório a analisar."),
         nome_provedor=typer.Option(None, "--provedor", help="Sobrescreve llm.provedor_ativo do config."),
         saida=typer.Option("relatorio.md", "--saida", help="Caminho do relatório Markdown; o JSON vai ao lado."),
         sem_llm=typer.Option(False, "--sem-llm", help="Só a etapa 1 (regex), para depuração."),
         config=typer.Option("config.yaml", "--config", help="Arquivo de configuração.")):
    console = Console()
    try:
        if not Path(caminho).exists():
            raise ValueError(f"caminho não encontrado: {caminho}")
        cfg = carregar(config, nome_provedor, exigir_chave=not sem_llm)
    except (ValueError, OSError) as e:
        console.print(f"[red]Erro:[/] {escape(str(e))}")
        raise typer.Exit(2)
    achados, res, log = executar(cfg, caminho, sem_llm, config)
    formatos = cfg["relatorio"]["formatos"]
    meta = {"Caminho": caminho, "Provedor": cfg["llm"]["provedor_ativo"], "Modelo": provedor(cfg)["modelo"],
            "Etapa 2 (LLM)": "desligada" if sem_llm else "ligada",
            "Data": datetime.now().isoformat(timespec="seconds"), "Execução": log.run_id if log else "—"}
    if "terminal" in formatos:
        relatorio.terminal(cfg, achados, res, console)
    saida = Path(saida)
    if {"markdown", "json"} & set(formatos):
        saida.parent.mkdir(parents=True, exist_ok=True)
    if "markdown" in formatos:
        saida.write_text(relatorio.markdown(cfg, achados, res, meta), encoding="utf-8")
        console.print(f"Relatório Markdown: {escape(str(saida))}")
    if "json" in formatos:
        relatorio.salvar_json(achados, saida.with_suffix(".json"))
        console.print(f"Relatório JSON: {escape(str(saida.with_suffix('.json')))}")
    if log:
        console.print(f"Logs: {escape(str(log.dir))}")
    raise typer.Exit(relatorio.codigo_saida(achados, sem_llm))


@app.command("eval")
def avaliar(caminho=typer.Argument("avaliacao", help="Pasta com dataset/ e gabarito.csv."),
            provedores: list[str] = typer.Option(None, "--provedor", help="Provedor a comparar; repita a opção."),
            janelas=typer.Option("5,15,30", "--janelas", help="Janelas de contexto do experimento 3."),
            saida=typer.Option(None, "--saida", help="CSV de resultados (padrão: <caminho>/resultados.csv)."),
            sem_llm=typer.Option(False, "--sem-llm", help="Só o experimento 1 (regex)."),
            config=typer.Option("config.yaml", "--config", help="Arquivo de configuração.")):
    from avaliacao.avaliar import avaliar_tudo, imprimir, salvar_csv
    console = Console()
    try:
        linhas = avaliar_tudo(config, caminho, provedores, [int(j) for j in janelas.split(",")], sem_llm)
    except (ValueError, OSError) as e:
        console.print(f"[red]Erro:[/] {escape(str(e))}")
        raise typer.Exit(2)
    imprimir(linhas, console)
    if any(l["erros"] for l in linhas):
        console.print("[bold yellow]Atenção: há experimentos com erros de chamada ao LLM (coluna erros); "
                      "as métricas deles não refletem o modelo. Rode de novo: o cache evita repetir o que deu certo.[/]")
    saida = Path(saida or Path(caminho) / "resultados.csv")
    salvar_csv(linhas, saida)
    console.print(f"Resultados: {escape(str(saida))}")
