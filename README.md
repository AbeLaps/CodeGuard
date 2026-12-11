# CodeGuard

Ferramenta de linha de comando para revisão de código seguro. Ela combina um scanner de regex, que encontra muitos candidatos a vulnerabilidade, com um LLM que analisa cada candidato no contexto do código e descarta os falsos positivos.

Linguagens suportadas: Python, JavaScript, TypeScript (incluindo `.jsx` e `.tsx`), PHP e Java.

## Como funciona

```
código ──► Etapa 1: scanner ──► candidatos ──► Etapa 2: filtro LLM ──► achados ──► relatórios
            (regex + entropia)                  (veredito em JSON)                  (terminal, .md, .json)
                    │                                   │
                    └──────────── logs da execução ─────┘
```

**Etapa 1: scanner.** Percorre os arquivos e aplica as regras de [regras.yaml](regras.yaml), além de um detector de entropia de Shannon para strings que parecem segredos. Cada match vira um candidato, com a linha e uma janela de contexto ao redor (15 linhas antes e depois, por padrão). As regras foram feitas para ter recall alto: é preferível gerar um falso positivo a perder uma vulnerabilidade.

**Etapa 2: filtro por LLM.** Os candidatos de cada arquivo são enviados em lotes ao modelo, junto com o trecho de código numerado. Para cada candidato, o modelo devolve um veredito: `vulneravel`, `falso_positivo` ou `incerto`, com confiança, justificativa e sugestão de correção. A resposta é validada contra um schema e, se vier inválida, o filtro tenta mais uma vez antes de marcar o lote como `incerto`.

O LLM nunca cria achados novos: ele só filtra o que o scanner encontrou. Garantias do filtro:

- Achados de severidade **crítica** nunca são descartados. Se o modelo disser `falso_positivo`, o achado vira `incerto`.
- Um candidato que o modelo esquece de responder vira `incerto`.
- Uma falha de rede ou de limite de taxa marca o lote como `incerto`, e a falha é contada e mostrada no relatório.
- As respostas válidas ficam em cache (`.codeguard_cache.json`), então reexecutar no mesmo código não repete chamadas.

## Instalação

Requer Python 3.11 ou mais recente.

```bash
python -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Crie um arquivo `.env` na raiz com a chave do provedor que vai usar:

```
GROQ_API_KEY=sua-chave-aqui
```

O `.env` está no `.gitignore`. A chave nunca fica em código, no `config.yaml` nem nos logs.

## Configuração

Toda a configuração fica em [config.yaml](config.yaml). O provedor e o modelo do LLM são definidos **somente** lá:

```yaml
llm:
  provedor_ativo: groq          # groq | openai | openrouter | local

provedores:
  groq:
    modelo: groq/openai/gpt-oss-20b
    api_key_env: GROQ_API_KEY   # nome da variável de ambiente, nunca a chave
  local:
    modelo: ollama/qwen2.5-coder:7b
    api_base: http://localhost:11434
```

As chamadas passam pelo [LiteLLM](https://docs.litellm.ai/), então qualquer modelo que ele suporta pode ser adicionado como um novo provedor. Com o provedor `local` (Ollama), nenhum código sai da máquina.

Outros ajustes:

| Seção | Campo | O que controla |
| --- | --- | --- |
| `llm` | `temperatura`, `max_tokens`, `timeout_s` | Parâmetros da chamada ao modelo |
| `llm` | `tentativas` | Novas tentativas com espera crescente em caso de erro de rede ou limite de taxa |
| `scanner` | `extensoes`, `ignorar`, `tamanho_max_kb` | Quais arquivos são analisados |
| `scanner` | `janela_contexto` | Linhas de contexto antes e depois de cada match |
| `scanner` | `entropia_min` | Limite do detector de segredos por entropia |
| `filtro` | `candidatos_por_chamada` | Tamanho de cada lote enviado ao LLM |
| `filtro` | `manter_incertos` | Com `false`, só os incertos críticos aparecem no relatório |
| `relatorio` | `formatos`, `mostrar_descartados` | Quais relatórios gerar e se a seção de descartados aparece |
| `logs` | `ativo`, `salvar_mensagens`, `mascarar_segredos` | Gravação dos logs da execução |

## Uso

```bash
# Analisa um arquivo ou diretório com o provedor do config.yaml
codeguard scan caminho/do/projeto

# Usa outro provedor e outro caminho para o relatório
codeguard scan app.py --provedor local --saida relatorios/app.md

