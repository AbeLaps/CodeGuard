import os

import litellm

from codeguard.config import provedor

litellm.drop_params = True
litellm.suppress_debug_info = True


def chamar(cfg, mensagens, mock_response=None):
    p = provedor(cfg)
    extra = {"mock_response": mock_response} if mock_response is not None else {}
    r = litellm.completion(
        model=p["modelo"],
        api_key=os.getenv(p["api_key_env"]) if p["api_key_env"] else None,
        api_base=p["api_base"],
        messages=mensagens,
        temperature=cfg["llm"]["temperatura"],
        max_tokens=cfg["llm"]["max_tokens"],
        timeout=cfg["llm"]["timeout_s"],
        num_retries=cfg["llm"]["tentativas"],
        # o padrão (constant_retry) não espera entre tentativas e não adianta contra limite de taxa
        retry_strategy="exponential_backoff_retry",
        response_format={"type": "json_object"},
        **extra,
    )
    uso = {"tokens_entrada": r.usage.prompt_tokens, "tokens_saida": r.usage.completion_tokens,
           "custo": custo(r)}
    return r.choices[0].message.content or "", uso


def custo(r):
    try:
        return litellm.completion_cost(completion_response=r) or 0.0
    except Exception:
        return 0.0


def tokens(cfg, mensagens):
    return litellm.token_counter(model=provedor(cfg)["modelo"], messages=mensagens)


def limite(cfg):
    try:
        return litellm.get_model_info(provedor(cfg)["modelo"]).get("max_input_tokens")
    except Exception:
        return None
