import os
import google.generativeai as genai

class LLMGateway:
    def __init__(self, profile: str = "gemini"):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not set")

        genai.configure(api_key=api_key)

        # Use fast + cheap model for this use case
        self.model = genai.GenerativeModel("gemini-2.5-flash")

    def chat(self, messages: list[dict]) -> str:
        # Convert OpenAI-style messages → Gemini prompt
        system = ""
        user_parts = []

        for m in messages:
            if m["role"] == "system":
                system = m["content"]
            else:
                user_parts.append(m["content"])

        prompt = system + "\n\n" + "\n\n".join(user_parts)

        response = self.model.generate_content(
            prompt,
            generation_config={
                "temperature": 0.2,   # deterministic summaries
                "max_output_tokens": 500,
            }
        )

        return response.text.strip()