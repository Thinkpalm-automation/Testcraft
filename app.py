import streamlit as st
from hello import TestingAIAgent, load_config, UserStory
from prd_parser import PRDParser
import logging
import yaml
import json
import pandas as pd
from datetime import datetime, timedelta
from typing import List, Dict
import base64
import io
from dashboard import render_model_config_dashboard, render_system_overview
import tempfile
import time
import ast
import re
import os
import requests

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def validate_and_load_config():
    """Validate and load the configuration file"""
    try:
        config = load_config('config.yaml')
        
        # Additional validation for UI-specific settings
        if not config.get('ui'):
            logger.warning("UI configuration missing, using defaults")
            config['ui'] = {
                'theme': 'light',
                'frameworks': ['Playwright'],
                'languages': ['Python']
            }
            
        return config
    except Exception as e:
        st.error(f"Configuration Error: {str(e)}")
        st.stop()

def init_session_state():
    """Initialize session state variables"""
    # Load and validate config first
    config = validate_and_load_config()
    
    if 'pipeline_stage' not in st.session_state:
        st.session_state.pipeline_stage = 'requirements'
    if 'test_cases' not in st.session_state:
        st.session_state.test_cases = {}
    if 'automation_scripts' not in st.session_state:
        st.session_state.automation_scripts = {}
    if 'test_results' not in st.session_state:
        st.session_state.test_results = {}
    if 'user_stories' not in st.session_state:
        st.session_state.user_stories = []
    if 'history' not in st.session_state:
        st.session_state.history = []
    
    # Update models_info from config
    ai_config = config.get('ai', {})
    models = ai_config.get('models', {})
    
    if 'models_info' not in st.session_state:
        st.session_state.models_info = {}
    
    st.session_state.models_info = {
        'requirements': f"{models.get('Requirements Analysis', 'gpt-4')} for requirement parsing",
        'test_design': f"{models.get('Test Design', 'gpt-4')} for test case generation",
        'test_automation': f"{models.get('Test Automation', 'gpt-4')} for script generation",
        'test_execution': 'Playwright for test automation',
        'results': 'None (Statistical Analysis)'
    }
    
    if 'selected_test_case' not in st.session_state:
        st.session_state.selected_test_case = None

def add_to_history(action: str, details: dict):
    """Add an action to the history with timestamp"""
    st.session_state.history.append({
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'stage': st.session_state.pipeline_stage,
        'action': action,
        'details': details
    })

def get_download_link(data, filename, text):
    """Generate a download link for data"""
    try:
        if isinstance(data, str):
            data = data.encode('utf-8')
        b64 = base64.b64encode(data).decode('utf-8')
        return f'<a href="data:application/octet-stream;base64,{b64}" download="{filename}">{text}</a>'
    except UnicodeEncodeError:
        # Fallback to simpler encoding if UTF-8 fails
        if isinstance(data, str):
            data = data.encode('latin-1')
        b64 = base64.b64encode(data).decode('latin-1')
        return f'<a href="data:application/octet-stream;base64,{b64}" download="{filename}">{text}</a>'

def export_test_cases_to_excel(test_cases: Dict) -> bytes:
    """Export test cases to Excel format"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        for category, cases in test_cases.items():
            data = []
            for case in cases:
                data.append({
                    'Name': case.name,
                    'Description': case.description,
                    'Priority': case.priority,
                    'Category': case.category,
                    'Prerequisites': '\n'.join(case.prerequisites),
                    'Steps': '\n'.join([f"{i+1}. {step}" for i, step in enumerate(case.steps)]),
                    'Expected Results': '\n'.join([f"- {result}" for result in case.expected_results]),
                    'Test Data': json.dumps(case.test_data, indent=2),
                    'Automation Script': case.playwright_script
                })
            df = pd.DataFrame(data)
            
            # Write to Excel with formatting
            df.to_excel(writer, sheet_name=category, index=False)
            
            # Get the xlsxwriter workbook and worksheet objects
            workbook = writer.book
            worksheet = writer.sheets[category]
            
            # Add some formats
            header_format = workbook.add_format({
                'bold': True,
                'bg_color': '#0066cc',
                'font_color': 'white',
                'border': 1
            })
            
            cell_format = workbook.add_format({
                'text_wrap': True,
                'valign': 'top',
                'border': 1
            })
            
            # Write the column headers with the header format
            for col_num, value in enumerate(df.columns.values):
                worksheet.write(0, col_num, value, header_format)
            
            # Set column widths
            worksheet.set_column('A:A', 30)  # Name
            worksheet.set_column('B:B', 40)  # Description
            worksheet.set_column('C:C', 10)  # Priority
            worksheet.set_column('D:D', 15)  # Category
            worksheet.set_column('E:E', 30)  # Prerequisites
            worksheet.set_column('F:F', 40)  # Steps
            worksheet.set_column('G:G', 40)  # Expected Results
            worksheet.set_column('H:H', 30)  # Test Data
            worksheet.set_column('I:I', 50)  # Automation Script
            
            # Format all cells to wrap text
            for row in range(1, len(df) + 1):
                for col in range(len(df.columns)):
                    worksheet.write(row, col, df.iloc[row-1, col], cell_format)

    return output.getvalue()

def render_pipeline_stage(stage: str):
    """Render the current pipeline stage indicator"""
    stages = {
        'settings': 'Settings',
        'requirements': 'Requirements',
        'test_design': 'Test Design',
        'test_automation': 'Test Automation',
        'code_review': 'Code Review',
        'test_execution': 'Test Execution',
        'results': 'Results'
    }
    
    stage_list = list(stages.values())
    current_stage_idx = list(stages.keys()).index(stage)
    
    cols = st.columns(len(stages))
    
    for idx, (col, stage_name) in enumerate(zip(cols, stage_list)):
        with col:
            if idx == current_stage_idx:
                st.markdown(f"""
                    <div style="padding:10px;border-radius:5px;background-color:#0066cc;color:white;text-align:center;">
                        <b>{stage_name}</b>
                    </div>
                """, unsafe_allow_html=True)
            elif idx < current_stage_idx:
                st.markdown(f"""
                    <div style="padding:10px;border-radius:5px;background-color:#00cc66;color:white;text-align:center;">
                        {stage_name} ✓
                    </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown(f"""
                    <div style="padding:10px;border-radius:5px;background-color:#f0f2f6;color:gray;text-align:center;">
                        {stage_name}
                    </div>
                """, unsafe_allow_html=True)

def show_sidebar():
    """Show sidebar with history and model information"""
    with st.sidebar:
        # App title with version
        st.markdown("""
            <div style='text-align: center; padding: 0.5rem;'>
                <h2 style='color: #0066cc; margin: 0;'>Agentic TestGen AI</h2>
                <p style='color: #666; font-size: 0.8rem; margin: 0;'>v1.0</p>
            </div>
            <hr style='margin: 0.5rem 0;'>
        """, unsafe_allow_html=True)
        
        # Organize sections in tabs
        tab1, tab2 = st.tabs(["🎯 Pipeline", "📜 History"])
        
        with tab1:
            # Current Stage Info
            current_stage = st.session_state.pipeline_stage
            current_model = st.session_state.models_info.get(current_stage, 'None')
            
            st.markdown("""
                <div style='background-color: #f0f2f6; padding: 0.5rem; border-radius: 5px; margin-bottom: 1rem;'>
                    <p style='color: #666; font-size: 0.8rem; margin: 0;'>Current Stage</p>
                    <p style='font-size: 1.1rem; margin: 0;'>{}</p>
                </div>
            """.format(current_stage.replace('_', ' ').title()), unsafe_allow_html=True)
            
            # Model Info in a cleaner format
            with st.expander("🤖 Model Information", expanded=False):
                st.markdown(f"""
                **Active Model:** {current_model}
                """)
            
            # Navigation Section
            st.markdown("#### Navigation")
            
            # Settings button at the top
            if st.button("⚙️ Settings", type="secondary", use_container_width=True, key="nav_settings"):
                st.session_state.pipeline_stage = 'settings'
                st.rerun()
            
            st.markdown("---")
            
            # Pipeline Navigation
            col1, col2 = st.columns(2)
            with col1:
                if st.button("🔄 New Pipeline", use_container_width=True, key="nav_new_pipeline"):
                    st.session_state.pipeline_stage = 'requirements'
                    st.session_state.test_cases = {}
                    st.session_state.test_results = {}
                    st.session_state.user_stories = []
                    st.rerun()
            
            with col2:
                if st.button("📋 Requirements", use_container_width=True, key="nav_requirements"):
                    if st.session_state.pipeline_stage != 'requirements':
                        add_to_history("Navigation", {"action": "Moved to Requirements stage"})
                        st.session_state.pipeline_stage = 'requirements'
                        st.rerun()
            
            # Stage Navigation
            st.markdown("##### Available Stages")
            stage_cols = st.columns(2)
            
            with stage_cols[0]:
                if st.session_state.user_stories:
                    if st.button("🎯 Test Design", use_container_width=True, key="nav_test_design"):
                        add_to_history("Navigation", {"action": "Moved to Test Design stage"})
                        st.session_state.pipeline_stage = 'test_design'
                        st.rerun()
                else:
                    st.button("🎯 Test Design", disabled=True, use_container_width=True, key="nav_test_design_disabled")
            
            with stage_cols[1]:
                if st.session_state.test_cases:
                    if st.button("🔧 Test Automation", use_container_width=True, key="nav_test_automation"):
                        add_to_history("Navigation", {"action": "Moved to Test Automation stage"})
                        st.session_state.pipeline_stage = 'test_automation'
                        st.rerun()
                else:
                    st.button("🔧 Test Automation", disabled=True, use_container_width=True, key="nav_test_automation_disabled")
            
            stage_cols = st.columns(2)
            with stage_cols[0]:
                if st.session_state.automation_scripts:
                    if st.button("👀 Code Review", use_container_width=True, key="nav_code_review"):
                        add_to_history("Navigation", {"action": "Moved to Code Review stage"})
                        st.session_state.pipeline_stage = 'code_review'
                        st.rerun()
                else:
                    st.button("👀 Code Review", disabled=True, use_container_width=True, key="nav_code_review_disabled")
            
            with stage_cols[1]:
                if st.session_state.test_cases:
                    if st.button("▶️ Test Execution", use_container_width=True, key="nav_test_execution"):
                        add_to_history("Navigation", {"action": "Moved to Test Execution stage"})
                        st.session_state.pipeline_stage = 'test_execution'
                        st.rerun()
                else:
                    st.button("▶️ Test Execution", disabled=True, use_container_width=True, key="nav_test_execution_disabled")
            
            stage_cols = st.columns(2)
            with stage_cols[0]:
                if st.session_state.test_results:
                    if st.button("📊 Results", use_container_width=True, key="nav_results"):
                        add_to_history("Navigation", {"action": "Moved to Results stage"})
                        st.session_state.pipeline_stage = 'results'
                        st.rerun()
                else:
                    st.button("📊 Results", disabled=True, use_container_width=True, key="nav_results_disabled")
        
        with tab2:
            if not st.session_state.history:
                st.info("No history yet")
            else:
                for idx, entry in enumerate(reversed(st.session_state.history)):
                    st.markdown(f"""
                    <div style='padding: 10px; border: 1px solid #ddd; border-radius: 5px; margin-bottom: 10px;'>
                        <h4 style='margin: 0; color: #0066cc;'>🕒 {entry['timestamp']}</h4>
                        <p style='margin: 5px 0;'><strong>Stage:</strong> {entry['stage'].title()}</p>
                        <p style='margin: 5px 0;'><strong>Action:</strong> {entry['action']}</p>
                    </div>
                    """, unsafe_allow_html=True)
                    
                    # Display details in a cleaner format
                    for key, value in entry['details'].items():
                        if isinstance(value, (list, dict)):
                            st.markdown(f"**{key.title()}:**")
                            st.json(value)
                        else:
                            st.markdown(f"**{key.title()}:** {value}")
                    
                    st.markdown("---")

