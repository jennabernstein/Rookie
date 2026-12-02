"""Check that the Gemini API key works, and which Flash models respond right now.

    python scripts/check_gemini.py

Reads the key from .streamlit/secrets.toml (git-ignored). Never prints the key.
"""

from pathlib import Path
import sys
import tomllib

from google import genai
from google.genai import errors

secrets_path = Path(__file__).parent.parent / ".streamlit" / "secrets.toml"
key = tomllib.loads(secrets_path.read_text()).get("GEMINI_API_KEY", "")
if not key or key == "paste-your-key-here":
    sys.exit("No key yet: paste it into .streamlit/secrets.toml first.")

client = genai.Client(api_key=key)

# Text models only: skip image/omni/preview variants.
available = {
    m.name.removeprefix("models/")
    for m in client.models.list()
    if "flash" in m.name and "generateContent" in (m.supported_actions or [])
    and not any(tag in m.name for tag in ("image", "omni", "preview", "exp"))
}
print("Text Flash models available to this key:", ", ".join(sorted(available)))

QUESTION = "In one sentence, what is a fantasy basketball 'waiver wire'?"
print("\nTesting each model (newest first):")
for model in sorted(available, reverse=True):
    try:
        reply = client.models.generate_content(model=model, contents=QUESTION)
        print(f"  OK    {model}: {reply.text.strip()[:90]}")
    except errors.APIError as e:
        print(f"  FAIL  {model}: {e.code} {e.status}")
