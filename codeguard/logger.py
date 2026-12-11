import json
import uuid
from datetime import datetime
from pathlib import Path


def mascarar(dados, segredos):
    if isinstance(dados, str):
        for s in sorted(segredos, key=len, reverse=True):
            dados = dados.replace(s, s[:4] + "***")
        return dados
    if isinstance(dados, dict):
        return {k: mascarar(v, segredos) for k, v in dados.items()}
    if isinstance(dados, list):
        return [mascarar(v, segredos) for v in dados]
    return dados


class LogExecucao:
    def __init__(self, cfg):
        self.run_id = uuid.uuid4().hex[:6]
        nome = f"{datetime.now():%Y-%m-%dT%H-%M-%S}_{self.run_id}"
        self.dir = Path(cfg["logs"]["diretorio"]) / nome
        self.dir.mkdir(parents=True, exist_ok=True)
        self.mascarar = cfg["logs"]["mascarar_segredos"]
        self.segredos = set()

    def ocultar(self, segredos):
        self.segredos |= set(segredos)

    def limpo(self, dados):
        return mascarar(dados, self.segredos) if self.mascarar else dados

    def linha(self, arquivo, registro):
        with open(self.dir / arquivo, "a", encoding="utf-8") as f:
            f.write(json.dumps(self.limpo({"run_id": self.run_id, **registro}), ensure_ascii=False) + "\n")

    def json(self, arquivo, dados):
        (self.dir / arquivo).write_text(json.dumps(self.limpo(dados), ensure_ascii=False, indent=2),
                                        encoding="utf-8")
