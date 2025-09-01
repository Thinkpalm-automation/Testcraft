# Get the script directory
$scriptPath = Split-Path -Parent $MyInvocation.MyCommand.Path

# Change to script directory
Set-Location $scriptPath

# Install required packages
pip install streamlit openai python-dotenv pyyaml

# Create required directories if they don't exist
New-Item -ItemType Directory -Force -Path chatbot\config | Out-Null
New-Item -ItemType Directory -Force -Path chatbot\core | Out-Null
New-Item -ItemType Directory -Force -Path chatbot\ui | Out-Null
New-Item -ItemType Directory -Force -Path chatbot\utils | Out-Null

# Copy necessary files with error handling
if (Test-Path ai_client.py) {
    try {
        Copy-Item -Path ai_client.py -Destination chatbot\core\ai_client.py -Force
        Write-Host "Copied ai_client.py successfully"
    } catch {
        Write-Error "Failed to copy ai_client.py: $_"
    }
}

if (Test-Path config.yaml) {
    try {
        Copy-Item -Path config.yaml -Destination chatbot\config\config.yaml -Force
        Write-Host "Copied config.yaml successfully"
    } catch {
        Write-Error "Failed to copy config.yaml: $_"
    }
}

# Get Python path
$pythonPath = (Get-Command python).Source

# Change to chatbot directory and run
Set-Location (Join-Path $scriptPath "chatbot")
& $pythonPath -m streamlit run main.py 