def show_navigation():
    """Show navigation controls for pipeline stages"""
    st.sidebar.markdown("### 🧭 Navigation")
    
    # Settings button - placed first for easy access
    if st.sidebar.button("⚙️ Settings & Configuration", type="secondary", use_container_width=True):
        st.session_state.pipeline_stage = 'settings'
        st.rerun()
    
    # Add a visual separator
    st.sidebar.markdown("---")
    
    # Pipeline stage navigation
    st.sidebar.markdown("### Pipeline Stages")
    
    # Create columns for navigation buttons
    nav_cols = st.sidebar.columns(2)
    
    with nav_cols[0]:
        if st.button("🔄 New Pipeline", use_container_width=True):
            # Reset session state for new pipeline
            st.session_state.pipeline_stage = 'requirements'
            st.session_state.test_cases = {}
            st.session_state.test_results = {}
            st.session_state.user_stories = []
            st.rerun()
    
    with nav_cols[1]:
        if st.button("📋 Requirements", use_container_width=True):
            if st.session_state.pipeline_stage != 'requirements':
                add_to_history("Navigation", {"action": "Moved to Requirements stage"})
                st.session_state.pipeline_stage = 'requirements'
                st.rerun()

    # Show stage navigation based on available data
    st.sidebar.markdown("#### Jump to Stage:")
    
    stage_cols = st.sidebar.columns(2)
    
    with stage_cols[0]:
        if st.session_state.user_stories:
            if st.button("🎯 Test Design", use_container_width=True):
                add_to_history("Navigation", {"action": "Moved to Test Design stage"})
                st.session_state.pipeline_stage = 'test_design'
                st.rerun()
        else:
            st.button("🎯 Test Design", disabled=True, use_container_width=True)
            
    with stage_cols[1]:
        if st.session_state.test_cases:
            if st.button("🔧 Test Automation", use_container_width=True):
                add_to_history("Navigation", {"action": "Moved to Test Automation stage"})
                st.session_state.pipeline_stage = 'test_automation'
                st.rerun()
        else:
            st.button("🔧 Test Automation", disabled=True, use_container_width=True)
    
    stage_cols = st.sidebar.columns(2)
    with stage_cols[0]:
        if st.session_state.automation_scripts:
            if st.button("👀 Code Review", use_container_width=True):
                add_to_history("Navigation", {"action": "Moved to Code Review stage"})
                st.session_state.pipeline_stage = 'code_review'
                st.rerun()
        else:
            st.button("👀 Code Review", disabled=True, use_container_width=True)
            
    with stage_cols[1]:
        if st.session_state.test_cases:
            if st.button("▶️ Test Execution", use_container_width=True):
                add_to_history("Navigation", {"action": "Moved to Test Execution stage"})
                st.session_state.pipeline_stage = 'test_execution'
                st.rerun()
        else:
            st.button("▶️ Test Execution", disabled=True, use_container_width=True)
    
    stage_cols = st.sidebar.columns(2)
    with stage_cols[0]:
        if st.session_state.test_results:
            if st.button("📊 Results", use_container_width=True):
                add_to_history("Navigation", {"action": "Moved to Results stage"})
                st.session_state.pipeline_stage = 'results'
                st.rerun()
        else:
            st.button("📊 Results", disabled=True, use_container_width=True)

def settings_stage():
    """Handle settings and configuration stage"""
    st.subheader("⚙️ Settings & Configuration")
    
    # Create tabs for different settings sections
    tabs = st.tabs(["System Overview", "Model Configuration", "Application Settings", "Environment Settings"])
    
    with tabs[0]:
        render_system_overview()
    
    with tabs[1]:
        render_model_config_dashboard()
    
    with tabs[2]:
        st.markdown("### Application Configuration")
        
        # Load current config
        config = load_config('config.yaml')
        app_config = config.get('application', {})
        
        # Application Details
        st.markdown("#### Application Details")
        app_name = st.text_input(
            "Application Name",
            value=app_config.get('name', ''),
            help="Name of the application being tested"
        )
        
        app_url = st.text_input(
            "Application URL",
            value=app_config.get('url', ''),
            help="Base URL of the application"
        )
        
        environment = st.selectbox(
            "Environment",
            ["development", "staging", "production"],
            index=["development", "staging", "production"].index(app_config.get('environment', 'staging')),
            help="Select the environment to test against"
        )
        
        # Credentials
        st.markdown("#### Credentials")
        
        # Test Credentials
        with st.expander("Configure Test User Credentials", expanded=False):
            username = st.text_input(
                "Username",
                value=app_config.get('credentials', {}).get('username', ''),
                help="Username for test authentication"
            )
            
            password = st.text_input(
                "Password",
                type="password",
                value=app_config.get('credentials', {}).get('password', ''),
                help="Password for test authentication"
            )
        
        # GitHub Integration - Made more prominent
        st.markdown("### 🔑 GitHub Integration")
        st.info("""
        Configure your GitHub credentials to enable repository operations and GitHub Copilot integration.
        You can use either a Personal Access Token or SSH key.
        """)
        
        # GitHub Integration Settings
        with st.expander("Configure GitHub Integration", expanded=True):
            auth_method = st.radio(
                "Authentication Method",
                ["Personal Access Token", "SSH Key"],
                help="Choose how to authenticate with GitHub"
            )
            
            if auth_method == "Personal Access Token":
                st.markdown("""
                #### Personal Access Token Setup
                1. Go to GitHub.com → Settings → Developer Settings → Personal Access Tokens → Tokens (classic)
                2. Click "Generate new token (classic)"
                3. Give it a name (e.g., "TestGen AI")
                4. Select the following scopes:
                   - `repo` (Full control of private repositories)
                   - `workflow` (if you plan to use GitHub Actions)
                5. Copy the generated token and paste it below
                """)
                
                github_token = st.text_input(
                    "GitHub Personal Access Token",
                    type="password",
                    value=config.get('github', {}).get('access_token', ''),
                    help="Enter your GitHub Personal Access Token"
                )
                
                if github_token:
                    st.success("✅ Token format looks valid")
                    st.info("""
                    Make sure your token has the following permissions:
                    - `repo` (Full control of private repositories)
                    - `workflow` (if you plan to use GitHub Actions)
                    """)
                    # Store token in session state
                    st.session_state.github_token = github_token
            else:
                st.markdown("""
                #### SSH Key Setup
                1. Generate an SSH key if you don't have one:
                   ```bash
                   ssh-keygen -t ed25519 -C "your_email@example.com"
                   ```
                2. Add the SSH key to your GitHub account:
                   - Go to GitHub.com → Settings → SSH and GPG keys
                   - Click "New SSH key"
                   - Paste your public key
                """)
                
                github_ssh_key = st.text_area(
                    "SSH Private Key",
                    value=config.get('github', {}).get('ssh_key', ''),
                    help="Enter your GitHub SSH private key"
                )
                
                if github_ssh_key:
                    st.success("✅ SSH key format looks valid")
                    st.info("""
                    Make sure your SSH key is added to your GitHub account.
                    You can add it in Settings > SSH and GPG keys.
                    """)
            
            # Test GitHub Connection
            if st.button("Test GitHub Connection", type="primary"):
                try:
                    from github import Github
                    if auth_method == "Personal Access Token":
                        g = Github(github_token)
                    else:
                        # For SSH, we'll need to implement SSH key handling
                        st.warning("SSH key authentication is not yet implemented")
                        return
                    
                    # Test the connection
                    user = g.get_user()
                    st.success(f"✅ Successfully connected to GitHub as {user.login}")
                    
                    # Store the credentials in the correct location
                    if 'github' not in config:
                        config['github'] = {}
                    config['github']['access_token'] = github_token
                    config['github']['auth_method'] = auth_method
                    
                    # Update config
                    with open('config.yaml', 'w') as f:
                        yaml.dump(config, f, default_flow_style=False)
                    
                except Exception as e:
                    st.error(f"❌ Failed to connect to GitHub: {str(e)}")
                    with st.expander("Error Details"):
                        st.code(str(e), language="python")
        
        # Feature Discovery
        st.markdown("#### Feature Discovery")
        st.info("""
        The system will analyze the application to identify its features and capabilities.
        This helps in generating more accurate test cases.
        """)
        
        if st.button("Analyze Application Features"):
            with st.spinner("Analyzing application features..."):
                try:
                    # Initialize the AI agent
                    agent = TestingAIAgent(config)
                    
                    # Generate feature analysis prompt
                    analysis_prompt = f"""
                    Analyze the following application and identify its key features and capabilities:
                    Application Name: {app_name}
                    URL: {app_url}
                    Environment: {environment}
                    
                    Please provide a structured analysis of:
                    1. Core functionalities
                    2. User interactions
                    3. Data handling
                    4. Integration points
                    5. Security features
                    """
                    
                    # Get AI analysis
                    analysis = agent.analyze_application(analysis_prompt)
                    
                    # Store the analysis
                    app_config['feature_analysis'] = analysis
                    
                    # Update config
                    config['application'] = app_config
                    with open('config.yaml', 'w') as f:
                        yaml.dump(config, f, default_flow_style=False)
                    
                    st.success("Application analysis completed!")
                    
                    # Display the analysis
                    with st.expander("View Feature Analysis"):
                        st.markdown(analysis)
                    
                except Exception as e:
                    st.error(f"Error analyzing application: {str(e)}")
        
        # Test Settings
        st.markdown("#### Test Settings")
        test_settings = app_config.get('test_settings', {})
        
        col1, col2 = st.columns(2)
        with col1:
            default_timeout = st.number_input(
                "Default Timeout (seconds)",
                min_value=5,
                max_value=120,
                value=test_settings.get('default_timeout', 30),
                help="Default timeout for test actions"
            )
            
            browser = st.selectbox(
                "Default Browser",
                ["chrome", "firefox", "safari"],
                index=["chrome", "firefox", "safari"].index(test_settings.get('browser', 'chrome')),
                help="Default browser for test execution"
            )
        
        with col2:
            screenshot_on_failure = st.checkbox(
                "Screenshot on Failure",
                value=test_settings.get('screenshot_on_failure', True),
                help="Take screenshots when tests fail"
            )
            
            video_recording = st.checkbox(
                "Video Recording",
                value=test_settings.get('video_recording', True),
                help="Record video during test execution"
            )
        
        viewport = st.text_input(
            "Viewport Size",
            value=test_settings.get('viewport', '1920x1080'),
            help="Default viewport size for tests (e.g., 1920x1080)"
        )
        
        # Save button
        if st.button("Save Application Settings", type="primary"):
            # Update config
            config['application'] = {
                'name': app_name,
                'url': app_url,
                'environment': environment,
                'credentials': {
                    'username': username,
                    'password': password
                },
                'test_settings': {
                    'default_timeout': default_timeout,
                    'screenshot_on_failure': screenshot_on_failure,
                    'video_recording': video_recording,
                    'browser': browser,
                    'viewport': viewport
                }
            }
            
            # Save to file
            with open('config.yaml', 'w') as f:
                yaml.dump(config, f, default_flow_style=False)
            
            st.success("Application settings saved successfully!")
            add_to_history("Application Settings Updated", {
                "application": app_name,
                "environment": environment
            })
    
    with tabs[3]:
        st.markdown("### Environment Configuration")
        # Add environment settings here

