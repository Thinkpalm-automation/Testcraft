import os
import json
import logging
import yaml
from typing import Dict, List, Optional
from datetime import datetime
from urllib.parse import urlparse
import httpx
from github import Github, GithubException
import time
import pytest
from dataclasses import dataclass
from openai import OpenAI
from playwright.sync_api import sync_playwright
from atlassian import Jira
from dotenv import load_dotenv
from ai_client import OpenSourceAIClient
from ollama_client import OllamaClient
import logging.config
import pytest
import tempfile
import shutil
import subprocess
import sys
import re
import traceback

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Enhanced logging configuration
logging.config.dictConfig({
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'detailed': {
            'format': '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        }
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'detailed',
            'level': 'INFO'
        },
        'file': {
            'class': 'logging.FileHandler',
            'filename': 'app.log',
            'formatter': 'detailed',
            'level': 'DEBUG'
        }
    },
    'loggers': {
        '': {
            'handlers': ['console', 'file'],
            'level': 'DEBUG',
            'propagate': True
        }
    }
})

logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

@dataclass
class UserStory:
    id: str
    description: str
    acceptance_criteria: List[str]

@dataclass
class TestCase:
    name: str
    description: str
    priority: str
    category: str
    steps: List[str]
    expected_results: List[str]
    prerequisites: List[str]
    test_data: Dict
    playwright_script: str = ""

