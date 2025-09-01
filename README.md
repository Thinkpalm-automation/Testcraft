# Agnetic AI

A Python-based AI chatbot application with a modern web interface built using Streamlit.

## Features

- 🤖 AI-powered chatbot with multiple model support
- 💬 Real-time chat interface
- 🎨 Modern, responsive UI
- ⚙️ Configurable settings
- 📊 Dashboard with analytics
- 🔧 Easy setup and deployment

## Installation

### Prerequisites

- Python 3.8 or higher
- Git

### Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/agnetic-ai.git
   cd agnetic-ai
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv venv
   ```

3. **Activate the virtual environment**
   
   **Windows:**
   ```bash
   venv\Scripts\activate
   ```
   
   **macOS/Linux:**
   ```bash
   source venv/bin/activate
   ```

4. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

5. **Configure the application**
   
   Copy the example configuration and edit it:
   ```bash
   cp config.yaml.example config.yaml
   ```
   
   Edit `config.yaml` with your API keys and settings.

## Usage

### Starting the Application

**Option 1: Using the provided scripts**

**Windows:**
```bash
start_chat.bat
```

**macOS/Linux:**
```bash
./start_chat.sh
```

**Option 2: Manual start**
```bash
streamlit run app.py
```

### Accessing the Application

Once started, open your web browser and navigate to:
```
http://localhost:8501
```

## Project Structure

```
agnetic-ai/
├── app.py                 # Main Streamlit application
├── ai_client.py          # AI client implementation
├── dashboard.py          # Dashboard functionality
├── ui.py                 # UI components
├── config.yaml           # Configuration file
├── requirements.txt      # Python dependencies
├── chatbot/              # Chatbot module
│   ├── core/            # Core chatbot functionality
│   ├── ui/              # UI components
│   └── utils/           # Utility functions
├── venv/                # Virtual environment (not in repo)
└── README.md            # This file
```

## Configuration

The application uses `config.yaml` for configuration. Key settings include:

- **API Keys**: Configure your AI service API keys
- **Model Settings**: Choose your preferred AI model
- **UI Settings**: Customize the interface appearance
- **Chat Settings**: Configure chat behavior and limits

## Development

### Running in Development Mode

```bash
python watch_app.py
```

This will start the application in development mode with auto-reload.

### Project Dependencies

Key dependencies include:
- `streamlit` - Web framework
- `openai` - OpenAI API client
- `requests` - HTTP library
- `pyyaml` - YAML configuration
- `pandas` - Data manipulation

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add some amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Support

If you encounter any issues or have questions, please:

1. Check the [Issues](https://github.com/yourusername/agnetic-ai/issues) page
2. Create a new issue with detailed information
3. Include your configuration (without sensitive data) and error logs

## Acknowledgments

- Built with [Streamlit](https://streamlit.io/)
- AI powered by various language models
- Icons and UI components from various open-source libraries
