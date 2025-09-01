import logging
from typing import Dict, List
from .prompt_manager import PromptManager
from .test_generator import TestGenerator

logger = logging.getLogger(__name__)

class ChatAgent:
    def __init__(self, config: Dict):
        self.config = config
        self.prompt_manager = PromptManager()
        self.test_generator = TestGenerator(config)
        self.conversation_history = []

    def process_message(self, message: str) -> str:
        """Process user message and generate response"""
        try:
            # Add user message to history
            self.conversation_history.append({"role": "user", "content": message})
            
            # Generate test cases if user story detected
            if self._is_user_story(message):
                response = self.test_generator.generate_test_cases(message)
            else:
                # Get appropriate prompt based on message
                prompt = self.prompt_manager.get_prompt(message)
                response = self._generate_response(prompt)
            
            # Add response to history
            self.conversation_history.append({"role": "assistant", "content": response})
            
            return response
            
        except Exception as e:
            logger.error(f"Error processing message: {str(e)}")
            return "I apologize, but I encountered an error processing your request. Please try again."

    def _is_user_story(self, message: str) -> bool:
        """Detect if message contains a user story"""
        keywords = ["as a", "i want to", "so that"]
        return any(keyword in message.lower() for keyword in keywords)

    def _generate_response(self, prompt: str) -> str:
        """Generate response using the configured model"""
        try:
            messages = [
                {"role": "system", "content": self.config["chat"]["system_prompt"]},
                *self.conversation_history,
                {"role": "user", "content": prompt}
            ]
            
            response = self.test_generator.client.chat.create(
                model=self.config["chat"]["model"],
                messages=messages,
                temperature=self.config["chat"]["temperature"],
                max_tokens=self.config["chat"]["max_tokens"]
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            logger.error(f"Error generating response: {str(e)}")
            raise 