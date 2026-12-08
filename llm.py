# llm.py
# Groq (a free LLM service) writes the explanation from the 2 retrieved passages.
# With a key  -> live Groq answer.
# Without a key, or if the call fails -> offline mode: we build the answer from the passages ourselves.
#
# Get a free key at console.groq.com and put it in a file named .env (next to app.py):
#   GROQ_API_KEY=your-key-here
# or set it in the terminal:  export GROQ_API_KEY=your-key-here
import os
import ssl
import json
import time
import urllib.request
import urllib.error

# read the key from the .env file if it exists (optional)
if os.path.exists(".env"):
    for line in open(".env"):
        line = line.strip()
        if "=" in line and not line.startswith("#"):
            name, value = line.split("=", 1)
            os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))

# Some Macs can't verify the certificate. certifi fixes that (python3 -m pip install certifi).
try:
    import certifi
    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CONTEXT = ssl.create_default_context()

# the action that goes with each state
ACTION = {
    "OPTIMAL": "No irrigation is needed; keep monitoring.",
    "NEEDS_WATER": "Start irrigation for Zone A and recheck in about 30 minutes.",
    "RISK_OF_ROT": "Stop irrigation and have a person inspect the field.",
}

# Model names change. If you get a 404 or "model not found", put the new name in .env,
# for example GROQ_MODEL=...  (list: console.groq.com/docs/models)
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def ask_groq(prompt, key):
    """Call Groq with plain HTTP (no extra package needed). Tries up to 3 times."""
    body = {"model": GROQ_MODEL, "max_tokens": 1000,
            "messages": [{"role": "user", "content": prompt}]}
    headers = {"Content-Type": "application/json",
               "Authorization": "Bearer " + key,
               "User-Agent": "smart-irrigation/1.0"}
    request = urllib.request.Request(GROQ_URL, data=json.dumps(body).encode(), headers=headers)

    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30, context=SSL_CONTEXT) as response:
                data = json.load(response)
            text = (data["choices"][0]["message"].get("content") or "").strip()
            if not text:
                raise ValueError("Groq returned an empty answer")
            return text
        except urllib.error.HTTPError:
            raise                       # Groq answered with an error: retrying won't help
        except (urllib.error.URLError, ConnectionError, ssl.SSLError, TimeoutError) as error:
            if attempt == 2:
                raise
            print("Connection problem, trying again:", error)
            time.sleep(1)


def explain(state, prompt, found):
    """Returns (answer text, mode)."""
    key = os.environ.get("GROQ_API_KEY")

    if key:
        try:
            return ask_groq(prompt, key), "live Groq"
        except urllib.error.HTTPError as error:
            print("Groq call failed:", error.code, error.read().decode()[:300])
        except Exception as error:
            print("Groq call failed:", error)

    # offline mode: action + the summary of each passage with its id
    print("Using offline mode (no working API key).")
    text = ACTION[state]
    for p in found:
        text += f" {p['summary']} [{p['id']}]"
    return text, "offline mode"
