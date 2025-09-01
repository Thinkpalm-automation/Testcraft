import json
from typing import Dict, List
from ai_client import OpenSourceAIClient
import logging

logger = logging.getLogger(__name__)

class TestGenerator:
    def __init__(self, config: Dict):
        self.config = config
        self.client = self._initialize_client()

    def _initialize_client(self) -> OpenSourceAIClient:
        """Initialize AI client with configuration"""
        try:
            return OpenSourceAIClient(
                username=self.config["auth"]["username"],
                password=self.config["auth"]["password"],
                model_name=self.config["chat"]["model"]
            )
        except Exception as e:
            logger.error(f"Error initializing client: {str(e)}")
            raise

    def generate_test_cases(self, user_story: str) -> str:
        """Generate test cases from user story"""
        prompt = self._create_test_case_prompt(user_story)
        
        try:
            response = self.client.chat.create(
                model=self.config["chat"]["model"],
                messages=[{"role": "user", "content": prompt}],
                temperature=self.config["chat"]["temperature"],
                max_tokens=self.config["chat"]["max_tokens"]
            )
            
            return self._format_test_cases(response.choices[0].message.content)
            
        except Exception as e:
            logger.error(f"Error generating test cases: {str(e)}")
            raise

    def _create_test_case_prompt(self, user_story: str) -> str:
        """Create prompt for test case generation"""
        return f"""
        Generate comprehensive test cases for the following user story:

        {user_story}

        Generate diverse test cases covering:
        1. Happy path flows
        2. Negative scenarios
        3. Edge cases
        4. Boundary conditions
        5. Error handling
        6. Different user roles/permissions
        7. Data variations
        8. Integration points
        9. Performance considerations
        10. Security aspects

        Generate at least 8-10 test cases covering different aspects.
        """

    def _format_test_cases(self, content: str) -> str:
        """Format test cases for chat display"""
        try:
            test_cases = json.loads(content)["test_cases"]
            formatted = "Here are the generated test cases:\n\n"
            
            for i, tc in enumerate(test_cases, 1):
                formatted += f"**Test Case {i}: {tc['name']}**\n"
                formatted += f"- Description: {tc['description']}\n"
                formatted += f"- Priority: {tc['priority']}\n"
                formatted += f"- Category: {tc['category']}\n"
                formatted += "- Steps:\n"
                for step in tc['steps']:
                    formatted += f"  * {step}\n"
                formatted += "\n"
                
            return formatted
            
        except Exception as e:
            logger.error(f"Error formatting test cases: {str(e)}")
            return content 