class TestingAIAgent:
    def __init__(self, config: Dict):
        """Initialize the TestingAIAgent with configuration"""
        self.config = config
        self.client = None
        self.initialize_client()
        self.github_client = None
        self.initialize_github_client()
        logger.info("Initialized TestingAIAgent")

    def initialize_client(self):
        """Initialize the AI client based on the provider"""
        try:
            provider = self.config.get('ai', {}).get('provider', 'OpenSource Models')
            
            if provider == "OpenAI":
                import openai
                openai.api_key = self.config.get('ai', {}).get('api_key')
                self.client = openai
                
            elif provider == "Azure OpenAI":
                import openai
                openai.api_key = self.config.get('ai', {}).get('api_key')
                openai.api_base = self.config.get('ai', {}).get('api_base')
                openai.api_type = "azure"
                self.client = openai
                
            elif provider == "Anthropic":
                import anthropic
                anthropic.api_key = self.config.get('ai', {}).get('api_key')
                self.client = anthropic
                
            elif provider == "Ollama":
                import requests
                self.client = requests.Session()
                self.client.base_url = self.config.get('ai', {}).get('ollama_url', 'http://localhost:11434')
                
            else:  # OpenSource Models (FLAN-T5, etc.)
                # For now, we'll use a mock client for open-source models
                # This avoids the PyTorch dependency issues
                self.client = MockOpenAIClient()
                logger.info("Using mock client for open-source models")
                
        except Exception as e:
            logger.error(f"Error initializing AI client: {str(e)}", exc_info=True)
            # Fallback to mock client if initialization fails
            self.client = MockOpenAIClient()
            logger.info("Falling back to mock client due to initialization error")

    def initialize_github_client(self):
        """Initialize GitHub client with authentication"""
        try:
            import github
            github_token = self.config.get('github', {}).get('access_token')
            if github_token:
                self.github_client = github.Github(github_token)
                logger.info("GitHub client initialized successfully")
            else:
                logger.warning("GitHub access token not found in config")
        except Exception as e:
            logger.error(f"Error initializing GitHub client: {str(e)}")
            self.github_client = None

    def _initialize_clients(self):
        """Initialize API clients with error handling"""
        if self.config['features']['ai_integration']:
            try:
                # Get model configuration
                ai_config = self.config.get('ai', {})
                provider = ai_config.get('provider', 'Ollama')
                auth_method = ai_config.get('auth_method', 'API Key')
                models = ai_config.get('models', {})
                
                # Log the loaded configuration
                logger.info("Configuration loaded successfully")
                logger.info(f"AI Provider: {provider}")
                logger.info(f"Models: {models}")
                
                # Select the appropriate model for each stage
                self.models = {
                    'requirements': models.get('Requirements Analysis', 'gpt-4'),
                    'test_design': models.get('Test Design', 'gpt-4'),
                    'test_automation': models.get('Test Automation', 'gpt-4')
                }
                
                # Initialize the appropriate client based on provider
                if provider == 'Ollama':
                    api_key = ai_config.get('api_key')
                    api_base = ai_config.get('api_base', 'https://api.ollama.ai/v1')
                    self.client = OllamaClient(base_url=api_base, api_key=api_key)
                    logger.info(f"Initialized Ollama client with API base: {api_base}")
                elif provider == 'OpenAI':
                    http_client = httpx.Client(
                        base_url="https://api.openai.com/v1",
                        headers={"Authorization": f"Bearer {ai_config['api_key']}"}
                    )
                    self.client = OpenAI(
                        api_key=ai_config['api_key'],
                        http_client=http_client
                    )
                    logger.info("Successfully initialized OpenAI client")
                else:
                    # Use the default model for OpenSourceAIClient
                    default_model = self.models['requirements']
                    self.client = OpenSourceAIClient(model_name=default_model)
                    logger.info(f"Initialized OpenSource AI client with model: {default_model}")
                
                logger.info("Using models:")
                for stage, model in self.models.items():
                    logger.info(f"- {stage}: {model}")
                
            except Exception as e:
                logger.error(f"Error initializing AI client: {str(e)}", exc_info=True)
                raise

        # Initialize Jira client
        if self.config['features']['jira_integration']:
            try:
                self._validate_jira_url(self.config['jira']['server'])
                self.jira_client = Jira(
                    url=self.config['jira']['server'],
                    username=self.config['jira']['email'],
                    password=self.config['jira']['api_token']
                )
                logger.info("Jira client initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize Jira client: {str(e)}")
                self.jira_client = None
        else:
            logger.info("Jira integration is disabled")
            self.jira_client = None

    def _validate_jira_url(self, url: str):
        """Validate Jira URL format"""
        parsed = urlparse(url)
        if not all([parsed.scheme, parsed.netloc]):
            raise ValueError(f"Invalid Jira URL: {url}")

    def _test_openai_connection(self):
        """Test OpenAI connection with a simple request"""
        try:
            response = self.client.chat.create(
                model=self.config['openai']['fallback_model'],
                messages=[
                    {"role": "user", "content": "test"}
                ],
                max_tokens=5
            )
            return True
        except Exception as e:
            raise ConnectionError(f"Failed to connect to OpenAI: {str(e)}")

    def _create_test_case_prompt(self, user_story: UserStory) -> str:
        """Create prompt for test case generation"""
        prompt = f"""
        Generate comprehensive test cases for the following user story, covering all possible flows and scenarios:

        ID: {user_story.id}
        Description: {user_story.description}
        
        Acceptance Criteria:
        {chr(10).join(['- ' + ac for ac in user_story.acceptance_criteria])}
        
        Please generate diverse test cases covering:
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
        
        For each flow type, create multiple test cases with different variations.
        Consider different user inputs, states, and conditions.
        
        Provide test cases in the following JSON format:
        {{
            "test_cases": [
                {{
                    "name": "Test case name",
                    "description": "Detailed description of the test case",
                    "priority": "P0/P1/P2",
                    "category": "functional/security/performance/etc",
                    "prerequisites": ["Prerequisite 1", "Prerequisite 2"],
                    "steps": ["Step 1", "Step 2", ...],
                    "expected_results": ["Expected result 1", "Expected result 2", ...],
                    "test_data": {{
                        "key1": "value1",
                        "key2": "value2"
                    }}
                }},
                ...
            ]
        }}

        Ensure each test case:
        - Has a unique and descriptive name
        - Covers a specific scenario or flow
        - Includes detailed steps and expected results
        - Has appropriate test data
        - Is properly categorized and prioritized
        
        Generate at least 8-10 test cases covering different aspects of the functionality.
        """
        return prompt

    def _create_playwright_prompt(self, test_case: TestCase) -> str:
        """Create prompt for Playwright script generation"""
        prompt = f"""
        Create a Playwright test script for the following test case:
        
        Test Name: {test_case.name}
        
        Steps:
        {chr(10).join(['- ' + step for step in test_case.steps])}
        
        Expected Results:
        {chr(10).join(['- ' + result for result in test_case.expected_results])}
        
        Please provide a complete Playwright test script in Python that:
        1. Sets up the test environment
        2. Implements all test steps
        3. Includes assertions for expected results
        4. Handles errors and cleanup
        """
        return prompt

    def _parse_test_cases(self, ai_response: str) -> List[TestCase]:
        """Parse AI response into TestCase objects"""
        try:
            # Remove any markdown formatting if present
            clean_response = ai_response.replace('```json', '').replace('```', '').strip()
            
            # Parse JSON response
            response_data = json.loads(clean_response)
            test_cases = []
            
            for tc in response_data.get('test_cases', []):
                try:
                    # Use default values for missing fields
                    test_case = TestCase(
                        name=tc.get('name', 'Untitled Test'),
                        description=tc.get('description', 'No description provided'),
                        priority=tc.get('priority', 'P2'),
                        category=tc.get('category', 'functional'),
                        prerequisites=tc.get('prerequisites', []),
                        steps=tc.get('steps', []),
                        expected_results=tc.get('expected_results', []),
                        test_data=tc.get('test_data', {}),
                        playwright_script=''
                    )
                    test_cases.append(test_case)
                except Exception as e:
                    logger.error(f"Error creating test case: {str(e)}")
                    continue
            
            # If no test cases were parsed successfully, return mock test cases
            if not test_cases:
                logger.warning("No test cases parsed, using mock test cases")
                return self._get_mock_test_cases(None)
            
            return test_cases
        except Exception as e:
            logger.error(f"Error parsing test cases: {str(e)}")
            return self._get_mock_test_cases(None)

    def execute_tests(self, test_cases: List[TestCase], environments: List[str]) -> Dict:
        """Execute generated test scripts across different environments"""
        results = {}
        
        try:
            # Get test configuration
            test_config = self.config.get('test', {})
            headless = test_config.get('headless', True)
            timeout = test_config.get('timeout', 30000)
            retry_attempts = test_config.get('retry_attempts', 2)
            
            # Import Playwright
            try:
                from playwright.sync_api import sync_playwright
                import pytest
            except ImportError:
                logger.error("Playwright not installed. Please run: pip install playwright pytest-playwright")
                return {"error": "Playwright not installed"}
            
            for env in environments:
                env_results = []
                env_config = self.config.get('environments', {}).get(env, {})
                base_url = env_config.get('url', '')
                
                if not base_url:
                    logger.error(f"No URL configured for environment: {env}")
                    continue
                
                # Initialize Playwright
                with sync_playwright() as playwright:
                    browser_type = getattr(playwright, test_config.get('browser', 'chromium'))
                    browser = browser_type.launch(headless=headless)
                    context = browser.new_context(
                        viewport={'width': 1920, 'height': 1080},
                        record_video_dir="./test-results/videos/" if test_config.get('video_recording', True) else None
                    )
                    
                    # Execute each test case
                    for test_case in test_cases:
                        for attempt in range(retry_attempts + 1):
                            try:
                                start_time = time.time()
                                page = context.new_page()
                                
                                # Set up test environment
                                page.set_default_timeout(timeout)
                                
                                # Execute the test script
                                if test_case.playwright_script:
                                    # Create a temporary test file
                                    test_file = f"temp_test_{test_case.name.lower().replace(' ', '_')}.py"
                                    with open(test_file, 'w') as f:
                                        f.write(test_case.playwright_script)
                                    
                                    try:
                                        # Execute the test using pytest
                                        pytest.main([test_file, '-v'])
                                        
                                        # Record success
                                        duration = time.time() - start_time
                                        env_results.append({
                                            "test_case": test_case.name,
                                            "status": "PASS",
                                            "duration": round(duration, 2),
                                            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                        })
                                        break  # Success, no need to retry
                                        
                                    except Exception as e:
                                        if attempt == retry_attempts:  # Last attempt
                                            # Take screenshot on failure if configured
                                            if test_config.get('screenshot_on_failure', True):
                                                screenshot_path = f"./test-results/screenshots/{test_case.name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                                                page.screenshot(path=screenshot_path)
                                            
                                            # Record failure
                                            duration = time.time() - start_time
                                            env_results.append({
                                                "test_case": test_case.name,
                                                "status": "FAIL",
                                                "error": str(e),
                                                "duration": round(duration, 2),
                                                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                                "screenshot": screenshot_path if test_config.get('screenshot_on_failure', True) else None
                                            })
                                    finally:
                                        # Clean up temporary test file
                                        if os.path.exists(test_file):
                                            os.remove(test_file)
                                else:
                                    logger.error(f"No Playwright script found for test case: {test_case.name}")
                                    env_results.append({
                                        "test_case": test_case.name,
                                        "status": "ERROR",
                                        "error": "No test script available",
                                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    })
                                
                                page.close()
                                
                            except Exception as e:
                                if attempt == retry_attempts:  # Last attempt
                                    logger.error(f"Test execution failed: {str(e)}")
                                    env_results.append({
                                        "test_case": test_case.name,
                                        "status": "ERROR",
                                        "error": str(e),
                                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    })
                    
                    # Clean up
                    context.close()
                    browser.close()
                
                results[env] = env_results
            
            return results
            
        except Exception as e:
            logger.error(f"Test execution error: {str(e)}")
            return {"error": str(e)}

    def analyze_application(self, prompt: str) -> str:
        """Analyze an application to identify its features and capabilities"""
        try:
            # Get the appropriate model for analysis
            model = self.config.get('ai', {}).get('models', {}).get('Requirements Analysis', 'FLAN-T5')
            provider = self.config.get('ai', {}).get('provider', 'OpenSource Models')
            
            # Construct system message
            system_message = """You are an expert application analyzer. Your task is to analyze the provided application and identify its key features and capabilities.
            Focus on:
            1. Core functionalities
            2. User interactions
            3. Data handling
            4. Integration points
            5. Security features
            6. Performance considerations
            7. Accessibility features
            
            Provide a structured analysis in markdown format."""
            
            # Handle different providers
            if provider in ["OpenAI", "Azure OpenAI", "Anthropic"]:
                # Use OpenAI-style API
                response = self.client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.7,
                    max_tokens=2000
                )
                analysis = response.choices[0].message.content
            else:
                # Use mock client for open-source models
                response = self.client.chat.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt}
                    ]
                )
                analysis = response.choices[0].message.content
            
            return analysis
            
        except Exception as e:
            logger.error(f"Error analyzing application: {str(e)}", exc_info=True)
            # Return a mock analysis if there's an error
            return f"""# Application Analysis

## Core Functionalities
- User authentication and authorization
- Data management and storage
- User interface interactions
- API endpoints and services

## User Interactions
- Login/Logout functionality
- Form submissions
- Navigation and routing
- Search and filtering

## Data Handling
- Data validation
- Error handling
- Data persistence
- Data retrieval

## Integration Points
- External API integrations
- Database connections
- Authentication services
- File storage systems

## Security Features
- User authentication
- Data encryption
- Input validation
- Access control

## Performance Considerations
- Response time optimization
- Resource utilization
- Caching mechanisms
- Load balancing

## Accessibility Features
- Screen reader compatibility
- Keyboard navigation
- Color contrast
- ARIA labels"""

    def generate_test_cases(self, story):
        """Generate test cases with application context"""
        try:
            # Get application context from config
            app_config = self.config.get('application', {})
            feature_analysis = app_config.get('feature_analysis', '')
            
            # Create the context for test case generation
            context = f"""
            Application Context:
            - Name: {app_config.get('name', 'Unknown')}
            - URL: {app_config.get('url', 'Unknown')}
            - Environment: {app_config.get('environment', 'Unknown')}
            
            Feature Analysis:
            {feature_analysis}
            
            User Story:
            {story}
            
            Based on the above context and feature analysis, generate comprehensive test cases that:
            1. Cover the specific functionality described in the user story
            2. Consider the application's actual features and capabilities
            3. Include relevant edge cases based on the application's nature
            4. Account for any security or integration points identified
            """
            
            # Get the appropriate model for test case generation
            model = self.config['ai']['models'].get('Test Design', 'gpt-4')
            provider = self.config.get('ai', {}).get('provider', 'OpenSource Models')
            
            # Create the system message
            system_message = """You are an expert test case designer. Your task is to generate comprehensive test cases based on the provided user story and application context.
            Focus on:
            1. Functional test cases
            2. Edge cases and boundary conditions
            3. Security considerations
            4. Performance aspects
            5. Integration points
            
            Generate test cases in a structured format that can be easily implemented."""
            
            # Create the messages for the API call
            messages = [
                {"role": "system", "content": system_message},
                {"role": "user", "content": context}
            ]
            
            # Handle different providers
            if provider in ["OpenAI", "Azure OpenAI", "Anthropic"]:
                # Use OpenAI-style API
                response = self.client.chat.completions.create(
                    model=model,
                    messages=messages,
                    temperature=0.7,
                    max_tokens=2000
                )
                test_cases = response.choices[0].message.content
            else:
                # Use mock client for open-source models
                response = self.client.chat.create(
                    model=model,
                    messages=messages
                )
                test_cases = response.choices[0].message.content
            
            # Parse the test cases
            try:
                # Remove any markdown formatting if present
                clean_response = test_cases.replace('```json', '').replace('```', '').strip()
                
                # Parse JSON response
                response_data = json.loads(clean_response)
                parsed_cases = []
                
                for tc in response_data.get('test_cases', []):
                    try:
                        # Use default values for missing fields
                        test_case = TestCase(
                            name=tc.get('name', 'Untitled Test'),
                            description=tc.get('description', 'No description provided'),
                            priority=tc.get('priority', 'P2'),
                            category=tc.get('category', 'functional'),
                            prerequisites=tc.get('prerequisites', []),
                            steps=tc.get('steps', []),
                            expected_results=tc.get('expected_results', []),
                            test_data=tc.get('test_data', {}),
                            playwright_script=''
                        )
                        parsed_cases.append(test_case)
                    except Exception as e:
                        logger.error(f"Error creating test case: {str(e)}")
                        continue
                
                return parsed_cases
                
            except Exception as e:
                logger.error(f"Error parsing test cases: {str(e)}")
                return self._get_mock_test_cases(None)
            
        except Exception as e:
            logger.error(f"Error generating test cases: {str(e)}", exc_info=True)
            return self._get_mock_test_cases(None)

    def _get_mock_test_cases(self, user_story: UserStory) -> List[TestCase]:
        """Generate mock test cases for testing"""
        mock_cases = [
            {
                "name": "Login Authentication Test",
                "description": "Verify user login functionality with valid and invalid credentials",
                "priority": "P0",
                "category": "functional",
                "prerequisites": ["User account exists", "System is accessible"],
                "steps": [
                    "Navigate to login page",
                    "Enter valid username",
                    "Enter valid password",
                    "Click login button",
                    "Verify successful login"
                ],
                "expected_results": [
                    "Login page loads successfully",
                    "Username field accepts input",
                    "Password field accepts input",
                    "Login button is clickable",
                    "User is redirected to dashboard"
                ],
                "test_data": {
                    "valid_username": "testuser@example.com",
                    "valid_password": "Password123!",
                    "invalid_username": "wrong@example.com",
                    "invalid_password": "wrongpass"
                }
            },
            {
                "name": "User Profile Update Test",
                "description": "Verify user can update their profile information",
                "priority": "P1",
                "category": "functional",
                "prerequisites": ["User is logged in", "Profile page is accessible"],
                "steps": [
                    "Navigate to profile page",
                    "Click edit profile button",
                    "Update user information",
                    "Save changes",
                    "Verify updates"
                ],
                "expected_results": [
                    "Profile page loads successfully",
                    "Edit form is displayed",
                    "Changes are saved successfully",
                    "Updated information is displayed",
                    "Success message is shown"
                ],
                "test_data": {
                    "new_name": "John Doe",
                    "new_email": "john.doe@example.com",
                    "new_phone": "+1234567890"
                }
            },
            {
                "name": "Password Reset Test",
                "description": "Verify password reset functionality",
                "priority": "P0",
                "category": "security",
                "prerequisites": ["User account exists", "Email service is configured"],
                "steps": [
                    "Navigate to login page",
                    "Click forgot password link",
                    "Enter registered email",
                    "Submit reset request",
                    "Check email for reset link",
                    "Click reset link",
                    "Enter new password",
                    "Confirm new password"
                ],
                "expected_results": [
                    "Reset password page loads",
                    "Email field accepts input",
                    "Reset email is sent",
                    "Reset link works",
                    "New password is accepted",
                    "Password is updated successfully"
                ],
                "test_data": {
                    "registered_email": "user@example.com",
                    "new_password": "NewPass123!",
                    "confirm_password": "NewPass123!"
                }
            }
        ]
        
        return [TestCase(**case) for case in mock_cases]

    def generate_playwright_script(self, test_case: TestCase, app_url: str = "", credentials: Dict = None, framework: str = "Playwright", language: str = "Python") -> str:
        """Generate Playwright test script using AI"""
        try:
            # Create a more detailed prompt with application context
            prompt = f"""
            Create a Playwright test script for the following test case:
            
            Test Name: {test_case.name}
            Description: {test_case.description}
            Category: {test_case.category}
            Priority: {test_case.priority}
            
            Application Context:
            - URL: {app_url}
            - Framework: {framework}
            - Language: {language}
            
            Test Steps:
            {chr(10).join(['- ' + step for step in test_case.steps])}
            
            Expected Results:
            {chr(10).join(['- ' + result for result in test_case.expected_results])}
            
            Test Data:
            {json.dumps(test_case.test_data, indent=2)}
            
            Please provide a complete Playwright test script that:
            1. Uses proper pytest and Playwright best practices
            2. Includes proper setup and teardown using pytest fixtures
            3. Handles authentication if needed
            4. Includes proper assertions using playwright.expect
            5. Has error handling
            6. Uses page object model
            7. Includes proper logging
            8. Has proper documentation
            """
            
            # Get the appropriate model for script generation
            model = self.config.get('ai', {}).get('models', {}).get('Test Automation', 'gpt-4')
            provider = self.config.get('ai', {}).get('provider', 'OpenSource Models')
            
            # Create the system message
            system_message = """You are a Playwright automation expert. Generate a complete, production-ready test script following pytest and Playwright best practices.
            Include:
            1. Proper imports
            2. Page object model
            3. Authentication handling
            4. Proper assertions using expect
            5. Error handling
            6. Logging
            7. Documentation
            8. Clean code practices"""
            
            # Handle different providers
            if provider in ["OpenAI", "Azure OpenAI", "Anthropic"]:
                response = self.client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.7,
                    max_tokens=2000
                )
                script = response.choices[0].message.content
            else:
                response = self.client.chat.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt}
                    ]
                )
                script = response.choices[0].message.content
            
            # Clean up the script (remove markdown if present)
            script = script.replace('```python', '').replace('```', '').strip()
            
            # Ensure the script has required imports
            required_imports = """import pytest
from playwright.sync_api import expect, Page
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
"""
            if required_imports not in script:
                script = required_imports + "\n" + script
            
            # Ensure test function follows pytest naming convention
            if not re.search(r'def\s+test_', script):
                # Convert the existing function to follow pytest naming
                script = re.sub(
                    r'def\s+(\w+)\s*\(',
                    lambda m: f'def test_{m.group(1)}(' if not m.group(1).startswith('test_') else m.group(0),
                    script
                )
            
            # Add authentication if credentials are provided
            if credentials and app_url:
                auth_fixture = f"""
@pytest.fixture(scope="function")
def authenticated_page(page: Page) -> Page:
    # Navigate to login page
    page.goto("{app_url}")
    
    # Fill in credentials
    page.fill('input[name="username"]', "{credentials.get('username', '')}")
    page.fill('input[name="password"]', "{credentials.get('password', '')}")
    
    # Click login button
    page.click('button[type="submit"]')
    
    # Wait for navigation
    page.wait_for_load_state('networkidle')
    
    return page

"""
                script = auth_fixture + script
                
                # Update the test function to use authenticated_page fixture
                script = re.sub(
                    r'def\s+test_\w+\s*\(\s*page\s*:?\s*Page?\s*\)',
                    'def test_\\g<0>(authenticated_page)',
                    script
                )
            
            return script
            
        except Exception as e:
            logger.error(f"Error generating Playwright script: {str(e)}")
            # Return a basic template if generation fails
            return f"""
import pytest
from playwright.sync_api import expect, Page
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_{test_case.name.lower().replace(' ', '_')}(page: Page):
    \"\"\"
    Test: {test_case.name}
    Description: {test_case.description}
    Category: {test_case.category}
    Priority: {test_case.priority}
    \"\"\"
    
    try:
        # Navigate to application
        page.goto("{app_url}")
        
        # Test steps
        {chr(10).join(['        # ' + step for step in test_case.steps])}
        
        # Assertions
        {chr(10).join(['        # Verify: ' + result for result in test_case.expected_results])}
        
    except Exception as e:
        logger.error(f"Test failed: {{str(e)}}")
        raise
"""

    def extract_user_stories(self, epic_key: str) -> List[UserStory]:
        """Extract user stories from a Jira epic"""
        if not self.jira_client:
            logger.warning("Jira client not initialized. Using mock data.")
            return self._get_mock_user_stories()

        try:
            issues = self.jira_client.get_all_issues_from_epic(epic_key)
            stories = []
            for issue in issues:
                story = UserStory(
                    id=issue['key'],
                    description=issue['fields']['description'],
                    acceptance_criteria=self._parse_acceptance_criteria(
                        issue['fields'].get('customfield_10000', '')
                    )
                )
                stories.append(story)
            return stories
        except Exception as e:
            logger.error(f"Error fetching user stories: {str(e)}")
            return self._get_mock_user_stories()

    def _get_mock_user_stories(self) -> List[UserStory]:
        """Return mock user stories for testing"""
        return [
            UserStory(
                id="MOCK-1",
                description="Sample user story for testing",
                acceptance_criteria=["Criteria 1", "Criteria 2"]
            )
        ]

    def _parse_acceptance_criteria(self, criteria_field: str) -> List[str]:
        """Parse acceptance criteria from Jira field"""
        if not criteria_field:
            return []
        # Add your parsing logic here
        return [criteria_field] if isinstance(criteria_field, str) else []

    def create_jira_issues(self, test_results: Dict, epic_key: str):
        """Create Jira issues for failed tests"""
        issue_template = {
            'project': {'key': self.config['jira']['project_key']},
            'issuetype': {'name': 'Bug'},
            'labels': ['automated-test-failure']
        }

        for env, results in test_results.items():
            for result in results:
                if result['status'] == 'FAIL':
                    issue_data = {
                        **issue_template,
                        'summary': f"Test Failure: {result['test_case']} in {env}",
                        'description': f"Error: {result['error']}\nEnvironment: {env}",
                        'customfield_10014': epic_key  # Epic link field
                    }
                    self.jira_client.create_issue(fields=issue_data)

    def _get_api_key_from_credentials(self, username: str, password: str) -> str:
        """Get API key using username and password"""
        try:
            logger.info(f"Getting API key for user: {username}")
            # Here you would implement the logic to get the API key using credentials
            # For now, we'll use a mock implementation
            if username == "smacgpt1@thinkpalm.info" and password == "Gpt$SM@c*457":
                # Replace this with your actual API key or API key retrieval logic
                return "sk-..." # Your actual API key here
            raise ValueError("Invalid credentials")
        except Exception as e:
            logger.error(f"Error getting API key from credentials: {str(e)}")
            return None

    def setup_test_repository(self, repo_source: str, repo_details: Dict) -> bool:
        """Setup or configure GitHub repository for test automation"""
        try:
            if not self.github_client:
                raise ValueError("GitHub client not initialized")

            if repo_source == "Existing Repository":
                # Extract repository details from URL
                repo_url = repo_details.get('url')
                branch = repo_details.get('branch', 'main')
                
                if not repo_url:
                    raise ValueError("Repository URL is required")
                
                # Normalize repository URL
                repo_url = repo_url.strip()
                if repo_url.endswith('.git'):
                    repo_url = repo_url[:-4]
                
                # Extract owner and repo name from URL
                try:
                    if 'github.com' in repo_url:
                        # Handle different URL formats
                        parts = repo_url.split('github.com/')[-1].split('/')
                        if len(parts) >= 2:
                            owner = parts[0]
                            repo_name = parts[1]
                        else:
                            raise ValueError(f"Invalid repository URL format: {repo_url}")
                    else:
                        # Assume direct owner/repo format
                        parts = repo_url.split('/')
                        if len(parts) >= 2:
                            owner = parts[0]
                            repo_name = parts[1]
                        else:
                            raise ValueError(f"Invalid repository URL format: {repo_url}")
                    
                    # Get repository using owner/repo format
                    repo = self.github_client.get_repo(f"{owner}/{repo_name}")
                    
                    # Create or switch to branch
                    try:
                        repo.get_branch(branch)
                    except github.GithubException:
                        try:
                            repo.create_git_ref(f"refs/heads/{branch}", repo.get_branch("main").commit.sha)
                        except github.GithubException as e:
                            logger.warning(f"Failed to create branch {branch}: {str(e)}")
                            # Continue with default branch if branch creation fails
                    
                    logger.info(f"Successfully configured existing repository: {repo_url}")
                    return True
                    
                except ValueError as e:
                    logger.error(f"Invalid repository URL: {str(e)}")
                    return False
                except github.GithubException as e:
                    if e.status == 404:
                        logger.error(f"Repository not found: {repo_url}")
                    else:
                        logger.error(f"GitHub API error: {str(e)}")
                    return False
                
            else:
                # Create new repository
                repo_name = repo_details.get('name')
                visibility = repo_details.get('visibility', 'public')
                description = repo_details.get('description', '')
                initialize_with_readme = repo_details.get('initialize_with_readme', True)
                add_gitignore = repo_details.get('add_gitignore', True)
                add_license = repo_details.get('add_license', True)
                
                if not repo_name:
                    raise ValueError("Repository name is required")
                
                try:
                    # Create repository
                    repo = self.github_client.get_user().create_repo(
                        name=repo_name,
                        description=description,
                        private=(visibility == 'private'),
                        auto_init=initialize_with_readme
                    )
                    
                    # Add .gitignore if requested
                    if add_gitignore:
                        self._add_gitignore(repo)
                    
                    # Add license if requested
                    if add_license:
                        self._add_license(repo)
                    
                    logger.info(f"Successfully created new repository: {repo_name}")
                    return True
                    
                except github.GithubException as e:
                    if e.status == 422:
                        logger.error(f"Repository name '{repo_name}' is already taken")
                    else:
                        logger.error(f"Failed to create repository: {str(e)}")
                    return False
                
        except Exception as e:
            logger.error(f"Error setting up test repository: {str(e)}")
            return False

    def _add_gitignore(self, repo):
        """Add appropriate .gitignore file to repository"""
        try:
            # Create .gitignore content based on framework and language
            gitignore_content = self._generate_gitignore_content()
            
            # Create or update .gitignore file
            try:
                repo.get_contents(".gitignore")
                repo.update_file(
                    ".gitignore",
                    "Update .gitignore file",
                    gitignore_content
                )
            except github.GithubException:
                repo.create_file(
                    ".gitignore",
                    "Add .gitignore file",
                    gitignore_content
                )
        except Exception as e:
            logger.error(f"Error adding .gitignore: {str(e)}")

    def _add_license(self, repo):
        """Add MIT license to repository"""
        try:
            license_content = """MIT License

Copyright (c) 2024

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""
            
            # Create or update LICENSE file
            try:
                repo.get_contents("LICENSE")
                repo.update_file(
                    "LICENSE",
                    "Update LICENSE file",
                    license_content
                )
            except github.GithubException:
                repo.create_file(
                    "LICENSE",
                    "Add MIT License",
                    license_content
                )
        except Exception as e:
            logger.error(f"Error adding license: {str(e)}")

    def _generate_gitignore_content(self) -> str:
        """Generate appropriate .gitignore content based on framework and language"""
        framework = self.config.get('ui', {}).get('frameworks', ['Playwright'])[0]
        language = self.config.get('ui', {}).get('languages', ['Python'])[0]
        
        gitignore_content = []
        
        # Python specific ignores
        if language.lower() == 'python':
            gitignore_content.extend([
                "# Python",
                "__pycache__/",
                "*.py[cod]",
                "*$py.class",
                "*.so",
                ".Python",
                "build/",
                "develop-eggs/",
                "dist/",
                "downloads/",
                "eggs/",
                ".eggs/",
                "lib/",
                "lib64/",
                "parts/",
                "sdist/",
                "var/",
                "wheels/",
                "*.egg-info/",
                ".installed.cfg",
                "*.egg",
                "MANIFEST",
                ".env",
                ".venv",
                "env/",
                "venv/",
                "ENV/"
            ])
        
        # Playwright specific ignores
        if framework.lower() == 'playwright':
            gitignore_content.extend([
                "# Playwright",
                "test-results/",
                "playwright-report/",
                "playwright/.cache/",
                "**/test-results/",
                "**/playwright-report/",
                "**/playwright/.cache/"
            ])
        
        # IDE specific ignores
        gitignore_content.extend([
            "# IDEs",
            ".idea/",
            ".vscode/",
            "*.swp",
            "*.swo",
            ".DS_Store"
        ])
        
        return "\n".join(gitignore_content)

    def _get_approval_status_icon(self, status: str) -> str:
        """Get the appropriate icon for approval status"""
        icons = {
            'approved': '✅',  # Green checkmark
            'rejected': '❌',  # Red X
            'pending': '⏳'   # Hourglass
        }
        return icons.get(status, icons['pending'])

    def _display_test_script(self, case, category: str, script_path: str) -> str:
        """Display test script with approval status icons"""
        status = getattr(case, 'approval_status', 'pending')
        icon = self._get_approval_status_icon(status)
        
        # Create a more visually appealing display
        display = f"""
{'='*100}
{icon} Test Script Review
{'='*100}

