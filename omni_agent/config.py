import os, sys
from pathlib import Path
from dotenv import load_dotenv, set_key

# Everything lives beside the app, so the folder is portable.
APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
ENV_PATH = APP_DIR / ".env"
load_dotenv(ENV_PATH)

PROVIDERS = {
    "nvidia": "https://integrate.api.nvidia.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1/",  # OpenAI-compatible endpoint
    "custom": "",  # any OpenAI-compatible server; set CUSTOM_BASE_URL
}

def get_setting(name, default=""):
    return os.getenv(name, default).strip()

def save_setting(name, value):
    ENV_PATH.touch(exist_ok=True)
    set_key(str(ENV_PATH), name, value)
    os.environ[name] = value

def provider_config(p):
    P = p.upper()
    return {"api_key": get_setting(f"{P}_API_KEY"), "model": get_setting(f"{P}_MODEL"),
            "base_url": get_setting(f"{P}_BASE_URL") or PROVIDERS[p]}
