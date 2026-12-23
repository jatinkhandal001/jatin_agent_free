from openai import OpenAI
from .config import get_setting, provider_config

# Providers that have always been called with a low temperature. Others use their own default.
LOW_TEMPERATURE = {"nvidia", "groq", "openrouter", "gemini"}


def _number(name, default):
    try:
        return float(get_setting(name) or default)
    except ValueError:
        return default


def options(provider):
    value = _number("TEMPERATURE", 0.2 if provider in LOW_TEMPERATURE else None)
    return {} if value is None else {"temperature": value}

class ProviderError(RuntimeError):
    pass

class LLMRouter:
    def stream(self, provider, messages, model="", cancel=None):
        cfg = provider_config(provider)
        model = model or cfg["model"]
        if not cfg["api_key"] or not model or not cfg["base_url"]:
            need = "API key, model and base URL" if provider == "custom" else "API key and model"
            raise ProviderError(f"Set the {need} for {provider} in Settings.")
        try:
            client = OpenAI(
                api_key=cfg["api_key"],
                base_url=cfg["base_url"],
                timeout=max(5.0, _number("REQUEST_TIMEOUT", 60.0)),
                max_retries=0,
            )
            response = client.chat.completions.create(
                model=model, messages=messages, stream=True, **options(provider)
            )
            try:
                for chunk in response:
                    if cancel is not None and cancel.is_set():
                        return
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
            finally:
                response.close()
        except Exception as exc:
            raise ProviderError(f"{provider} request failed: {exc}") from exc
