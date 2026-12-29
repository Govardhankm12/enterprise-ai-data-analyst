from app.ai.provider import LLMProvider


class MockProvider(LLMProvider):

    def generate(self, prompt: str) -> str:
        return "Mock AI response"