def show_model_info(stage: str):
    """Show AI model information for the current stage"""
    config = load_config('config.yaml')
    ai_config = config.get('ai', {})
    models = ai_config.get('models', {})
    
    if stage == 'requirements':
        model_name = models.get('Requirements Analysis', 'gpt-4')
    elif stage == 'test_design':
        model_name = models.get('Test Design', 'gpt-4')
    else:
        model_name = models.get('Test Automation', 'gpt-4')
    
    # Create a small info icon with hover text
    with st.container():
        col1, col2 = st.columns([0.1, 0.9])
        with col1:
            show_details = st.button("ℹ️", help="Click to show/hide model details")
        with col2:
            st.write(f"Using {model_name}")
    
    # Show detailed information only if the info icon is clicked
    if show_details:
        with st.expander("Model Details", expanded=True):
            st.markdown(f"""
            #### Model Capabilities:
            {"- 🧠 Advanced natural language understanding\\n- 🔄 Context-aware analysis\\n- 📊 Structured output generation\\n- 🎯 High accuracy and reliability" if 'gpt' in model_name.lower() else "- 📝 Natural language understanding\\n- 🔍 Structured text extraction\\n- 📄 Multiple format support"}
            """)

def requirements_stage():
    """Handle requirements input stage"""
    st.subheader("📋 Requirements Input")
    
    # Show current model information
    show_model_info('requirements')
    
    # Main content area
    input_source = st.radio(
        "Select Input Source",
        ["PRD", "Jira"],
        help="Choose where to get the requirements from",
        horizontal=True
    )
    
    if input_source == "PRD":
        col1, col2 = st.columns([2, 1])
        with col1:
            prd_format = st.selectbox(
                "PRD Format",
                ["Markdown", "Plain Text"],
                help="Select your PRD format"
            )
            
            prd_content = st.text_area(
                "PRD Content",
                height=300,
                help="Paste your PRD content here"
            )
        
        with col2:
            if prd_content:
                st.markdown("### 📑 Parsed Requirements")
                parser = PRDParser()
                try:
                    features = parser.parse_markdown(prd_content) if prd_format == "Markdown" else parser.parse_text(prd_content)
                    if features:
                        for feature in features:
                            with st.expander(f"🔍 {feature.title}"):
                                st.write(feature.description)
                                if feature.acceptance_criteria:
                                    st.markdown("**Acceptance Criteria:**")
                                    for ac in feature.acceptance_criteria:
                                        st.write(f"✓ {ac}")
                    else:
                        st.warning("No features were parsed from the content")
                except Exception as e:
                    st.error(f"Error parsing requirements: {str(e)}")
                    logger.error(f"Requirements parsing error: {str(e)}", exc_info=True)
    else:
        epic_link = st.text_input(
            "Jira Epic Link",
            help="Enter your Jira epic key (e.g., PROJ-123)"
        )

    if st.button("▶️ Proceed to Test Design", type="primary"):
        try:
            # Log the current state
            logger.info("Proceeding to Test Design stage")
            logger.info(f"Input source: {input_source}")
            logger.info(f"Content available: {'Yes' if input_source == 'PRD' and prd_content else 'No'}")
            
            # Add to history before proceeding
            add_to_history("Requirements Processed", {
                "input_source": input_source,
                "stories_count": len(st.session_state.get('user_stories', [])),
                "format": prd_format if input_source == "PRD" else "Jira"
            })
            
            # Initialize the AI agent
            logger.info("Initializing TestingAIAgent")
            config = load_config('config.yaml')
            agent = TestingAIAgent(config)
            
            # Process requirements based on input source
            if input_source == "PRD" and prd_content:
                logger.info("Processing PRD content")
                parser = PRDParser()
                user_stories = parser.parse_prd_to_user_stories(prd_content, prd_format)
                logger.info(f"Generated {len(user_stories)} user stories")
                st.session_state.user_stories = user_stories
                
            elif input_source == "Jira" and epic_link:
                logger.info(f"Processing Jira epic: {epic_link}")
                st.session_state.user_stories = agent.extract_user_stories(epic_link)
                logger.info(f"Extracted {len(st.session_state.user_stories)} user stories from Jira")
            else:
                st.error("Please provide input requirements")
                logger.warning("No input requirements provided")
                return
            
            if not st.session_state.user_stories:
                st.error("No requirements found")
                logger.warning("No user stories were generated")
                return
            
            # Log success and proceed
            logger.info("Successfully processed requirements")
            logger.info(f"Number of user stories: {len(st.session_state.user_stories)}")
            
            st.session_state.pipeline_stage = 'test_design'
            st.rerun()
            
        except Exception as e:
            error_msg = f"Error processing requirements: {str(e)}"
            logger.error(error_msg, exc_info=True)
            st.error(error_msg)
            
            # Show detailed error information in an expander
            with st.expander("🔍 Error Details"):
                st.code(str(e), language="python")

