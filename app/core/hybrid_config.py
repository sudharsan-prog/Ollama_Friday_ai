"""Environment-only configuration for FRIDAY local and optional cloud services."""

import os


class HybridAIConfig:
    def __init__(self):
        self.ollama_host = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
        self.ollama_model = os.getenv("OLLAMA_MODEL", "qwen3:8b")
        self.search_provider = os.getenv("SEARCH_PROVIDER", "bing")
        self.search_api_key = os.getenv("SEARCH_API_KEY", "")
        self.cloud_ai_base_url = os.getenv("CLOUD_AI_BASE_URL", "")
        self.cloud_ai_api_key = os.getenv("CLOUD_AI_API_KEY", "")
        self.cloud_image_api_key = os.getenv("CLOUD_IMAGE_API_KEY", "")

    def to_safe_status(self):
        return {
            "ollama_host": self.ollama_host,
            "ollama_model": self.ollama_model,
            "search_provider": self.search_provider,
            "search_configured": bool(self.search_api_key),
            "cloud_ai_configured": bool(self.cloud_ai_api_key and self.cloud_ai_base_url),
            "cloud_image_configured": bool(self.cloud_image_api_key),
        }
