import streamlit as st
import pandas as pd
from typing import Dict
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import yaml
import os

def load_config(config_path: str) -> Dict:
    """Load configuration from YAML file"""
    if os.path.exists(config_path):
        with open(config_path, 'r', encoding='utf-8') as file:
            return yaml.safe_load(file)
    return {}

def save_config(config: Dict, config_path: str):
    """Save configuration to YAML file"""
    with open(config_path, 'w', encoding='utf-8') as file:
        yaml.dump(config, file, default_flow_style=False)

def render_model_config_dashboard():
    """Render the model configuration dashboard"""
    st.markdown("### 🤖 AI Model Configuration")
    
    # Load current config
    config = load_config('config.yaml')
    ai_config = config.get('ai', {})
    
    # Provider Selection
    provider = st.selectbox(
        "AI Provider",
        ["OpenSource Models", "Ollama", "OpenAI", "Azure OpenAI", "Anthropic"],
        index=["OpenSource Models", "Ollama", "OpenAI", "Azure OpenAI", "Anthropic"].index(
            ai_config.get('provider', 'OpenSource Models')
        ),
        help="Select the AI provider to use"
    )
    
    # Show API key input only for paid providers
    if provider in ["OpenAI", "Azure OpenAI", "Anthropic"]:
        api_key = st.text_input(
            "API Key",
            type="password",
            value=ai_config.get('api_key', ''),
            help=f"Enter your {provider} API key"
        )
    else:
        api_key = ""
    
    # Model Selection based on provider
    if provider == "OpenSource Models":
        model = st.selectbox(
            "Model",
            ["FLAN-T5", "LLaMA2", "Mistral"],
            index=["FLAN-T5", "LLaMA2", "Mistral"].index(ai_config.get('model_name', 'FLAN-T5')),
            help="Select the open source model to use"
        )
    elif provider == "Ollama":
        model = st.selectbox(
            "Model",
            ["llama2", "mistral", "codellama"],
            index=["llama2", "mistral", "codellama"].index(ai_config.get('model_name', 'llama2')),
            help="Select the Ollama model to use"
        )
    elif provider == "OpenAI":
        model = st.selectbox(
            "Model",
            ["gpt-4", "gpt-3.5-turbo"],
            index=["gpt-4", "gpt-3.5-turbo"].index(ai_config.get('model_name', 'gpt-4')),
            help="Select the OpenAI model to use"
        )
    elif provider == "Azure OpenAI":
        model = st.selectbox(
            "Model",
            ["gpt-4", "gpt-35-turbo"],
            index=["gpt-4", "gpt-35-turbo"].index(ai_config.get('model_name', 'gpt-4')),
            help="Select the Azure OpenAI model to use"
        )
    else:  # Anthropic
        model = st.selectbox(
            "Model",
            ["claude-3-opus", "claude-3-sonnet"],
            index=["claude-3-opus", "claude-3-sonnet"].index(ai_config.get('model_name', 'claude-3-sonnet')),
            help="Select the Anthropic model to use"
        )
    
    # Update models for different stages
    st.markdown("#### Model Selection by Stage")
    col1, col2, col3 = st.columns(3)
    
    with col1:
        requirements_model = st.selectbox(
            "Requirements Analysis",
            [model],  # Use the selected model
            help="Model for analyzing requirements"
        )
    
    with col2:
        test_design_model = st.selectbox(
            "Test Design",
            [model],  # Use the selected model
            help="Model for generating test cases"
        )
    
    with col3:
        test_automation_model = st.selectbox(
            "Test Automation",
            [model],  # Use the selected model
            help="Model for generating automation scripts"
        )
    
    # Save button
    if st.button("Save Model Configuration", type="primary"):
        # Update config
        config['ai'] = {
            'provider': provider,
            'model_name': model,
            'models': {
                'Requirements Analysis': requirements_model,
                'Test Design': test_design_model,
                'Test Automation': test_automation_model
            },
            'temperature': ai_config.get('temperature', 0.7),
            'max_tokens': ai_config.get('max_tokens', 2000)
        }
        
        # Add API key only for paid providers
        if provider in ["OpenAI", "Azure OpenAI", "Anthropic"] and api_key:
            config['ai']['api_key'] = api_key
        
        # Update features
        config['features']['openai_integration'] = provider in ["OpenAI", "Azure OpenAI", "Anthropic"]
        
        # Save to file
        with open('config.yaml', 'w') as f:
            yaml.dump(config, f, default_flow_style=False)
        
        st.success("Model configuration saved successfully!")
        add_to_history("Model Configuration Updated", {
            "provider": provider,
            "model": model
        })