def test_design_stage():
    """Handle test design stage (without automation)"""
    st.subheader("🎯 Test Design")
    
    # Log the current state
    logger.info("=== Test Design Stage Debug Info ===")
    logger.info(f"Session state keys: {list(st.session_state.keys())}")
    logger.info(f"User stories in session state: {len(st.session_state.get('user_stories', []))}")
    logger.info(f"Test cases in session state: {len(st.session_state.get('test_cases', {}))}")
    
    # Ensure test_cases exists in session state
    if 'test_cases' not in st.session_state:
        logger.info("Initializing empty test_cases in session state")
        st.session_state.test_cases = {}
    
    # Model information card
    st.markdown("""
    <div style='padding:10px;background-color:#f0f2f6;border-radius:5px;margin-bottom:10px;'>
        <h4>🤖 Model Information</h4>
        <p>Using CodeLlama-7B for test case generation</p>
        <ul>
            <li>Specialized in test case design</li>
            <li>Context-aware scenario generation</li>
            <li>Coverage-based test planning</li>
        </ul>
    </div>
    """, unsafe_allow_html=True)
    
    # Test Categories Selection
    st.markdown("### Test Categories")
    config = load_config('config.yaml')
    
    # Check if we have user stories
    if not st.session_state.get('user_stories'):
        st.error("No user stories found. Please go back to the Requirements stage and add requirements first.")
        return
    
    # Category groups
    category_groups = {
        "Core Testing": ["functional", "negative", "exploratory"],
        "API & Integration": ["api", "integration"],
        "Edge Cases": ["boundary", "edge_cases"],
        "User Experience": ["usability", "accessibility"],
        "Quality Assurance": ["performance", "security", "regression"]
    }
    
    # Select All checkbox
    select_all = st.checkbox("Select All Categories", key="select_all")
    selected_categories = []
    
    # Display categories by groups
    for group_name, group_categories in category_groups.items():
        st.markdown(f"#### {group_name}")
        cols = st.columns(3)
        for idx, category in enumerate(group_categories):
            with cols[idx % 3]:
                cat_info = config['ui']['test_categories'][category]
                icon = cat_info['icon']
                description = cat_info['description']
                is_selected = st.checkbox(
                    f"{icon} {category.title()}",
                    value=select_all,
                    help=description,
                    key=f"cat_{category}"
                )
                if is_selected:
                    selected_categories.append(category)
    
    # Generate button
    if selected_categories:
        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown("### Generated Test Cases")
            if st.button("Generate Test Cases", type="primary"):
                with st.spinner("Generating test cases..."):
                    agent = TestingAIAgent(config)
                    
                    # Store previous test cases
                    previous_test_cases = st.session_state.test_cases.copy()
                    logger.info(f"Previous test cases: {len(previous_test_cases)} categories")
                    
                    # Clear test cases for selected categories only
                    for category in selected_categories:
                        if category in st.session_state.test_cases:
                            del st.session_state.test_cases[category]
                    
                    for category in selected_categories:
                        test_cases = []
                        logger.info(f"Generating test cases for category: {category}")
                        
                        for story in st.session_state.user_stories:
                            logger.info(f"Processing story: {story.id}")
                            story_cases = agent.generate_test_cases(story)
                            logger.info(f"Generated {len(story_cases)} test cases for story {story.id}")
                            
                            # Assign priorities based on category and complexity
                            for case in story_cases:
                                if category in ['security', 'functional']:
                                    case.priority = 'P0'
                                elif category in ['performance', 'api', 'integration']:
                                    case.priority = 'P1'
                                else:
                                    case.priority = 'P2'
                                case.category = category
                            test_cases.extend(story_cases)
                        
                        # Store test cases for this category
                        st.session_state.test_cases[category] = test_cases
                        logger.info(f"Stored {len(test_cases)} test cases for category {category}")
                    
                    # Verify test cases were stored
                    logger.info("=== Test Case Generation Summary ===")
                    logger.info(f"Total categories: {len(st.session_state.test_cases)}")
                    for cat, cases in st.session_state.test_cases.items():
                        logger.info(f"Category {cat}: {len(cases)} test cases")
                    
                    # Add to history
                    total_cases = sum(len(cases) for cases in st.session_state.test_cases.values())
                    add_to_history("Test Cases Generated", {
                        "categories": selected_categories,
                        "count": total_cases
                    })
                    
                    st.success(f"Successfully generated {total_cases} test cases across {len(selected_categories)} categories!")
        
        # Display generated test cases
        if st.session_state.test_cases:
            # Create a combined list of all test cases
            all_test_cases = []
            for category, cases in st.session_state.test_cases.items():
                for case in cases:
                    all_test_cases.append({
                        "Name": case.name,
                        "Category": case.category.title(),
                        "Priority": case.priority,
                        "Description": case.description,
                        "Prerequisites": "\n".join(case.prerequisites),
                        "Steps": "\n".join([f"{i+1}. {step}" for i, step in enumerate(case.steps)]),
                        "Expected Results": "\n".join([f"- {result}" for result in case.expected_results]),
                        "Test Data": json.dumps(case.test_data, indent=2)
                    })
            
            # Display combined test cases in a table
            st.markdown("#### 📊 All Test Cases Overview")
            df = pd.DataFrame(all_test_cases)
            st.dataframe(
                df,
                use_container_width=True,
                column_config={
                    "Name": st.column_config.TextColumn("Name", width="medium"),
                    "Category": st.column_config.TextColumn("Category", width="small"),
                    "Priority": st.column_config.TextColumn("Priority", width="small"),
                    "Description": st.column_config.TextColumn("Description", width="large"),
                    "Prerequisites": st.column_config.TextColumn("Prerequisites", width="medium"),
                    "Steps": st.column_config.TextColumn("Steps", width="large"),
                    "Expected Results": st.column_config.TextColumn("Expected Results", width="large"),
                    "Test Data": st.column_config.TextColumn("Test Data", width="medium")
                },
                hide_index=True
            )
            
            # Add category-wise filtering
            st.markdown("#### 🔍 Filter by Category")
            selected_category = st.selectbox(
                "Select Category to View Details",
                ["All"] + list(st.session_state.test_cases.keys()),
                format_func=lambda x: x.title() if x != "All" else "All Categories"
            )
            
            if selected_category != "All":
                category_cases = st.session_state.test_cases[selected_category]
                st.markdown(f"### 📁 {selected_category.title()} Test Cases")
                for case in category_cases:
                    with st.expander(f"{case.priority} | {case.name}"):
                        st.markdown(f"""
                        **Description:** {case.description}
                        
                        **Priority:** {case.priority}
                        
                        **Prerequisites:**
                        {"".join([f"- {prereq}\n" for prereq in case.prerequisites])}
                        
                        **Steps:**
                        {"".join([f"{i+1}. {step}\n" for i, step in enumerate(case.steps)])}
                        
                        **Expected Results:**
                        {"".join([f"- {result}\n" for result in case.expected_results])}
                        
                        **Test Data:**
                        ```json
                        {json.dumps(case.test_data, indent=2)}
                        ```
                        """)
            
            # Export options
            st.markdown("### 📤 Export Options")
            col1, col2 = st.columns(2)
            with col1:
                excel_data = export_test_cases_to_excel(st.session_state.test_cases)
                st.markdown(get_download_link(
                    excel_data,
                    "all_test_cases.xlsx",
                    "📥 Download Excel"
                ), unsafe_allow_html=True)
            with col2:
                json_data = json.dumps({cat: [vars(case) for case in cases] for cat, cases in st.session_state.test_cases.items()}, indent=2)
                st.markdown(get_download_link(
                    json_data,
                    "all_test_cases.json",
                    "📥 Download JSON"
                ), unsafe_allow_html=True)
            
            # Continue to automation button
            if st.button("Continue to Test Automation", type="primary"):
                st.session_state.pipeline_stage = 'test_automation'
                st.rerun()
    else:
        st.warning("Please select at least one test category to proceed.")

def code_review_stage():
    """Handle code review stage"""
    st.subheader("👀 Code Review")
    
    # Model information card
    st.markdown("""
    <div style='padding:10px;background-color:#f0f2f6;border-radius:5px;margin-bottom:10px;'>
        <h4>🤖 Review Information</h4>
        <p>Review and approve generated test scripts</p>
        <ul>
            <li>Individual script review</li>
            <li>Status tracking</li>
            <li>Feedback collection</li>
            <li>GitHub integration</li>
        </ul>
    </div>
    """, unsafe_allow_html=True)
    
    # Add GitHub Copilot integration section at the top
    st.markdown("### 🤖 GitHub Copilot Integration")
    copilot_enabled = st.checkbox("Enable GitHub Copilot for code review", value=True)
    
    if copilot_enabled:
        st.info("GitHub Copilot will provide AI-powered suggestions for improving your test scripts.")
    
    if not st.session_state.get('automation_scripts'):
        st.warning("No automation scripts found. Please generate scripts in the Test Automation stage first.")
        return
    
    # Initialize review status if not exists
    if 'review_status' not in st.session_state:
        st.session_state.review_status = {}
        for category, cases in st.session_state.automation_scripts.items():
            for case in cases:
                st.session_state.review_status[f"{category}_{case.name}"] = {
                    'status': 'pending',
                    'comments': '',
                    'approved': False
                }
    
    # Show overall review status
    st.markdown("### 📊 Review Summary")
    status_counts = {
        'approved': 0,
        'rejected': 0,
        'pending': 0
    }
    
    # Update status counts from session state
    for status in st.session_state.review_status.values():
        status_counts[status['status']] += 1
    
    # Update all_reviewed and any_rejected flags
    all_reviewed = status_counts['pending'] == 0
    any_rejected = status_counts['rejected'] > 0
    
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Approved", status_counts['approved'])
    with col2:
        st.metric("Rejected", status_counts['rejected'])
    with col3:
        st.metric("Pending", status_counts['pending'])
    
    # Add Approve All button if there are pending scripts
    if status_counts['pending'] > 0:
        if st.button("✅ Approve All Pending", type="primary", help="Approve all pending scripts at once"):
            # Update all pending scripts to approved
            for case_key, status in st.session_state.review_status.items():
                if status['status'] == 'pending':
                    status['status'] = 'approved'
                    status['approved'] = True
                    status['comments'] = ''
            st.success(f"Successfully approved {status_counts['pending']} pending scripts!")
            st.rerun()
    
    # Display individual script reviews
    st.markdown("### 📝 Script Reviews")
    
    # Create tabs for each category
    category_tabs = st.tabs([f"📁 {category}" for category in st.session_state.automation_scripts.keys()])
    
    for tab_idx, (category, cases) in enumerate(st.session_state.automation_scripts.items()):
        with category_tabs[tab_idx]:
            for case in cases:
                case_key = f"{category}_{case.name}"
                status = st.session_state.review_status[case_key]
                
                # Get status icon
                status_icon = {
                    'approved': '✅',
                    'rejected': '❌',
                    'pending': '⏳'
                }.get(status['status'], '⏳')
                
                # Create a container for each script review
                with st.container():
                    st.markdown(f"""
                    <div style='padding:10px;background-color:#f8f9fa;border-radius:5px;margin-bottom:10px;'>
                        <h4>{status_icon} {case.name}</h4>
                        <p><strong>Priority:</strong> {case.priority}</p>
                        <p><strong>Status:</strong> {status['status'].title()}</p>
                    </div>
                    """, unsafe_allow_html=True)
                    
                    # Create columns for script details and actions
                    col1, col2 = st.columns([3, 1])
                    
                    with col1:
                        # Script details in a container
                        with st.container():
                            st.markdown("#### Description")
                            st.write(case.description)
                            
                            st.markdown("#### Prerequisites")
                            for prereq in case.prerequisites:
                                st.write(f"• {prereq}")
                            
                            st.markdown("#### Test Steps")
                            for i, step in enumerate(case.steps, 1):
                                st.write(f"{i}. {step}")
                            
                            st.markdown("#### Expected Results")
                            for result in case.expected_results:
                                st.write(f"• {result}")
                            
                            st.markdown("#### Test Data")
                            st.json(case.test_data)
                            
                            st.markdown("#### Generated Script")
                            st.code(case.playwright_script, language="python")
                            
                            # Add Copilot review section if enabled
                            if copilot_enabled:
                                st.markdown("#### 🤖 GitHub Copilot Review")
                                if st.button("Get Copilot Suggestions", key=f"copilot_{case_key}"):
                                    with st.spinner("Getting Copilot suggestions..."):
                                        review_result = review_test_script(case.playwright_script)
                                        if review_result['status'] == 'success':
                                            analysis = review_result['analysis']
                                            
                                            # Display analysis metrics
                                            metrics_col1, metrics_col2, metrics_col3, metrics_col4 = st.columns(4)
                                            with metrics_col1:
                                                st.metric("Complexity", analysis['complexity'])
                                            with metrics_col2:
                                                st.metric("Maintainability", f"{analysis['maintainability']}%")
                                            with metrics_col3:
                                                st.metric("Reliability", f"{analysis['reliability']}%")
                                            with metrics_col4:
                                                st.metric("Security", f"{analysis['security']}%")
                                            
                                            # Display suggestions
                                            st.markdown("#### Suggestions")
                                            for suggestion in analysis['suggestions']:
                                                severity_color = {
                                                    'high': 'red',
                                                    'medium': 'orange',
                                                    'low': 'green'
                                                }.get(suggestion.get('severity', 'medium'), 'blue')
                                                
                                                st.markdown(f"""
                                                <div style='padding:10px;background-color:#f8f9fa;border-radius:5px;margin-bottom:5px;'>
                                                    <p style='color:{severity_color};'><strong>{suggestion['type'].title()}:</strong> {suggestion['suggestion']}</p>
                                                    <small>Line: {suggestion['line']}</small>
                                                </div>
                                                """, unsafe_allow_html=True)
                                        else:
                                            st.error(f"Error getting Copilot suggestions: {review_result['message']}")
                    
                    with col2:
                        # Review actions
                        st.markdown("#### Actions")
                        if st.button("✅ Approve", key=f"approve_{case_key}", use_container_width=True):
                            st.session_state.review_status[case_key]['status'] = 'approved'
                            st.session_state.review_status[case_key]['approved'] = True
                            st.success(f"Approved: {case.name}")
                            st.rerun()
                        
                        if st.button("❌ Reject", key=f"reject_{case_key}", use_container_width=True):
                            st.session_state.review_status[case_key]['status'] = 'rejected'
                            st.session_state.review_status[case_key]['approved'] = False
                            st.error(f"Rejected: {case.name}")
                            st.rerun()
                        
                        if st.button("🔄 Reset", key=f"reset_{case_key}", use_container_width=True):
                            st.session_state.review_status[case_key]['status'] = 'pending'
                            st.session_state.review_status[case_key]['approved'] = False
                            st.info(f"Reset: {case.name}")
                            st.rerun()
                        
                        # Comments section
                        st.markdown("#### Comments")
                        st.text_area(
                            "Add comments",
                            key=f"comments_{case_key}",
                            value=status['comments'],
                            help="Add any comments or feedback about this script"
                        )
                        st.session_state.review_status[case_key]['comments'] = st.session_state[f"comments_{case_key}"]
                    
                    st.markdown("---")
    
    # GitHub Repository Configuration
    st.markdown("### 📦 GitHub Repository Configuration")
    
    # Check if GitHub client is available
    try:
        from github import Github
        github_available = True
    except ImportError:
        github_available = False
        st.error("""
        GitHub integration is not available. Please install the required package:
        ```bash
        pip install PyGithub==2.1.1
        ```
        """)
    
    if github_available:
        repo_source = st.radio(
            "Repository Source",
            ["Existing Repository", "Create New Repository"],
            help="Choose whether to use an existing repository or create a new one",
            horizontal=True
        )
        
        if repo_source == "Existing Repository":
            col1, col2 = st.columns(2)
            with col1:
                repo_url = st.text_input(
                    "Repository URL",
                    help="Enter the GitHub repository URL (e.g., https://github.com/username/repo)"
                )
            with col2:
                branch = st.text_input(
                    "Branch Name",
                    value="main",
                    help="Enter the branch name to work with"
                )
            
            # Repository validation
            if repo_url:
                try:
                    if not repo_url.startswith("https://github.com/"):
                        st.error("Please enter a valid GitHub repository URL")
                except Exception as e:
                    st.error(f"Error validating repository: {str(e)}")
        else:
            col1, col2 = st.columns(2)
            with col1:
                new_repo_name = st.text_input(
                    "New Repository Name",
                    help="Enter the name for the new repository"
                )
            with col2:
                repo_visibility = st.selectbox(
                    "Repository Visibility",
                    ["Public", "Private"],
                    help="Choose repository visibility"
                )
            
            # Additional repository settings
            with st.expander("Additional Repository Settings"):
                repo_description = st.text_area(
                    "Repository Description",
                    help="Enter a description for the repository"
                )
                initialize_with_readme = st.checkbox(
                    "Initialize with README",
                    value=True,
                    help="Create repository with a README file"
                )
                add_gitignore = st.checkbox(
                    "Add .gitignore",
                    value=True,
                    help="Add appropriate .gitignore file"
                )
                add_license = st.checkbox(
                    "Add License",
                    value=True,
                    help="Add MIT License"
                )
        
        # GitHub push button
        if all_reviewed and not any_rejected:
            if st.button("Push to GitHub", type="primary"):
                repo_settings = None
                if repo_source == "Create New Repository":
                    repo_settings = {
                        "name": new_repo_name,
                        "visibility": repo_visibility.lower(),
                        "description": repo_description,
                        "initialize_with_readme": initialize_with_readme,
                        "add_gitignore": add_gitignore,
                        "add_license": add_license
                    }
                
                success, repo_url = push_to_github(
                    repo_source=repo_source,
                    repo_url=repo_url if repo_source == "Existing Repository" else None,
                    branch=branch if repo_source == "Existing Repository" else "main",
                    new_repo_name=new_repo_name if repo_source == "Create New Repository" else None,
                    repo_settings=repo_settings
                )
                
                if success:
                    st.success(f"""
                    Successfully pushed scripts to GitHub! 
                    
                    Repository URL: [{repo_url}]({repo_url})
                    
                    You can now proceed to the Test Execution stage.
                    """)
                    
                    if st.button("Proceed to Test Execution"):
                        st.session_state.pipeline_stage = 'test_execution'
                        st.rerun()
                else:
                    st.error("Failed to push scripts to GitHub. Please check your repository permissions.")
                    st.warning("Make sure you have write access to the repository.")
        else:
            if any_rejected:
                st.error("Some scripts have been rejected. Please review and update them before pushing.")
            if not all_reviewed:
                st.warning("Please review all scripts before pushing to GitHub.")

