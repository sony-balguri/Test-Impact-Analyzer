import os
from dotenv import load_dotenv
from groq import Groq
from groq import RateLimitError

load_dotenv()


class GrokClient:
    """Same client pattern as QI-Copilot, extended with JSON mode + configurable prompt size."""

    def __init__(self):
        self.api_key = os.getenv("GROK_API_KEY")
        self.model = os.getenv("MODEL_NAME", "llama-3.3-70b-versatile")
        self.fallback_model = os.getenv("FALLBACK_MODEL", "llama-3.1-8b-instant")
        self.temperature = float(os.getenv("TEMPERATURE", 0.2))
        self.max_tokens = int(os.getenv("MAX_TOKENS", 3000))
        self.max_prompt_chars = int(os.getenv("MAX_PROMPT_CHARS", 14000))

        if not self.api_key:
            raise ValueError("GROK_API_KEY not found in environment variables.")

        self.client = Groq(api_key=self.api_key)

    def _call(self, model: str, prompt: str, system: str, json_mode: bool, max_tokens: int) -> str:
        kwargs = dict(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            temperature=self.temperature,
            max_tokens=max_tokens,
        )
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = self.client.chat.completions.create(**kwargs)
        return response.choices[0].message.content

    def generate_response(self, prompt: str, system: str = "You are a senior QA engineer.",
                          json_mode: bool = False) -> str:
        prompt = prompt[: self.max_prompt_chars]
        try:
            return self._call(self.model, prompt, system, json_mode, self.max_tokens)
        except RateLimitError:
            print("Rate limit reached. Switching to fallback model...")
            return self._call(self.fallback_model, prompt, system, json_mode, 2000)
        except Exception as e:
            print("Error occurred:", str(e))
            return f"Error generating response: {str(e)}"