Test Details:
{'-'*50}
Name: {case.name}
Category: {category}
Priority: {case.priority}
Path: {script_path}
Status: {status.title()}
{'-'*50}

Description:
{'-'*50}
{case.description}
{'-'*50}

Prerequisites:
{'-'*50}
{chr(10).join(['• ' + prereq for prereq in case.prerequisites])}
{'-'*50}

Test Steps:
{'-'*50}
{chr(10).join([f'{i+1}. {step}' for i, step in enumerate(case.steps)])}
{'-'*50}

Expected Results:
{'-'*50}
{chr(10).join(['• ' + result for result in case.expected_results])}
{'-'*50}

Test Data:
{'-'*50}
{json.dumps(case.test_data, indent=2)}
{'-'*50}

Generated Script:
{'-'*50}
{case.playwright_script}
{'-'*50}

Available Actions:
{'-'*50}
1. Approve (a) - Push script to repository
2. Reject (r) - Mark script as rejected
3. Skip (s) - Skip this script
4. View Next (n) - View next script without making a decision
{'-'*50}

Enter your action (a/r/s/n): """
        return display

    def push_test_scripts(self, repo_url: str, branch: str, scripts: Dict):
        """Push generated test scripts to GitHub repository"""
        try:
            # Initialize GitHub client
            g = Github(self.config.get('github', {}).get('access_token'))
            user = g.get_user()
            
            # Extract repository name from URL
            repo_name = repo_url.split('/')[-1]
            repo = user.get_repo(repo_name)
            
            # Create test directory if it doesn't exist
            test_dir = "tests"
            try:
                repo.get_contents(test_dir)
                logger.info(f"Test directory '{test_dir}' already exists")
            except GithubException:
                logger.info(f"Creating test directory '{test_dir}'")
                repo.create_file(
                    f"{test_dir}/__init__.py",
                    "Initialize test directory",
                    ""
                )
            
            # Push all test scripts
            for category, cases in scripts.items():
                category_dir = f"{test_dir}/{category.lower()}"
                try:
                    repo.get_contents(category_dir)
                    logger.info(f"Category directory '{category_dir}' already exists")
                except GithubException:
                    logger.info(f"Creating category directory '{category_dir}'")
                    repo.create_file(
                        f"{category_dir}/__init__.py",
                        f"Initialize {category} test directory",
                        ""
                    )
                
                for case in cases:
                    script_path = f"{category_dir}/{case.name.lower().replace(' ', '_')}.py"
                    
                    # Set approval status to approved
                    case.approval_status = 'approved'
                    
                    try:
                        file_content = repo.get_contents(script_path)
                        logger.info(f"Updating existing script: {script_path}")
                        repo.update_file(
                            script_path,
                            f"Update test script for {case.name}",
                            case.playwright_script,
                            file_content.sha
                        )
                        logger.info(f"Successfully updated script for {case.name}")
                    except GithubException:
                        logger.info(f"Creating new script: {script_path}")
                        repo.create_file(
                            script_path,
                            f"Add test script for {case.name}",
                            case.playwright_script
                        )
                        logger.info(f"Successfully created script for {case.name}")
            
            # Show summary of pushed scripts
            print("\nScript Push Summary:")
            print("=" * 100)
            for category, cases in scripts.items():
                print(f"\nCategory: {category}")
                print("-" * 50)
                for case in cases:
                    print(f"✅ {case.name}")
                    print(f"   Priority: {case.priority}")
                    print("-" * 50)
            
            logger.info(f"\nSuccessfully pushed all test scripts")
            return True
            
        except Exception as e:
            logger.error(f"Error pushing test scripts: {str(e)}")
            logger.error(f"Error type: {type(e).__name__}")
            logger.error(f"Error details: {str(e)}")
            return False

    def get_test_files_from_github(self, repo_url: str, branch: str) -> List[str]:
        """Fetch test files from GitHub repository"""
        try:
            # Extract owner and repo name from URL
            parts = repo_url.split('github.com/')[-1].split('/')
            if len(parts) >= 2:
                owner = parts[0]
                repo_name = parts[1]
            else:
                raise ValueError(f"Invalid repository URL format: {repo_url}")
            
            # Get repository
            repo = self.github_client.get_repo(f"{owner}/{repo_name}")
            
            # Get contents of tests directory
            test_files = []
            try:
                contents = repo.get_contents("tests", ref=branch)
                while contents:
                    file_content = contents.pop(0)
                    if file_content.type == "dir":
                        contents.extend(repo.get_contents(file_content.path, ref=branch))
                    elif file_content.path.endswith('.py'):  # Only include Python test files
                        test_files.append(file_content.path)
            except Exception as e:
                logger.error(f"Error fetching test files: {str(e)}")
                return []
            
            return test_files
        except Exception as e:
            logger.error(f"Error accessing GitHub repository: {str(e)}")
            raise

    def execute_github_tests(self, repo_url: str, branch: str, test_files: List[str], environment: str, test_url: str, timeout: int = 30000, headless: bool = True, retry_attempts: int = 2, screenshot_on_failure: bool = True) -> List[Dict]:
        """
        Execute test files from a GitHub repository with enhanced error logging.
        """
        results = []
        logger.info(f"Executing {len(test_files)} test files from GitHub repository")
        
        try:
            # Create a temporary directory for test execution
            with tempfile.TemporaryDirectory() as temp_dir:
                # First create the test directory structure with proper __init__.py files
                os.makedirs(os.path.join(temp_dir, 'tests'), exist_ok=True)
                with open(os.path.join(temp_dir, 'tests', '__init__.py'), 'w') as f:
                    f.write('# Test package initialization\n')
                
                # Create category directories and their __init__.py files
                categories = set(os.path.dirname(file).split('/')[-1] for file in test_files if '/' in file)
                for category in categories:
                    category_dir = os.path.join(temp_dir, 'tests', category)
                    os.makedirs(category_dir, exist_ok=True)
                    with open(os.path.join(category_dir, '__init__.py'), 'w') as f:
                        f.write(f'# {category.title()} test package initialization\n')
                
                # Create conftest.py with proper imports and fixtures
                conftest_content = """