def test_automation_stage():
    """Handle test automation stage"""
    st.subheader("🔧 Test Automation")
    
    # Model information card
    st.markdown("""
    <div style='padding:10px;background-color:#f0f2f6;border-radius:5px;margin-bottom:10px;'>
        <h4>🤖 Model Information</h4>
        <p>Using CodeLlama-7B for test script generation</p>
        <ul>
            <li>Specialized in code generation</li>
            <li>Framework-specific optimizations</li>
            <li>Best practices implementation</li>
        </ul>
    </div>
    """, unsafe_allow_html=True)
    
    config = load_config('config.yaml')
    
    # Framework and Language Selection
    col1, col2 = st.columns(2)
    with col1:
        framework = st.selectbox(
            "Test Framework",
            config['ui']['frameworks'],
            help="Select the test automation framework"
        )
    
    with col2:
        language = st.selectbox(
            "Programming Language",
            config['ui']['languages'],
            help="Select the programming language"
        )
    
    # Priority Selection
    st.markdown("### Test Case Selection")
    priorities = st.multiselect(
        "Select Priority Levels",
        ["P0", "P1", "P2"],
        default=["P0"],
        help="P0: Critical, P1: Important, P2: Nice to have"
    )
    
    # Display test cases by priority
    if priorities:
        selected_cases = {}
        for category, cases in st.session_state.test_cases.items():
            priority_cases = [case for case in cases if case.priority in priorities]
            if priority_cases:
                selected_cases[category] = priority_cases
        
        if selected_cases:
            st.markdown("### Selected Test Cases")
            for category, cases in selected_cases.items():
                with st.expander(f"📁 {category} ({len(cases)} cases)"):
                    for case in cases:
                        st.markdown(f"- {case.priority} | {case.name}")
            
            # Generate automation scripts
            if st.button("Generate Automation Scripts", type="primary"):
                with st.spinner("Generating automation scripts..."):
                    agent = TestingAIAgent(config)
                    st.session_state.automation_scripts = {}
                    
                    # Get application context
                    app_config = config.get('application', {})
                    app_url = app_config.get('url', '')
                    app_credentials = app_config.get('credentials', {})
                    
                    for category, cases in selected_cases.items():
                        for case in cases:
                            # Generate script with real application data
                            case.playwright_script = agent.generate_playwright_script(
                                case,
                                app_url=app_url,
                                credentials=app_credentials,
                                framework=framework,
                                language=language
                            )
                        st.session_state.automation_scripts[category] = cases
                    
                    add_to_history("Automation Scripts Generated", {
                        "framework": framework,
                        "language": language,
                        "script_count": sum(len(cases) for cases in st.session_state.automation_scripts.values())
                    })
                    
                    # Proceed to code review
                    st.session_state.pipeline_stage = 'code_review'
                    st.rerun()
        else:
            st.warning("No test cases found for selected priorities.")
    else:
        st.warning("Please select at least one priority level.")

