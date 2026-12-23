import requests

def exa_search(query: str, api_key: str, num_results: int = 5) -> dict:
    if not api_key:
        raise ValueError("EXA_API_KEY is not configured.")
    response = requests.post(
        "https://api.exa.ai/search",
        headers={"x-api-key": api_key, "Content-Type": "application/json"},
        json={"query": query, "numResults": num_results, "contents": {"text": True}},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()

def tavily_search(query: str, api_key: str, max_results: int = 5) -> dict:
    if not api_key:
        raise ValueError("TAVILY_API_KEY is not configured.")
    response = requests.post(
        "https://api.tavily.com/search",
        json={"api_key": api_key, "query": query, "max_results": max_results},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()
