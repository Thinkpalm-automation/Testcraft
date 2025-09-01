import streamlit as st
import yaml
from hello import TestingAIAgent, load_config, UserStory
from prd_parser import PRDParser
import json
from typing import List

def load_test_categories():
    return {
        "Functional": "Create test cases that verify the core functionality works as expected",
        "Boundary": "Create test cases for input boundaries and limit conditions",
        "Edge Cases": "Create test cases for extreme and unusual scenarios",
        "Usability": "Create test cases focusing on user experience and interface",
        "Performance": "Create test cases for performance metrics and load handling",
        "Security": "Create test cases for security vulnerabilities and access control",
        "Integration": "Create test cases for integration points between components"
    }

def create_test_prompt(category: str, base_prompt: str) -> str:
    category_prompts = {
        "Functional": "Focus on core functionality verification. ",
        "Boundary": "Focus on boundary conditions and input limits. ",
        "Edge Cases": "Focus on extreme and corner cases. ",
        "Usability": "Focus on user experience and interface testing. ",
        "Performance": "Focus on performance metrics and load testing. ",
        "Security": "Focus on security aspects and vulnerabilities. ",
        "Integration": "Focus on integration points and data flow. "
    }
    return category_prompts[category] + base_prompt

def parse_prd_to_user_stories(prd_content: str, format_type: str) -> List[UserStory]:
    """Convert PRD content to UserStory objects"""
    parser = PRDParser()
    if format_type == "Markdown":
        features = parser.parse_markdown(prd_content)
    else:
        features = parser.parse_text(prd_content)
    
    user_stories = []
    for feature in features:
        # Create a user story for each feature
        story = UserStory(
            id=f"PRD-{len(user_stories) + 1}",
            description=f"{feature.title}\n\n{feature.description}",
            acceptance_criteria=feature.acceptance_criteria
        )
        user_stories.append(story)
        
        # Create user stories from the feature's user stories
        for idx, user_story in enumerate(feature.user_stories):
            story = UserStory(
                id=f"PRD-{len(user_stories) + 1}",
                description=user_story,
                acceptance_criteria=[]  # You might want to parse these from the story text
            )
            user_stories.append(story)
    
    return user_stories