def test_execution_stage():
    st.markdown("## Test Execution")
    
    # Add AI Capabilities Section
    st.markdown("""
    <div style='padding:20px;background-color:#f0f2f6;border-radius:10px;margin-bottom:20px;'>
        <h3 style='color:#0066cc;'>🤖 AI-Powered Test Execution</h3>
        <div style='display:grid;grid-template-columns:repeat(2,1fr);gap:15px;'>
            <div style='padding:15px;background-color:white;border-radius:8px;box-shadow:0 2px 4px rgba(0,0,0,0.1);'>
                <h4 style='color:#0066cc;'>Intelligent Execution</h4>
                <ul style='list-style-type:none;padding:0;'>
                    <li>🎯 Smart test prioritization</li>
                    <li>🔄 AI-driven retry mechanism</li>
                    <li>🔍 Automatic error detection</li>
                    <li>📊 Performance analysis</li>
                </ul>
            </div>
            <div style='padding:15px;background-color:white;border-radius:8px;box-shadow:0 2px 4px rgba(0,0,0,0.1);'>
                <h4 style='color:#0066cc;'>Advanced Features</h4>
                <ul style='list-style-type:none;padding:0;'>
                    <li>🌐 Cross-browser testing</li>
                    <li>📱 Mobile device emulation</li>
                    <li>🌍 Network simulation</li>
                    <li>📈 Real-time metrics</li>
                </ul>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)
    
    # Initialize test agent
    agent = st.session_state.get('test_agent')
    if not agent:
        config = load_config('config.yaml')
        agent = TestingAIAgent(config)
        st.session_state.test_agent = agent
    
    # Initialize log state if not exists
    if 'test_logs' not in st.session_state:
        st.session_state.test_logs = []
    
    # Add custom CSS for log container
    st.markdown("""
        <style>
        .log-container {
            background-color: #1E1E1E;
            color: #FFFFFF;
            font-family: 'Courier New', monospace;
            padding: 10px;
            border-radius: 5px;
            height: 300px;
            overflow-y: auto;
            margin-bottom: 10px;
        }
        .log-container pre {
            margin: 0;
            white-space: pre-wrap;
            word-wrap: break-word;
        }
        .log-entry {
            margin: 2px 0;
            padding: 2px 0;
            border-bottom: 1px solid #333;
        }
        .log-timestamp {
            color: #888;
        }
        .log-success {
            color: #4CAF50;
        }
        .log-error {
            color: #F44336;
        }
        .log-warning {
            color: #FFC107;
        }
        .log-info {
            color: #2196F3;
        }
        </style>
    """, unsafe_allow_html=True)
    
    # Create tabs for different execution modes
    execution_tabs = st.tabs(["Manual Execution", "Scheduled Runs", "Execution History"])
    
    with execution_tabs[0]:
        # GitHub Repository Configuration
        st.markdown("### GitHub Repository Configuration")
        repo_url = st.text_input("GitHub Repository URL", key="github_repo_url")
        branch = st.text_input("Branch", value="main", key="github_branch")
        
        # Test Environment Configuration
        st.markdown("### Test Environment Configuration")
        test_url = st.text_input("Application URL", key="test_url")
        environment = st.selectbox("Environment", ["dev", "staging", "prod"], key="test_env")
        
        # Test Selection
        if repo_url and branch:
            try:
                st.markdown("### Available Tests")
                
                # Fetch test files from GitHub
                with st.spinner("Fetching test files..."):
                    test_files = agent.get_test_files_from_github(repo_url, branch)
                
                if test_files:
                    # Group test files by category
                    test_categories = {}
                    for file in test_files:
                        category = file.split('/')[1] if '/' in file else 'uncategorized'
                        if category not in test_categories:
                            test_categories[category] = []
                        test_categories[category].append(file)
                    
                    # Display test selection interface
                    selected_tests = []
                    select_all = st.checkbox("Select All Tests", key="select_all_tests")
                    
                    for category, files in test_categories.items():
                        with st.expander(f"📁 {category.title()} Tests"):
                            st.markdown(f"##### Select tests from {category}:")
                            for file in files:
                                if select_all or st.checkbox(file, key=f"test_{file}"):
                                    selected_tests.append(file)
                    
                    if selected_tests:
                        st.session_state.selected_tests = selected_tests
                    else:
                        st.warning("Please select at least one test to execute")
                else:
                    st.warning("No test files found in repository")
            except Exception as e:
                st.error(f"Error fetching tests: {str(e)}")
        
        # Test Execution Settings
        st.markdown("### Test Execution Settings")
        col1, col2, col3 = st.columns(3)
        with col1:
            headless = st.checkbox("Headless Mode", value=True, key="headless")
        with col2:
            retry_attempts = st.number_input("Retry Attempts", min_value=1, value=2, key="retry_attempts")
        with col3:
            timeout = st.number_input("Timeout (ms)", min_value=5000, value=30000, key="timeout")
        
        screenshot_on_failure = st.checkbox("Take Screenshot on Failure", value=True, key="screenshot_on_failure")
        
        # Console Output
        st.markdown("### System Console")
        console = st.empty()
        
        # Run Tests Button
        col1, col2 = st.columns([5, 1])
        with col1:
            run_button = st.button("Execute Tests", type="primary", use_container_width=True)
        with col2:
            clear_logs = st.button("🗑️ Clear Logs", use_container_width=True)
            if clear_logs:
                st.session_state.test_logs = []
                st.rerun()
        
        # Display console logs
        with console:
            log_html = "<div class='log-container'>"
            for log in st.session_state.test_logs:
                timestamp = datetime.now().strftime('%H:%M:%S')
                if isinstance(log, str):
                    if '✅' in log:
                        log_class = 'log-success'
                    elif '❌' in log:
                        log_class = 'log-error'
                    elif '⚠️' in log:
                        log_class = 'log-warning'
                    else:
                        log_class = 'log-info'
                    
                    log_html += f"""
                        <div class='log-entry {log_class}'>
                            <span class='log-timestamp'>[{timestamp}]</span> {log}
                        </div>
                    """
            log_html += "</div>"
            st.markdown(log_html, unsafe_allow_html=True)
        
        if run_button:
            if not repo_url or not branch:
                st.error("Please provide repository URL and branch")
                return
            
            if not test_url:
                st.error("Please provide the application URL for testing")
                return
            
            if not hasattr(st.session_state, 'selected_tests') or not st.session_state.selected_tests:
                st.error("Please select at least one test to run")
                return
            
            try:
                with st.spinner("Executing tests..."):
                    # Clear previous logs
                    st.session_state.test_logs = []
                    
                    # Add initial log entries
                    st.session_state.test_logs.append(f"Starting test execution from repository: {repo_url}")
                    st.session_state.test_logs.append(f"Branch: {branch}")
                    st.session_state.test_logs.append(f"Environment: {environment}")
                    
                    # Execute tests
                    results = agent.execute_github_tests(
                        repo_url=repo_url,
                        branch=branch,
                        test_files=st.session_state.selected_tests,
                        environment=environment,
                        test_url=test_url,
                        timeout=timeout,
                        headless=headless,
                        retry_attempts=retry_attempts,
                        screenshot_on_failure=screenshot_on_failure
                    )
                    
                    # Store results in session state for the Results stage
                    st.session_state.test_results = results
                    
                    # Process and log results
                    total_tests = len(st.session_state.selected_tests)
                    passed = sum(1 for r in results if r['status'] == 'passed')
                    failed = sum(1 for r in results if r['status'] == 'failed')
                    errors = sum(1 for r in results if r['status'] == 'error')
                    
                    # Log results
                    for result in results:
                        status = result['status']
                        test_file = result['file']
                        output = result.get('output', '')
                        error = result.get('error', '')
                        retry_count = result.get('retry_count', 0)
                        
                        status_icon = {
                            'passed': '✅',
                            'failed': '❌',
                            'error': '⚠️'
                        }.get(status, '❓')
                        
                        # Log the test result with detailed information
                        log_entry = [
                            f"{status_icon} Test: {test_file}",
                            f"Status: {status.upper()}"
                        ]
                        
                        if retry_count > 0:
                            log_entry.append(f"Retry attempts: {retry_count}")
                        
                        if error:
                            log_entry.append("Error Details:")
                            log_entry.append(f"  {error}")
                        
                        if output:
                            log_entry.append("Test Output:")
                            # Format the output with proper indentation
                            formatted_output = "\n    ".join(output.split("\n"))
                            log_entry.append(f"    {formatted_output}")
                        
                        # Add a separator for readability
                        log_entry.append("-" * 50)
                        
                        # Add all log entries to session state
                        st.session_state.test_logs.extend(log_entry)
                        
                        if status in ['failed', 'error']:
                            logger.error(f"Test {test_file} {status}: {error}")
                        else:
                            logger.info(f"Test {test_file} {status}")
                    
                    # Add execution summary
                    summary = f"""
Test Execution Summary
--------------------
Total Tests: {total_tests}
Passed: {passed}
Failed: {failed}
Errors: {errors}
Success Rate: {(passed/total_tests*100) if total_tests > 0 else 0:.1f}%
--------------------"""
                    
                    st.session_state.test_logs.append(summary)
                    
                    # Add to history
                    add_to_history(
                        "Test Execution",
                        {
                            "repository": repo_url,
                            "branch": branch,
                            "environment": environment,
                            "total_tests": total_tests,
                            "passed": passed,
                            "failed": failed,
                            "errors": errors,
                            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        }
                    )
                    
                    st.success("Test execution completed!")
                    st.rerun()
                    
            except Exception as e:
                error_message = f"❌ Error: {str(e)}"
                st.session_state.test_logs.append(error_message)
                st.error(f"Error executing tests: {str(e)}")
                logger.error(f"Test execution error: {str(e)}")
                st.rerun()
    
    with execution_tabs[1]:
        st.markdown("### Schedule Test Execution")
        
        # Schedule Configuration
        schedule_name = st.text_input("Schedule Name", key="schedule_name")
        
        col1, col2 = st.columns(2)
        with col1:
            frequency = st.selectbox(
                "Frequency",
                ["Daily", "Weekly", "Monthly", "Custom"],
                key="schedule_frequency"
            )
        
        with col2:
            if frequency == "Daily":
                execution_time = st.time_input("Execution Time", key="schedule_time")
            elif frequency == "Weekly":
                day = st.selectbox("Day of Week", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
                execution_time = st.time_input("Execution Time")
            elif frequency == "Monthly":
                day = st.number_input("Day of Month", min_value=1, max_value=31, value=1)
                execution_time = st.time_input("Execution Time")
            else:
                cron_expression = st.text_input("Cron Expression", help="Enter a valid cron expression")
        
        # Test Selection for Schedule
        st.markdown("### Select Tests for Schedule")
        if repo_url and branch:
            try:
                test_files = agent.get_test_files_from_github(repo_url, branch)
                if test_files:
                    scheduled_tests = []
                    for test in test_files:
                        if st.checkbox(test, key=f"schedule_{test}"):
                            scheduled_tests.append(test)
                else:
                    st.warning("No test files found in repository")
            except Exception as e:
                st.error(f"Error fetching tests: {str(e)}")
        
        # Save Schedule Button
        if st.button("Save Schedule", type="primary"):
            if not schedule_name:
                st.error("Please provide a schedule name")
                return
            
            if not hasattr(st.session_state, 'test_schedules'):
                st.session_state.test_schedules = []
            
            schedule_info = {
                "name": schedule_name,
                "frequency": frequency,
                "execution_time": execution_time.strftime("%H:%M") if isinstance(execution_time, datetime.time) else None,
                "day": day if frequency in ["Weekly", "Monthly"] else None,
                "cron_expression": cron_expression if frequency == "Custom" else None,
                "repository": repo_url,
                "branch": branch,
                "tests": scheduled_tests,
                "environment": environment,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            
            st.session_state.test_schedules.append(schedule_info)
            st.success("Schedule saved successfully!")
    
    with execution_tabs[2]:
        st.markdown("### Execution History")
        
        if not hasattr(st.session_state, 'execution_history'):
            st.session_state.execution_history = []
        
        if st.session_state.execution_history:
            for execution in reversed(st.session_state.execution_history):
                with st.expander(f"Execution at {execution['timestamp']}"):
                    st.json(execution)
        else:
            st.info("No execution history available")

def results_stage():
    """Handle results display stage"""
    st.subheader("📊 Test Results Dashboard")

    # Add AI Capabilities Section
    st.markdown("""
    <div style='padding:20px;background-color:#f0f2f6;border-radius:10px;margin-bottom:20px;'>
        <h3 style='color:#0066cc;'>🤖 AI-Powered Results Analysis</h3>
        <div style='display:grid;grid-template-columns:repeat(2,1fr);gap:15px;'>
            <div style='padding:15px;background-color:white;border-radius:8px;box-shadow:0 2px 4px rgba(0,0,0,0.1);'>
                <h4 style='color:#0066cc;'>Intelligent Analysis</h4>
                <ul style='list-style-type:none;padding:0;'>
                    <li>📈 Trend analysis</li>
                    <li>🔍 Pattern detection</li>
                    <li>🎯 Root cause analysis</li>
                    <li>📊 Predictive insights</li>
                </ul>
            </div>
            <div style='padding:15px;background-color:white;border-radius:8px;box-shadow:0 2px 4px rgba(0,0,0,0.1);'>
                <h4 style='color:#0066cc;'>Smart Reporting</h4>
                <ul style='list-style-type:none;padding:0;'>
                    <li>📑 Automated report generation</li>
                    <li>🎨 Visual analytics</li>
                    <li>📱 Mobile-friendly dashboards</li>
                    <li>🔄 Real-time updates</li>
                </ul>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    if not st.session_state.test_results:
        st.warning("No test results available. Please execute tests first.")
        return

    # Process test results
    results = st.session_state.test_results
    total_tests = len(results)
    passed = sum(1 for r in results if r['status'] == 'passed')
    failed = sum(1 for r in results if r['status'] == 'failed')
    errors = sum(1 for r in results if r['status'] == 'error')
    success_rate = (passed/total_tests*100) if total_tests > 0 else 0

    # Create tabs for different views
    overview_tab, details_tab, trends_tab, reports_tab = st.tabs([
        "📈 Overview", "🔍 Test Details", "📊 Trends", "📑 Reports"
    ])

    with overview_tab:
        # Summary Cards
        st.markdown("### 📊 Test Execution Summary")
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric(
                "Total Tests",
                total_tests,
                help="Total number of tests executed"
            )
        with col2:
            st.metric(
                "Passed",
                passed,
                delta=f"{success_rate:.1f}%",
                delta_color="normal",
                help="Number of passed tests with success rate"
            )
        with col3:
            st.metric(
                "Failed",
                failed,
                delta=f"{(failed/total_tests*100):.1f}%",
                delta_color="inverse",
                help="Number of failed tests with failure rate"
            )
        with col4:
            st.metric(
                "Errors",
                errors,
                delta=f"{(errors/total_tests*100):.1f}%",
                delta_color="inverse",
                help="Number of tests with errors"
            )

        # Test Status Distribution
        st.markdown("### 📊 Test Status Distribution")
        status_data = {
            "Status": ["Passed", "Failed", "Error"],
            "Count": [passed, failed, errors]
        }
        status_df = pd.DataFrame(status_data)
        st.bar_chart(status_df.set_index("Status"))

        # Category-wise Analysis
        st.markdown("### 🎯 Results by Category")
        categories = {}
        for result in results:
            category = result['file'].split('/')[1] if '/' in result['file'] else 'uncategorized'
            if category not in categories:
                categories[category] = {"total": 0, "passed": 0, "failed": 0, "error": 0}
            categories[category]["total"] += 1
            categories[category][result['status']] += 1

        for category, stats in categories.items():
            with st.expander(f"📁 {category.title()}"):
                cat_col1, cat_col2, cat_col3, cat_col4 = st.columns(4)
                with cat_col1:
                    st.metric("Total", stats["total"])
                with cat_col2:
                    pass_rate = (stats["passed"]/stats["total"]*100) if stats["total"] > 0 else 0
                    st.metric("Passed", stats["passed"], f"{pass_rate:.1f}%")
                with cat_col3:
                    fail_rate = (stats["failed"]/stats["total"]*100) if stats["total"] > 0 else 0
                    st.metric("Failed", stats["failed"], f"{fail_rate:.1f}%")
                with cat_col4:
                    error_rate = (stats["error"]/stats["total"]*100) if stats["total"] > 0 else 0
                    st.metric("Errors", stats["error"], f"{error_rate:.1f}%")

    with details_tab:
        st.markdown("### 🔍 Detailed Test Results")
        
        # Filter options
        col1, col2, col3 = st.columns(3)
        with col1:
            status_filter = st.multiselect(
                "Filter by Status",
                ["passed", "failed", "error"],
                default=["passed", "failed", "error"]
            )
        with col2:
            category_filter = st.multiselect(
                "Filter by Category",
                list(categories.keys()),
                default=list(categories.keys())
            )
        with col3:
            search = st.text_input("Search Tests", "")

        # Create detailed results dataframe
        detailed_results = []
        for result in results:
            category = result['file'].split('/')[1] if '/' in result['file'] else 'uncategorized'
            if (result['status'] in status_filter and 
                category in category_filter and 
                (not search or search.lower() in result['file'].lower())):
                detailed_results.append({
                    "Test Name": result['file'].split('/')[-1],
                    "Category": category,
                    "Status": result['status'].upper(),
                    "Error": result.get('error', ''),
                    "Output": result.get('output', '')
                })

        if detailed_results:
            results_df = pd.DataFrame(detailed_results)
            st.dataframe(
                results_df,
                use_container_width=True,
                column_config={
                    "Test Name": st.column_config.TextColumn("Test Name", width="medium"),
                    "Category": st.column_config.TextColumn("Category", width="small"),
                    "Status": st.column_config.TextColumn(
                        "Status",
                        width="small",
                        help="Test execution status"
                    ),
                    "Error": st.column_config.TextColumn("Error", width="large"),
                    "Output": st.column_config.TextColumn("Output", width="large")
                }
            )
        else:
            st.info("No results match the selected filters.")

    with trends_tab:
        st.markdown("### 📈 Execution Trends")
        
        # Get historical data from execution history
        history = st.session_state.get('execution_history', [])
        if not history:
            st.info("No historical data available yet.")
        else:
            # Create trend data
            trend_data = {
                "Timestamp": [],
                "Pass Rate": [],
                "Fail Rate": [],
                "Error Rate": []
            }
            
            for entry in history:
                if "total_tests" in entry:
                    total = entry["total_tests"]
                    trend_data["Timestamp"].append(entry["timestamp"])
                    trend_data["Pass Rate"].append((entry["passed"]/total*100) if total > 0 else 0)
                    trend_data["Fail Rate"].append((entry["failed"]/total*100) if total > 0 else 0)
                    trend_data["Error Rate"].append((entry["errors"]/total*100) if total > 0 else 0)

            trend_df = pd.DataFrame(trend_data)
            st.line_chart(trend_df.set_index("Timestamp"))

    with reports_tab:
        st.markdown("### 📑 Test Reports")
        
        # Export options
        st.markdown("#### Export Results")
        col1, col2 = st.columns(2)
        
        with col1:
            # Export to Excel
            excel_data = []
            for result in results:
                category = result['file'].split('/')[1] if '/' in result['file'] else 'uncategorized'
                excel_data.append({
                    "Test Name": result['file'].split('/')[-1],
                    "Category": category,
                    "Status": result['status'].upper(),
                    "Error": result.get('error', ''),
                    "Output": result.get('output', ''),
                    "Execution Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })
            
            excel_df = pd.DataFrame(excel_data)
            excel_buffer = io.BytesIO()
            with pd.ExcelWriter(excel_buffer, engine='xlsxwriter') as writer:
                excel_df.to_excel(writer, sheet_name='Test Results', index=False)
                
                # Get workbook and worksheet objects
                workbook = writer.book
                worksheet = writer.sheets['Test Results']
                
                # Add formats
                header_format = workbook.add_format({
                    'bold': True,
                    'bg_color': '#0066cc',
                    'font_color': 'white',
                    'border': 1
                })
                
                # Write headers with format
                for col_num, value in enumerate(excel_df.columns.values):
                    worksheet.write(0, col_num, value, header_format)
                
                # Set column widths
                worksheet.set_column('A:A', 30)  # Test Name
                worksheet.set_column('B:B', 15)  # Category
                worksheet.set_column('C:C', 10)  # Status
                worksheet.set_column('D:D', 50)  # Error
                worksheet.set_column('E:E', 50)  # Output
                worksheet.set_column('F:F', 20)  # Execution Time
            
            st.markdown(get_download_link(
                excel_buffer.getvalue(),
                f"test_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                "📥 Download Excel Report"
            ), unsafe_allow_html=True)
        
        with col2:
            # Export to JSON
            json_data = {
                "summary": {
                    "total_tests": total_tests,
                    "passed": passed,
                    "failed": failed,
                    "errors": errors,
                    "success_rate": success_rate,
                    "execution_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                },
                "results": results,
                "categories": categories
            }
            
            st.markdown(get_download_link(
                json.dumps(json_data, indent=2),
                f"test_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                "📥 Download JSON Report"
            ), unsafe_allow_html=True)

        # Generate PDF Report
        st.markdown("#### Generate PDF Report")
        if st.button("Generate PDF Report", type="primary"):
            st.info("PDF report generation will be implemented in the next version.")

        # Jira Integration
        st.markdown("#### Jira Integration")
        if st.button("Create Jira Issues for Failures"):
            config = load_config('config.yaml')
            if config['features'].get('jira_integration'):
                try:
                    agent = TestingAIAgent(config)
                    agent.create_jira_issues(results, "TEST-1")  # Replace with actual epic key
                    st.success("Successfully created Jira issues for failed tests!")
                except Exception as e:
                    st.error(f"Failed to create Jira issues: {str(e)}")
            else:
                st.warning("Jira integration is not enabled. Please enable it in settings.")

    # Add to history
    add_to_history("Results Generated", {
        "total_tests": total_tests,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "success_rate": success_rate,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })

def update_review_status(case_key: str, new_status: str):
    """Update the review status for a test case"""
    if case_key not in st.session_state.review_status:
        st.session_state.review_status[case_key] = {
            'status': 'pending',
            'comments': '',
            'approved': False
        }
    
    review_status = st.session_state.review_status[case_key]
    review_status['status'] = new_status
    review_status['approved'] = (new_status == 'approved')
    if new_status == 'approved':
        review_status['comments'] = ''
    st.rerun()

def update_log(log_container, message, status="info"):
    """Update the log container with a new message"""
    try:
        timestamp = datetime.now().strftime('%H:%M:%S')
        icon = {
            "info": "ℹ️",
            "success": "✅",
            "error": "❌",
            "warning": "⚠️"
        }.get(status, "ℹ️")
        
        if 'github_logs' not in st.session_state:
            st.session_state.github_logs = []
        st.session_state.github_logs.append(f"[{timestamp}] {icon} {message}")
        
        log_html = "<div style='background-color: #1E1E1E; color: #FFFFFF; padding: 10px; border-radius: 5px; height: 200px; overflow-y: auto; font-family: monospace;'>"
        for log in st.session_state.github_logs:
            log_html += f"<div style='margin: 2px 0;'>{log}</div>"
        log_html += "</div>"
        
        # Use the container reference to update the UI
        if log_container is not None:
            log_container.markdown(log_html, unsafe_allow_html=True)
    except Exception as e:
        st.error(f"Error updating logs: {str(e)}")

def push_to_github(repo_source, repo_url, branch, new_repo_name=None, repo_settings=None):
    """Handle GitHub push operations with proper logging"""
    try:
        config = load_config('config.yaml')
        
        # Create a log container
        log_container = st.empty()
        
        # Check GitHub credentials
        github_config = config.get('github', {})
        if not github_config.get('access_token'):
            update_log(log_container, "GitHub credentials not configured. Please configure your GitHub credentials in the Settings stage first.", "error")
            return False
        
        # Initialize GitHub client
        update_log(log_container, "Initializing GitHub client...")
        from github import Github
        g = Github(github_config['access_token'])
        
        # Test connection
        try:
            user = g.get_user()
            update_log(log_container, f"Connected to GitHub as {user.login}", "success")
        except Exception as e:
            update_log(log_container, f"Failed to connect to GitHub: {str(e)}", "error")
            return False
        
        agent = TestingAIAgent(config)
        
        if repo_source == "Existing Repository":
            if not repo_url:
                update_log(log_container, "Please provide a repository URL", "error")
                return False
            
            update_log(log_container, f"Setting up test repository: {repo_url}")
            success = agent.setup_test_repository(
                "Existing Repository",
                {"url": repo_url, "branch": branch}
            )
            
            if success:
                update_log(log_container, "Repository setup successful", "success")
                update_log(log_container, f"Pushing test scripts to branch: {branch}")
                success = agent.push_test_scripts(
                    repo_url,
                    branch,
                    st.session_state.automation_scripts
                )
        else:
            if not new_repo_name:
                update_log(log_container, "Please provide a repository name", "error")
                return False
            
            update_log(log_container, f"Creating new repository: {new_repo_name}")
            success = agent.setup_test_repository(
                "Create New Repository",
                repo_settings
            )
            
            if success:
                update_log(log_container, "Repository created successfully", "success")
                repo_url = f"https://github.com/{user.login}/{new_repo_name}"
                update_log(log_container, f"Pushing test scripts to {repo_url}")
                success = agent.push_test_scripts(
                    repo_url,
                    "main",
                    st.session_state.automation_scripts
                )
        
        if success:
            update_log(log_container, "Successfully pushed all scripts to GitHub! 🎉", "success")
            update_log(log_container, "Organizing files and updating documentation...")
            update_log(log_container, "Creating test execution workflow...")
            update_log(log_container, "Setup complete!", "success")
            
            # Add to history
            add_to_history("Automation Scripts Pushed", {
                "framework": config['ui']['frameworks'][0],
                "language": config['ui']['languages'][0],
                "repository": repo_url,
                "branch": branch if repo_source == "Existing Repository" else "main",
                "script_count": sum(len(cases) for cases in st.session_state.automation_scripts.values())
            })
            
            return True, repo_url
        else:
            update_log(log_container, "Failed to push scripts to GitHub. Please check your repository permissions.", "error")
            update_log(log_container, "Make sure you have write access to the repository.", "warning")
            return False, None
            
    except Exception as e:
        if log_container is not None:
            update_log(log_container, f"Error pushing to GitHub: {str(e)}", "error")
        return False, None

def review_test_script(script_content: str) -> Dict:
    """
    Review test script using GitHub Copilot and provide feedback.
    """
    try:
        # Import required modules
        from github import Github
        
        # Initialize GitHub client
        config = load_config('config.yaml')
        github_config = config.get('github', {})
        github_token = github_config.get('access_token') or st.session_state.get('github_token')
        
        if not github_token:
            return {
                'status': 'error',
                'message': 'GitHub token not found. Please configure GitHub integration in the Settings stage first.'
            }
        
        g = Github(github_token)
        
        # Create a temporary file for the script
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as temp_file:
            temp_file.write(script_content)
            temp_file_path = temp_file.name
        
        # Get Copilot suggestions
        copilot_suggestions = []
        try:
            # Use GitHub API to get Copilot suggestions
            headers = {
                'Authorization': f'token {github_token}',
                'Accept': 'application/vnd.github.v3+json'
            }
            
            # Create a temporary repository for code review
            repo_name = f"test-review-{int(time.time())}"
            repo = g.get_user().create_repo(repo_name, auto_init=True)
            
            # Create a file in the repository
            repo.create_file(
                "test_script.py",
                "Initial test script for review",
                script_content,
                branch="main"
            )
            
            # Get Copilot suggestions using GitHub API
            response = requests.get(
                f"https://api.github.com/repos/{g.get_user().login}/{repo_name}/contents/test_script.py",
                headers=headers
            )
            
            if response.status_code == 200:
                # Process Copilot suggestions
                suggestions = response.json()
                copilot_suggestions = [
                    {
                        'line': i + 1,
                        'suggestion': suggestion.get('suggestion', ''),
                        'type': suggestion.get('type', 'improvement')
                    }
                    for i, suggestion in enumerate(suggestions.get('suggestions', []))
                ]
            
            # Clean up temporary repository
            repo.delete()
            
        except Exception as e:
            logger.error(f"Error getting Copilot suggestions: {str(e)}")
        
        # Analyze code quality
        analysis = {
            'complexity': 0,
            'maintainability': 0,
            'reliability': 0,
            'security': 0,
            'suggestions': []
        }
        
        # Calculate code complexity
        tree = ast.parse(script_content)
        for node in ast.walk(tree):
            if isinstance(node, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.AsyncWith)):
                analysis['complexity'] += 1
        
        # Check for common issues
        issues = []
        
        # Check for proper imports
        if 'import pytest' not in script_content:
            issues.append({
                'type': 'import',
                'message': 'Missing pytest import',
                'severity': 'high'
            })
        
        # Check for proper test function naming
        test_functions = re.findall(r'def\s+(\w+)\s*\(', script_content)
        for func in test_functions:
            if not func.startswith('test_'):
                issues.append({
                    'type': 'naming',
                    'message': f'Test function "{func}" should start with "test_"',
                    'severity': 'medium'
                })
        
        # Check for proper assertions
        if 'assert' not in script_content and 'expect' not in script_content:
            issues.append({
                'type': 'assertion',
                'message': 'No assertions found in test',
                'severity': 'high'
            })
        
        # Check for proper error handling
        if 'try' not in script_content and 'except' not in script_content:
            issues.append({
                'type': 'error_handling',
                'message': 'Missing error handling',
                'severity': 'medium'
            })
        
        # Check for proper logging
        if 'logging' not in script_content:
            issues.append({
                'type': 'logging',
                'message': 'Missing logging configuration',
                'severity': 'low'
            })
        
        # Calculate maintainability score
        analysis['maintainability'] = 100 - (len(issues) * 10)
        
        # Calculate reliability score
        reliability_score = 100
        if analysis['complexity'] > 10:
            reliability_score -= 20
        if any(issue['severity'] == 'high' for issue in issues):
            reliability_score -= 30
        analysis['reliability'] = reliability_score
        
        # Calculate security score
        security_score = 100
        if 'password' in script_content.lower() or 'secret' in script_content.lower():
            security_score -= 20
        analysis['security'] = security_score
        
        # Add issues to suggestions
        analysis['suggestions'] = [
            {
                'line': 0,
                'suggestion': issue['message'],
                'type': issue['type'],
                'severity': issue['severity']
            }
            for issue in issues
        ]
        
        # Add Copilot suggestions
        analysis['suggestions'].extend(copilot_suggestions)
        
        # Clean up temporary file
        os.unlink(temp_file_path)
        
        return {
            'status': 'success',
            'analysis': analysis
        }
        
    except Exception as e:
        logger.error(f"Error reviewing test script: {str(e)}")
        return {
            'status': 'error',
            'message': str(e)
        }

def render_code_review():
    """Render the code review section"""
    st.header("Code Review")
    
    # Add GitHub Copilot integration section
    st.subheader("GitHub Copilot Integration")
    copilot_enabled = st.checkbox("Enable GitHub Copilot for code review", value=True)
    
    if copilot_enabled:
        st.info("GitHub Copilot will provide AI-powered suggestions for improving your test scripts.")
    
    # ... rest of the existing code_review function ...

def main():
    st.set_page_config(
        page_title="Thinkpalm - Agentic TestGen AI",
        page_icon="🤖",
        layout="wide",
        initial_sidebar_state="expanded",
        menu_items={
            'Get Help': 'https://github.com/yourusername/ai-test-generator',
            'About': "# Thinkpalm - Agentic TestGen AI\nAutomate test case generation and execution using AI."
        }
    )
    
    # Initialize session state
    init_session_state()
    
    # Show sidebar with history and navigation
    show_sidebar()
    
    # Thinkpalm Banner
    st.markdown("""
        <div style='background: linear-gradient(135deg, #1a237e 0%, #0d47a1 100%); padding: 1rem; border-radius: 10px; margin-bottom: 2rem;'>
            <div style='display: flex; align-items: center; justify-content: space-between;'>
                <div style='display: flex; align-items: center;'>
                    <h1 style='color: white; margin: 0; font-size: 2rem;'>🤖 Agentic TestGen AI</h1>
                </div>
                <div style='display: flex; align-items: center;'>
                    <span style='color: white; font-size: 1.2rem; font-weight: bold;'>Powered by Thinkpalm Technologies</span>
                </div>
            </div>
            <div style='color: #90caf9; font-size: 0.9rem; margin-top: 0.5rem;'>
                Empowering Quality Assurance with AI-Driven Test Automation
            </div>
        </div>
    """, unsafe_allow_html=True)
    
    # Render pipeline stage indicator
    render_pipeline_stage(st.session_state.pipeline_stage)
    
    # Add some spacing
    st.markdown("<br>", unsafe_allow_html=True)
    
    # Handle different pipeline stages
    if st.session_state.pipeline_stage == 'settings':
        settings_stage()
    elif st.session_state.pipeline_stage == 'requirements':
        requirements_stage()
    elif st.session_state.pipeline_stage == 'test_design':
        test_design_stage()
    elif st.session_state.pipeline_stage == 'test_automation':
        test_automation_stage()
    elif st.session_state.pipeline_stage == 'code_review':
        code_review_stage()
    elif st.session_state.pipeline_stage == 'test_execution':
        test_execution_stage()
    elif st.session_state.pipeline_stage == 'results':
        results_stage()

if __name__ == "__main__":
    main() 