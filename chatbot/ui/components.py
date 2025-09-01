import streamlit as st

def render_sidebar():
    """Render the sidebar with settings and info"""
    with st.sidebar:
        st.title("🤖 Settings")
        st.markdown("---")
        
        # Test Categories
        st.subheader("Test Categories")
        categories = [
            "Functional", "Security", "Performance",
            "Accessibility", "Integration", "API",
            "Boundary", "Negative", "Regression"
        ]
        selected_categories = st.multiselect(
            "Select test categories",
            categories,
            default=["Functional"]
        )
        
        st.markdown("---")
        
        # Clear Chat
        if st.button("Clear Chat", type="primary"):
            st.session_state.messages = []
            st.rerun()

def render_chat_header():
    """Render the chat header"""
    st.markdown(
        """
        <h1 style='text-align: center; margin-bottom: 30px'>
            🤖 Test Case Generator Chat
        </h1>
        """,
        unsafe_allow_html=True
    )

def render_chat_messages(messages):
    """Render chat messages"""
    for message in messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

def render_chat_input():
    """Render chat input and return user input"""
    return st.chat_input(
        "Describe your feature or paste user story...",
        key="chat_input"
    ) 