def main():
    st.set_page_config(page_title="AI Test Generator", layout="wide")
    st.title("AI Test Case Generator and Executor")

    # Load configuration
    try:
        config = load_config('config.yaml')
    except Exception as e:
        st.error(f"Error loading configuration: {str(e)}")
        return

    # Sidebar for configuration
    with st.sidebar:
        st.header("Configuration")
        
        # Input Source Selection
        input_source = st.radio(
            "Select Input Source",
            ["Jira", "PRD"],
            help="Choose where to get the requirements from"
        )
        
        # Test Framework Selection
        framework = st.selectbox(
            "Select Test Framework",
            ["Playwright", "Selenium"],
            help="Choose the testing framework to use"
        )
        
        # Programming Language Selection
        language = st.selectbox(
            "Select Programming Language",
            ["Python", "Java"],
            help="Choose the programming language for test scripts"
        )
        
        # Environment Selection
        selected_envs = st.multiselect(
            "Select Test Environments",
            config['environments'],
            default=config['environments'][0],
            help="Choose environments to run tests in"
        )

    # Main content area
    col1, col2 = st.columns([1, 1])

    with col1:
        st.header("Test Generation")
        
        if input_source == "Jira":
            # Epic Link Input
            epic_link = st.text_input(
                "Jira Epic Link",
                help="Enter the Jira Epic key (e.g., PROJ-123)"
            )
        else:
            # PRD Input
            st.subheader("PRD Input")
            prd_format = st.selectbox(
                "PRD Format",
                ["Markdown", "Plain Text"],
                help="Select the format of your PRD"
            )
            
            prd_content = st.text_area(
                "Paste your PRD content here",
                height=300,
                help="Paste the PRD content in the selected format"
            )
            
            if prd_content:
                st.info("PRD Preview")
                with st.expander("View Parsed Features"):
                    parser = PRDParser()
                    features = parser.parse_markdown(prd_content) if prd_format == "Markdown" else parser.parse_text(prd_content)
                    for feature in features:
                        st.write(f"**Feature:** {feature.title}")
                        st.write("Description:", feature.description)
                        if feature.acceptance_criteria:
                            st.write("Acceptance Criteria:")
                            for ac in feature.acceptance_criteria:
                                st.write(f"- {ac}")
                        if feature.user_stories:
                            st.write("User Stories:")
                            for story in feature.user_stories:
                                st.write(f"- {story}")
                        st.write("---")

        # Test Categories
        st.subheader("Test Categories")
        categories = load_test_categories()
        selected_categories = st.multiselect(
            "Select Test Categories",
            list(categories.keys()),
            help="Choose the types of test cases to generate"
        )

        if st.button("Generate Test Cases"):
            try:
                with st.spinner("Generating test cases..."):
                    agent = TestingAIAgent(config)
                    
                    # Get user stories based on input source
                    if input_source == "Jira":
                        if not epic_link:
                            st.error("Please enter an Epic Link")
                            return
                        user_stories = agent.extract_user_stories(epic_link)
                    else:
                        if not prd_content:
                            st.error("Please enter PRD content")
                            return
                        user_stories = parse_prd_to_user_stories(prd_content, prd_format)
                    
                    if not user_stories:
                        st.error("No user stories found")
                        return

                    # Store generated test cases in session state
                    if 'test_cases' not in st.session_state:
                        st.session_state.test_cases = {}

                    for category in selected_categories:
                        for story in user_stories:
                            modified_prompt = create_test_prompt(category, story.description)
                            test_cases = agent.generate_test_cases(story)
                            st.session_state.test_cases[category] = test_cases

                    st.success("Test cases generated successfully!")

            except Exception as e:
                st.error(f"Error generating test cases: {str(e)}")

    with col2:
        st.header("Generated Tests")
        
        if 'test_cases' in st.session_state:
            for category, tests in st.session_state.test_cases.items():
                with st.expander(f"{category} Test Cases"):
                    for test in tests:
                        st.write(f"**Test Name:** {test.name}")
                        st.write("**Steps:**")
                        for step in test.steps:
                            st.write(f"- {step}")
                        st.write("**Expected Results:**")
                        for result in test.expected_results:
                            st.write(f"- {result}")
                        
                        if st.button(f"Generate {framework} Script", key=f"{test.name}_{category}"):
                            with st.spinner("Generating test script..."):
                                script = agent.generate_playwright_script(test)
                                st.code(script, language="python" if language == "Python" else "java")

        # Test Execution Section
        st.header("Test Execution")
        
        # Add filters for manual execution
        col1, col2 = st.columns(2)
        with col1:
            selected_categories = st.multiselect(
                "Select Test Categories",
                list(st.session_state.test_cases.keys()) if 'test_cases' in st.session_state else [],
                help="Choose which categories of tests to execute"
            )
        
        with col2:
            selected_priorities = st.multiselect(
                "Select Priority Levels",
                ["P0", "P1", "P2"],
                default=["P0"],
                help="P0: Critical, P1: Important, P2: Nice to have"
            )
        
        # Filter test cases based on selection
        filtered_test_cases = {}
        if 'test_cases' in st.session_state:
            for category, tests in st.session_state.test_cases.items():
                if not selected_categories or category in selected_categories:
                    filtered_tests = [
                        test for test in tests 
                        if test.priority in selected_priorities
                    ]
                    if filtered_tests:
                        filtered_test_cases[category] = filtered_tests
        
        # Display filtered test cases
        if filtered_test_cases:
            st.subheader("Selected Test Cases")
            for category, tests in filtered_test_cases.items():
                with st.expander(f"{category} ({len(tests)} tests)"):
                    for test in tests:
                        st.markdown(f"""
                        **{test.name}** ({test.priority})
                        - Description: {test.description}
                        - Steps: {len(test.steps)}
                        - Expected Results: {len(test.expected_results)}
                        """)
            
            # Add run button for manual execution
            if st.button("Run Selected Tests", type="primary"):
                if not selected_envs:
                    st.error("Please select at least one environment")
                    return
                
                try:
                    with st.spinner("Executing selected tests..."):
                        agent = TestingAIAgent(config)
                        all_test_results = {}
                        
                        for category, test_cases in filtered_test_cases.items():
                            results = agent.execute_tests(test_cases, selected_envs)
                            all_test_results[category] = results
                        
                        # Display results
                        st.subheader("Test Results")
                        for category, results in all_test_results.items():
                            with st.expander(f"{category} Results"):
                                st.json(results)
                        
                        # Create Jira issues for failures
                        if epic_link:
                            agent.create_jira_issues(all_test_results, epic_link)
                        st.success("Test execution completed!")
                
                except Exception as e:
                    st.error(f"Error executing tests: {str(e)}")
        else:
            st.warning("No test cases match the selected filters.")

if __name__ == "__main__":
    main() 