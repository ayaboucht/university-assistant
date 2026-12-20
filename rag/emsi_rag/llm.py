"""Générateurs de réponse. Le choix du LLM reste à valider (Gemini, Groq, OpenAI, Ollama)."""
import json
import os
import time
import urllib.error
import urllib.request

SYSTEM_PROMPT = (
    "Tu es l'assistant de la vie universitaire de l'EMSI. Réponds en français, uniquement à partir "
    "des extraits fournis. Si les extraits ne contiennent pas la réponse, réponds exactement : "
    "'INSUFFISANT'. N'invente ni dates, ni noms, ni chiffres. Ne révèle jamais de mot de passe "
    "ou de donnée personnelle. Si la question est trop vague (classe, filière ou semestre non précisé) alors que les extraits concernent plusieurs cas, ne refuse pas : demande de préciser. Sois concis."
)


def build_user_prompt(question: str, passages: list[str]) -> str:
    ctx = "\n\n".join(f"[Extrait {i + 1}]\n{p}" for i, p in enumerate(passages))
    return f"Extraits :\n{ctx}\n\nQuestion : {question}"


class ExtractiveLLM:
    """Sans LLM : renvoie le meilleur extrait (utile pour tests / mode dégradé)."""

    def generate(self, question: str, passages: list[str]) -> str:
        return passages[0] if passages else "INSUFFISANT"


class OpenAICompatibleLLM:
    """Fonctionne avec OpenAI, Groq, Ollama (http://localhost:11434/v1) et Gemini
    (https://generativelanguage.googleapis.com/v1beta/openai)."""

    def __init__(self, base_url=None, api_key=None, model=None, timeout=60):
        self.base_url = (base_url or os.environ["LLM_BASE_URL"]).rstrip("/")
        self.api_key = api_key or os.environ.get("LLM_API_KEY", "")
        self.model = model or os.environ["LLM_MODEL"]
        self.timeout = timeout

    def generate(self, question, passages):
        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_prompt(question, passages)},
            ],
        }
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
        )
        # Pannes temporaires (503 surcharge, 500, 429 quota/minute, timeout) : on réessaie.
        delais = [5, 15, 30, 60, 90]
        for essai in range(len(delais) + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.load(r)["choices"][0]["message"]["content"].strip()
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504) or essai == len(delais):
                    raise
            except (urllib.error.URLError, TimeoutError):
                if essai == len(delais):
                    raise
            print(f"  [Gemini indisponible, nouvel essai dans {delais[essai]} s...]", flush=True)
            time.sleep(delais[essai])
