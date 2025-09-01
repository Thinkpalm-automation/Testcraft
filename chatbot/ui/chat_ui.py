import streamlit as st
from typing import Dict
from .components import (
    render_sidebar,
    render_chat_header,
    render_chat_messages,
    render_chat_input
)

class ChatUI:
    def __init__(self, agent):
        self.agent = agent
        self._initialize_session_state()

    def _initialize_session_state(self):
        """Initialize session state variables"""
        if "messages" not in st.session_state:
            st.session_state.messages = []
        if "current_user_story" not in st.session_state:
            st.session_state.current_user_story = None

    def render(self):
        """Render the chat interface"""
        # Render sidebar
        render_sidebar()
        
        # Render main chat area
        render_chat_header()
        render_chat_messages(st.session_state.messages)
        
        # Chat input
        if prompt := render_chat_input():
            # Add user message to chat
            st.session_state.messages.append({"role": "user", "content": prompt})
            
            # Get bot response
            response = self.agent.process_message(prompt)
            
            # Add bot response to chat
            st.session_state.messages.append({"role": "assistant", "content": response})
            
            # Rerun to update chat display
            st.rerun() 