import pytest
from playwright.sync_api import Page, expect, Browser
import logging
import os

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {
        **browser_context_args,
        "viewport": {"width": 1920, "height": 1080}
    }

@pytest.fixture(scope="function")
def page(browser: Browser) -> Page:
    page = browser.new_page()
    page.set_default_timeout(int(os.getenv('TIMEOUT', '30000')))
    yield page
    page.close()

@pytest.fixture(scope="function")
def authenticated_page(page: Page) -> Page:
    # Navigate to login page
    page.goto(os.getenv('TEST_URL', ''))
    
    # Fill in credentials
    page.fill('input[name="username"]', os.getenv('TEST_USERNAME', ''))
    page.fill('input[name="password"]', os.getenv('TEST_PASSWORD', ''))
    
    # Click login button
    page.click('button[type="submit"]')
    
    # Wait for navigation
    page.wait_for_load_state('networkidle')
    
    yield page
"""
                with open(os.path.join(temp_dir, 'conftest.py'), 'w') as f:
                    f.write(conftest_content)
                
                # Extract owner and repo name from URL
                parts = repo_url.split('github.com/')[-1].split('/')
                if len(parts) >= 2:
                    owner = parts[0]
                    repo_name = parts[1]
                else:
                    raise ValueError(f"Invalid repository URL format: {repo_url}")
                
                # Get repository
                repo = self.github_client.get_repo(f"{owner}/{repo_name}")
                
                # Now process each test file
                for test_file in test_files:
                    logger.info(f"Processing test file: {test_file}")
                    test_path = os.path.join(temp_dir, test_file)
                    os.makedirs(os.path.dirname(test_path), exist_ok=True)
                    
                    try:
                        # Fetch the actual test content from GitHub
                        file_content = repo.get_contents(test_file, ref=branch)
                        test_content = file_content.decoded_content.decode('utf-8')
                        
                        # Create a proper test file structure
                        test_name = os.path.splitext(os.path.basename(test_file))[0]
                        test_name = test_name.replace('-', '_').replace(' ', '_')
                        if not test_name.startswith('test_'):
                            test_name = f'test_{test_name}'
                        
                        # Create a proper test function
                        test_template = f"""import pytest
