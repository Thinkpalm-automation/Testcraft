import requests
import json
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)

class OllamaClient:
    def __init__(self, base_url: str = "https://api.ollama.ai/v1", api_key: str = None):
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        self.chat = self.Chat(self)
    
    def _make_request(self, endpoint: str, method: str = "GET", data: Dict = None) -> Dict:
        """Make a request to the Ollama API"""
        url = f"{self.base_url}/{endpoint}"
        headers = {
            'Content-Type': 'application/json'
        }
        if self.api_key:
            headers['Authorization'] = f'Bearer {self.api_key}'
        
        try:
            if method == "GET":
                response = requests.get(url, headers=headers)
            else:
                response = requests.post(url, json=data, headers=headers)
            
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Ollama API request failed: {str(e)}")
            raise
    
    class Chat:
        def __init__(self, client):
            self._client = client
        
        def create(self, model: str, messages: List[Dict], **kwargs) -> Dict:
            """Create a chat completion using Ollama"""
            # Convert OpenAI-style messages to Ollama format
            prompt = ""
            for msg in messages:
                role = msg["role"]
                content = msg["content"]
                if role == "system":
                    prompt += f"System: {content}\n"
                elif role == "user":
                    prompt += f"Human: {content}\n"
                elif role == "assistant":
                    prompt += f"Assistant: {content}\n"
            
            data = {
                "model": model,
                "prompt": prompt.strip(),
                "stream": False,
                "temperature": kwargs.get("temperature", 0.7),
            }
            
            try:
                response = self._client._make_request("generate", "POST", data)
                
                # Convert Ollama response to OpenAI-like format
                return {
                    "choices": [{
                        "message": {
                            "role": "assistant",
                            "content": response.get("response", "")
                        }
                    }]
                }
            except Exception as e:
                logger.error(f"Failed to create chat completion: {str(e)}")
                raise
    
    def list_models(self) -> List[str]:
        """List available models"""
        try:
            response = self._make_request("tags")
            return [model["name"] for model in response.get("models", [])]
        except Exception as e:
            logger.error(f"Failed to list models: {str(e)}")
            return []
    
    def pull_model(self, model_name: str) -> bool:
        """Pull a model from Ollama"""
        try:
            self._make_request("pull", "POST", {"name": model_name})
            return True
        except Exception as e:
            logger.error(f"Failed to pull model {model_name}: {str(e)}")
            return False 