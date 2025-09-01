import streamlit as st
from core.chat_agent import ChatAgent
from utils.config_loader import load_config
from ui.chat_ui import ChatUI

def main():
    st.set_page_config(
        page_title="Test Case Generator Chat",
        page_icon="🤖",
        layout="wide"
    )
    
    # Initialize configuration
    config = load_config()
    
    # Initialize chat agent
    agent = ChatAgent(config)
    
    # Initialize UI
    chat_ui = ChatUI(agent)
    
    # Render chat interface
    chat_ui.render()

if __name__ == "__main__":
    main() 