from playwright.sync_api import expect, Page
import logging
import os

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def {test_name}(page: Page):
    \"\"\"
    Test case for {test_name}
    \"\"\"
    try:
        # Navigate to application
        base_url = os.getenv('TEST_URL', '')
        page.goto(base_url)
        logger.info(f"Navigated to {{base_url}}")
        
        # Test implementation
        {test_content}
        
    except Exception as e:
        logger.error(f"Test failed: {{str(e)}}")
        raise
"""
                        
                        # Write the test file
                        with open(test_path, 'w', encoding='utf-8') as f:
                            f.write(test_template)
                        
                        # Update the file in GitHub
                        try:
                            repo.update_file(
                                test_file,
                                "Update test file to follow pytest conventions",
                                test_template,
                                file_content.sha,
                                branch=branch
                            )
                            logger.info(f"Updated test file in GitHub: {test_file}")
                        except Exception as e:
                            logger.error(f"Failed to update file in GitHub: {str(e)}")
                        
                        # Set up environment variables for the test
                        env = os.environ.copy()
                        env['PLAYWRIGHT_BROWSER'] = 'chromium'
                        env['HEADLESS'] = str(headless).lower()
                        env['TEST_URL'] = test_url
                        env['ENVIRONMENT'] = environment
                        env['TIMEOUT'] = str(timeout)
                        env['SCREENSHOT_ON_FAILURE'] = str(screenshot_on_failure).lower()
                        
                        # Add the temp directory to Python path
                        if os.name == 'nt':  # Windows
                            env['PYTHONPATH'] = f"{temp_dir};{env.get('PYTHONPATH', '')}"
                        else:  # Unix-like
                            env['PYTHONPATH'] = f"{temp_dir}:{env.get('PYTHONPATH', '')}"
                        
                        # Initialize result dictionary
                        result = {
                            'file': test_file,
                            'status': 'failed',
                            'error': None,
                            'output': None,
                            'retry_count': 0
                        }
                        
                        # Execute test with retry logic
                        for attempt in range(retry_attempts):
                            try:
                                # Run pytest with detailed output capture
                                process = subprocess.run(
                                    [sys.executable, '-m', 'pytest', test_path, '-v', '--tb=short'],
                                    env=env,
                                    capture_output=True,
                                    text=True,
                                    timeout=timeout/1000  # Convert to seconds
                                )
                                
                                # Capture and log the complete output
                                output = process.stdout + process.stderr
                                result['output'] = output
                                
                                if process.returncode == 0:
                                    result['status'] = 'passed'
                                    logger.info(f"Test passed: {test_file}")
                                    break
                                else:
                                    error_msg = self._extract_error_message(output)
                                    result['error'] = error_msg
                                    result['retry_count'] = attempt + 1
                                    
                                    if attempt < retry_attempts - 1:
                                        logger.warning(f"Test failed, retrying ({attempt + 1}/{retry_attempts})")
                                        logger.warning(f"Error: {error_msg}")
                                    else:
                                        logger.error(f"Test failed after {retry_attempts} attempts")
                                        logger.error(f"Final error: {error_msg}")
                                        logger.error("Complete test output:")
                                        logger.error(output)
                            
                            except subprocess.TimeoutExpired:
                                error_msg = f"Test execution timed out after {timeout}ms"
                                result['error'] = error_msg
                                logger.error(error_msg)
                            except Exception as e:
                                error_msg = f"Unexpected error: {str(e)}"
                                result['error'] = error_msg
                                logger.error(error_msg, exc_info=True)
                        
                        results.append(result)
                    
                    except Exception as e:
                        logger.error(f"Error processing test file {test_file}: {str(e)}")
                        results.append({
                            'file': test_file,
                            'status': 'error',
                            'error': str(e),
                            'output': traceback.format_exc()
                        })
        
        except Exception as e:
            logger.error(f"Failed to execute tests: {str(e)}", exc_info=True)
            results.append({
                'file': 'test_execution',
                'status': 'error',
                'error': str(e),
                'output': traceback.format_exc()
            })
        
        return results

    def _extract_error_message(self, output: str) -> str:
        """
        Extract a meaningful error message from pytest output.
        """
        # Look for common pytest error patterns
        error_patterns = [
            r'E\s+.*Error:\s*(.*?)(?=\n|$)',  # General errors
            r'FAILED\s*(.*?)(?=\n|$)',        # Test failures
            r'AssertionError:\s*(.*?)(?=\n|$)', # Assertion failures
            r'Exception:\s*(.*?)(?=\n|$)'      # General exceptions
        ]
        
        for pattern in error_patterns:
            matches = re.findall(pattern, output, re.MULTILINE)
            if matches:
                return matches[0].strip()
        
        # If no specific error pattern is found, return the last line of output
        lines = [line.strip() for line in output.split('\n') if line.strip()]
        return lines[-1] if lines else "Unknown error"

# Update the MockOpenAIClient class
class MockOpenAIClient:
    def __init__(self):
        self.chat = self.Chat()

    class Chat:
        def create(self, model: str, messages: List[Dict], **kwargs):
            # Generate more diverse test cases
            test_cases = [
                {
                    "name": "Happy Path - Successful Login",
                    "description": "Verify user can login successfully with valid credentials",
                    "priority": "P0",
                    "category": "functional",
                    "prerequisites": ["User account exists", "System is accessible"],
                    "steps": [
                        "Navigate to login page",
                        "Enter valid username",
                        "Enter valid password",
                        "Click login button"
                    ],
                    "expected_results": [
                        "Login successful",
                        "User redirected to dashboard",
                        "Welcome message displayed"
                    ],
                    "test_data": {
                        "username": "valid@example.com",
                        "password": "ValidPass123!"
                    }
                },
                {
                    "name": "Negative - Invalid Password",
                    "description": "Verify system handles invalid password correctly",
                    "priority": "P1",
                    "category": "negative",
                    "prerequisites": ["User account exists"],
                    "steps": [
                        "Navigate to login page",
                        "Enter valid username",
                        "Enter invalid password",
                        "Click login button"
                    ],
                    "expected_results": [
                        "Login failed",
                        "Error message displayed",
                        "User remains on login page"
                    ],
                    "test_data": {
                        "username": "valid@example.com",
                        "password": "WrongPass123!"
                    }
                },
                {
                    "name": "Security - Account Lockout",
                    "description": "Verify account locks after multiple failed attempts",
                    "priority": "P1",
                    "category": "security",
                    "prerequisites": ["User account exists", "Account not locked"],
                    "steps": [
                        "Attempt login with wrong password 5 times",
                        "Attempt login with correct password"
                    ],
                    "expected_results": [
                        "Account locked after 5 attempts",
                        "Lockout message displayed",
                        "Cannot login with correct credentials"
                    ],
                    "test_data": {
                        "max_attempts": 5,
                        "lockout_duration": "30 minutes"
                    }
                },
                {
                    "name": "Edge Case - Special Characters",
                    "description": "Verify login with special characters in credentials",
                    "priority": "P2",
                    "category": "boundary",
                    "prerequisites": ["User account exists with special characters"],
                    "steps": [
                        "Enter username with special chars",
                        "Enter password with special chars",
                        "Submit login form"
                    ],
                    "expected_results": [
                        "Login successful",
                        "Special characters handled correctly"
                    ],
                    "test_data": {
                        "username": "user@#$%@example.com",
                        "password": "Pass@#$%^!"
                    }
                },
                {
                    "name": "Performance - Login Response Time",
                    "description": "Verify login response time under load",
                    "priority": "P1",
                    "category": "performance",
                    "prerequisites": ["System under normal load"],
                    "steps": [
                        "Start performance monitoring",
                        "Execute login flow",
                        "Measure response time"
                    ],
                    "expected_results": [
                        "Login completes within 2 seconds",
                        "No system degradation"
                    ],
                    "test_data": {
                        "expected_response_time": "2s",
                        "concurrent_users": 100
                    }
                },
                {
                    "name": "Integration - SSO Login",
                    "description": "Verify Single Sign-On integration",
                    "priority": "P1",
                    "category": "integration",
                    "prerequisites": ["SSO configured", "Valid SSO account"],
                    "steps": [
                        "Click SSO login button",
                        "Complete SSO flow",
                        "Verify return to application"
                    ],
                    "expected_results": [
                        "SSO flow successful",
                        "User authenticated",
                        "Correct permissions applied"
                    ],
                    "test_data": {
                        "sso_provider": "Google",
                        "sso_email": "user@gmail.com"
                    }
                },
                {
                    "name": "Accessibility - Screen Reader",
                    "description": "Verify login form accessibility",
                    "priority": "P2",
                    "category": "accessibility",
                    "prerequisites": ["Screen reader enabled"],
                    "steps": [
                        "Navigate with screen reader",
                        "Complete login form",
                        "Verify error messages"
                    ],
                    "expected_results": [
                        "All elements properly labeled",
                        "Error messages read correctly",
                        "WCAG 2.1 compliance"
                    ],
                    "test_data": {
                        "screen_reader": "NVDA",
                        "wcag_level": "AA"
                    }
                },
                {
                    "name": "Recovery - Password Reset",
                    "description": "Verify password reset flow",
                    "priority": "P1",
                    "category": "functional",
                    "prerequisites": ["User account exists"],
                    "steps": [
                        "Click forgot password",
                        "Enter email",
                        "Complete reset flow"
                    ],
                    "expected_results": [
                        "Reset email sent",
                        "Password updated",
                        "Can login with new password"
                    ],
                    "test_data": {
                        "email": "user@example.com",
                        "new_password": "NewPass123!"
                    }
                }
            ]
            
            return type('MockResponse', (), {
                'choices': [
                    type('MockChoice', (), {
                        'message': type('MockMessage', (), {
                            'content': json.dumps({"test_cases": test_cases})
                        })
                    })
                ]
            })

def load_config(config_path: str) -> Dict:
    """Load configuration from YAML file"""
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    
    try:
        # Clear any cached data
        if hasattr(load_config, 'cache'):
            delattr(load_config, 'cache')
        
        logger.info(f"Loading configuration from {config_path}")
        with open(config_path, 'r', encoding='utf-8') as file:
            config = yaml.safe_load(file)
            
        if config is None:
            raise ValueError(f"Empty or invalid YAML file: {config_path}")
            
        # Validate required sections
        required_sections = ['ai', 'features', 'models']
        missing_sections = [section for section in required_sections if section not in config]
        if missing_sections:
            raise ValueError(f"Missing required sections in config.yaml: {', '.join(missing_sections)}")
        
        # Log the loaded configuration
        logger.info("Configuration loaded successfully")
        logger.info(f"AI Provider: {config.get('ai', {}).get('provider', 'Not configured')}")
        logger.info(f"Models: {config.get('ai', {}).get('models', {})}")
        
        return config
    except yaml.YAMLError as e:
        logger.error(f"Error parsing YAML file: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error loading configuration: {str(e)}")
        raise

def validate_config(config: Dict) -> bool:
    """Validate configuration file"""
    required_keys = ['jira', 'openai', 'environments', 'test', 'features']
    
    try:
        # Check for required sections
        for key in required_keys:
            if key not in config:
                logger.error(f"Missing required configuration section: {key}")
                return False

        # Validate OpenAI configuration if enabled
        if config['features']['openai_integration']:
            if not config['openai'].get('api_key'):
                logger.error("OpenAI API key is required when OpenAI integration is enabled")
                return False

        # Validate Jira configuration if enabled
        if config['features']['jira_integration']:
            jira_config = config['jira']
            required_jira_keys = ['server', 'email', 'api_token', 'project_key']
            for key in required_jira_keys:
                if not jira_config.get(key):
                    logger.error(f"Missing required Jira configuration: {key}")
                    return False

        return True
    except Exception as e:
        logger.error(f"Error validating configuration: {str(e)}")
        return False

def main():
    try:
        # Load configuration
        config = load_config('config.yaml')
        
        # Validate configuration
        if not validate_config(config):
            logger.error("Invalid configuration. Please check config.yaml")
            return

        # Initialize the AI Testing Agent
        agent = TestingAIAgent(config)
        
        # Example usage
        epic_key = 'PROJ-123'
        environments = config['environments']
        
        # Execute the workflow
        user_stories = agent.extract_user_stories(epic_key)
        if not user_stories:
            logger.error("No user stories found")
            return

        logger.info(f"Found {len(user_stories)} user stories")
        
        all_test_results = {}
        
        for story in user_stories:
            test_cases = agent.generate_test_cases(story)
            for test_case in test_cases:
                test_case.playwright_script = agent.generate_playwright_script(test_case)
            
            test_results = agent.execute_tests(test_cases, environments)
            all_test_results.update(test_results)
        
        # Create Jira issues for failures
        if config['features']['jira_integration']:
            agent.create_jira_issues(all_test_results, epic_key)

    except Exception as e:
        logger.error(f"An error occurred: {str(e)}")

if __name__ == "__main__":
    main() 