def render_system_overview():
    """Render system overview dashboard"""
    st.subheader("📊 System Overview")
    
    # Key Metrics
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            "Test Cases Generated",
            len(st.session_state.get('test_cases', {})),
            "↑ 15%"
        )
    
    with col2:
        total_executions = sum(
            len(results) for results in st.session_state.get('test_results', {}).values()
        )
        st.metric(
            "Tests Executed",
            total_executions,
            "↑ 8%"
        )
    
    with col3:
        success_rate = calculate_success_rate(st.session_state.get('test_results', {}))
        st.metric(
            "Success Rate",
            f"{success_rate:.1f}%",
            f"{'↑' if success_rate > 80 else '↓'} {abs(success_rate - 80):.1f}%"
        )
    
    with col4:
        avg_duration = calculate_avg_duration(st.session_state.get('test_results', {}))
        st.metric(
            "Avg. Duration",
            f"{avg_duration:.2f}s",
            "↓ 0.5s"
        )
    
    # Test Categories Distribution
    st.markdown("### Test Coverage by Category")
    category_data = get_category_distribution(st.session_state.get('test_cases', {}))
    if category_data:
        fig = px.pie(
            values=list(category_data.values()),
            names=list(category_data.keys()),
            title="Test Case Distribution"
        )
        st.plotly_chart(fig)
    
    # Test Results Timeline
    st.markdown("### Test Execution Results")
    results_df = get_results_timeline(st.session_state.get('test_results', {}))
    if not results_df.empty:
        fig = px.line(
            results_df,
            x='timestamp',
            y=['pass_rate', 'fail_rate'],
            title="Test Results Timeline"
        )
        st.plotly_chart(fig)

def save_model_config(provider: str, auth_method: str, auth_details: Dict, selected_models: Dict, mock_mode: bool):
    """Save model configuration to config.yaml"""
    config = load_config('config.yaml')
    
    # Update AI configuration
    config['ai'] = {
        'provider': provider,
        'auth_method': auth_method,
        'models': selected_models,
        'temperature': 0.7,
        'max_tokens': 2000,
        'model_name': selected_models.get('Test Design', 'gpt-3.5-turbo')
    }
    
    # Add authentication details based on provider and method
    if provider == "Ollama":
        config['ai']['ollama_url'] = auth_details.get('ollama_url', 'http://localhost:11434')
    else:
        if auth_method == "API Key":
            config['ai']['api_key'] = auth_details.get('api_key', '')
        else:
            config['ai']['username'] = auth_details.get('username', '')
            config['ai']['password'] = auth_details.get('password', '')
    
    # Update features
    if 'features' not in config:
        config['features'] = {}
    config['features']['mock_mode'] = mock_mode
    config['features']['ai_integration'] = True
    
    # Save configuration
    save_config(config, 'config.yaml')

def calculate_success_rate(results: Dict) -> float:
    """Calculate overall test success rate"""
    if not results:
        return 0.0
    
    total = 0
    passed = 0
    for env_results in results.values():
        for result in env_results:
            total += 1
            if result['status'] == 'PASS':
                passed += 1
    
    return (passed / total * 100) if total > 0 else 0.0

def calculate_avg_duration(results: Dict) -> float:
    """Calculate average test duration"""
    if not results:
        return 0.0
    
    durations = []
    for env_results in results.values():
        for result in env_results:
            if 'duration' in result:
                durations.append(result['duration'])
    
    return sum(durations) / len(durations) if durations else 0.0

def get_category_distribution(test_cases: Dict) -> Dict:
    """Get distribution of test cases by category"""
    distribution = {}
    for category, cases in test_cases.items():
        distribution[category] = len(cases)
    return distribution

def get_results_timeline(results: Dict) -> pd.DataFrame:
    """Create timeline of test results"""
    timeline_data = []
    for env, env_results in results.items():
        total = len(env_results)
        if total > 0:
            passed = sum(1 for r in env_results if r['status'] == 'PASS')
            failed = sum(1 for r in env_results if r['status'] == 'FAIL')
            timeline_data.append({
                'timestamp': datetime.now(),
                'environment': env,
                'pass_rate': (passed / total) * 100,
                'fail_rate': (failed / total) * 100
            })
    
    return pd.DataFrame(timeline_data)

def update_config(new_config: Dict):
    """Update configuration file with new settings"""
    config = load_config('config.yaml')
    config.update(new_config)
    save_config(config, 'config.yaml') 