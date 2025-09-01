from typing import Dict, List
import logging

logger = logging.getLogger(__name__)

class PromptManager:
    def __init__(self):
        self.prompts = {
            "test_case": """
            Generate comprehensive test cases for the following user story:
            {user_story}
            
            Include test cases covering:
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
            
            Format each test case with:
            - Name
            - Description
            - Priority (P0/P1/P2)
            - Category
            - Prerequisites
            - Steps
            - Expected Results
            - Test Data
            
            Generate at least 8-10 diverse test cases.
            """,
            
            "explanation": """
            Explain in detail, with examples where appropriate:
            {query}
            
            Include:
            1. Key concepts
            2. Best practices
            3. Common pitfalls to avoid
            4. Examples if relevant
            """,
            
            "example": """
            Provide practical examples for:
            {query}
            
            Include:
            1. Simple examples
            2. Complex scenarios
            3. Edge cases
            4. Best practices
            """
        }

    def get_prompt(self, message: str) -> str:
        """Get appropriate prompt based on message content"""
        try:
            # Detect message type
            if self._is_user_story(message):
                return self.prompts["test_case"].format(user_story=message)
            elif "how" in message.lower() or "what" in message.lower():
                return self.prompts["explanation"].format(query=message)
            elif "example" in message.lower():
                return self.prompts["example"].format(query=message)
            else:
                return message
                
        except Exception as e:
            logger.error(f"Error getting prompt: {str(e)}")
            return message

    def _is_user_story(self, message: str) -> bool:
        """Detect if message contains a user story"""
        keywords = ["as a", "i want to", "so that"]
        return any(keyword in message.lower() for keyword in keywords)

    def add_prompt(self, name: str, template: str):
        """Add a new prompt template"""
        self.prompts[name] = template

    def get_prompt_template(self, name: str) -> str:
        """Get a prompt template by name"""
        return self.prompts.get(name, "")

    def format_prompt(self, name: str, **kwargs) -> str:
        """Format a prompt template with given parameters"""
        try:
            template = self.prompts.get(name)
            if template:
                return template.format(**kwargs)
            return ""
        except Exception as e:
            logger.error(f"Error formatting prompt: {str(e)}")
            return "" 