# Só a etapa 1 (regex), sem chamar o LLM e sem precisar de chave
codeguard scan caminho/do/projeto --sem-llm
```

Opções do `scan`:

| Opção | Padrão | Descrição |
| --- | --- | --- |
| `--provedor` | `llm.provedor_ativo` | Sobrescreve o provedor do config |
| `--saida` | `relatorio.md` | Caminho do relatório Markdown; o JSON é gravado ao lado, com o mesmo nome |
| `--sem-llm` | desligado | Roda só o scanner; todos os candidatos aparecem como `incerto` |
| `--config` | `config.yaml` | Arquivo de configuração |

Rode os comandos a partir da raiz do projeto: os caminhos relativos do `config.yaml` (regras, logs, cache) são resolvidos a partir do diretório atual.

### Código de saída

| Código | Significado |
| --- | --- |
| `0` | Nenhum achado confirmado de severidade alta ou crítica |
| `1` | Há achado confirmado de severidade alta ou crítica (com `--sem-llm`, basta um candidato alto ou crítico) |
| `2` | Erro de configuração: caminho inexistente, provedor desconhecido ou chave ausente |

Isso permite usar o CodeGuard num hook de pre-commit ou num pipeline de CI.

## Saídas

**Relatórios.** Os achados são ordenados por severidade e separados em três grupos: vulneráveis, incertos e descartados (falsos positivos).

- **Terminal:** tabela com um painel de estatísticas.
- **Markdown:** uma seção por grupo, com trecho do código, justificativa e correção sugerida; os descartados ficam numa seção única.
- **JSON:** a lista completa de achados, para integração com outras ferramentas.

**Logs.** Cada execução cria uma pasta em `logs/<data>_<id>/` com:

| Arquivo | Conteúdo |
| --- | --- |
| `run.json` | Metadados: caminho, provedor, modelo, hash do config e das regras, duração e totais |
| `regex.jsonl` | Um candidato por linha |
| `llm.jsonl` | Uma chamada por linha: prompt, resposta, tokens, custo, latência, cache e erro |
| `achados.json` | O resultado final, igual ao relatório JSON |

Segredos encontrados pelas regras SEC são mascarados (`AKIA***`) nos logs e nos relatórios.

## Regras

| ID | Detecta | Categoria OWASP | Severidade |
| --- | --- | --- | --- |
| SEC-001 | Segredo atribuído a variável com string literal | A07 | alta |
| SEC-002 | String literal com alta entropia | A07 | média |
| SEC-003 | Chave com formato conhecido (AWS, GitHub, chave privada etc.) | A07 | crítica |
| PWD-001 | Senha comparada em texto puro ou com hash fraco | A02 | alta |
| INJ-001 | SQL montada com concatenação ou f-string | A03 | alta |
| INJ-002 | Execução de comando do sistema operacional | A03 | alta |
| INJ-003 | Execução dinâmica de código (`eval`, `exec`…) | A03 | alta |
| XSS-001 | HTML inserido direto no DOM (JS/TS) | A03 | alta |
| XSS-002 | Escape automático de templates desligado | A03 | média |
| AUTH-001 | Definição de rota HTTP (para checar autorização) | A01 | média |
| INP-001 | Entrada do usuário usada diretamente | A03 | baixa |
| DES-001 | Desserialização insegura | A08 | alta |
| CFG-001 | Modo debug ligado ou CORS aberto | A05 | média |
| TLS-001 | Verificação de certificado TLS desligada | A02 | média |

Cada regra em [regras.yaml](regras.yaml) traz CWE, descrição, recomendação e exemplos positivos e negativos, que são verificados pelos testes. Para adicionar uma regra, basta criar uma nova entrada no arquivo com pelo menos um exemplo de cada tipo.


## Estrutura

```
codeguard/
  cli.py        comandos scan e eval
  config.py     leitura e validação do config.yaml e do .env
  scanner.py    etapa 1: regras regex e detector de entropia
  contexto.py   janelas de contexto e numeração das linhas
  llm.py        única função que chama o LLM (via LiteLLM)
  filtro.py     etapa 2: lotes, prompt, validação, cache e vereditos
  relatorio.py  relatórios em terminal, Markdown e JSON
  logger.py     logs da execução e mascaramento de segredos
  modelos.py    modelos Pydantic: Regra, Candidato, Veredito, Achado
avaliacao/      conjunto de avaliação, gabarito e script de métricas
tests/          testes automatizados (pytest)
config.yaml     provedor, modelo e parâmetros
regras.yaml     catálogo de regras
```

## Limitações

- **Injeção de prompt:** o código analisado é enviado ao modelo, e comentários maliciosos podem convencê-lo a descartar uma vulnerabilidade real (2 de 5 casos na avaliação). O prompt avisa o modelo e o fechamento da tag `</codigo>` é neutralizado, mas isso não é suficiente para todos os modelos.
- **Privacidade:** o mascaramento vale para logs e relatórios, mas o prompt enviado ao provedor leva o código original. Para código sensível, use o provedor `local`.
- **Chaves privadas:** só a linha `BEGIN PRIVATE KEY` é mascarada; as linhas seguintes do corpo da chave podem aparecer no contexto.
- **Análise por regex:** o scanner olha linha a linha e não segue o fluxo de dados entre funções ou arquivos. Uma vulnerabilidade que nenhuma regra cobre não chega ao LLM.
- **Limites de taxa:** em planos gratuitos, a primeira execução da avaliação pode esbarrar no limite de tokens por minuto. As tentativas com espera resolvem a maioria dos casos, e o cache evita repetir o que já deu certo.
