# Terminal AI

A modular CLI application that converts natural language instructions into terminal commands using AWS Bedrock.

## Features

- 🤖 Natural language to CLI command conversion
- 🔌 Modular provider architecture (easily add new AI providers)
- ⚙️ Configurable settings via environment variables
- 🎨 Beautiful terminal output with Rich
- 🔒 Safe command execution with confirmation prompts

## Installation (Python)

```bash
# Clone the repository
git clone <your-repo-url>
cd terminalAI

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install in development mode
pip install -e ".[dev]"
```

## Go Version

There is also a minimal Go implementation of the CLI that talks directly to AWS Bedrock.

### Prerequisites

- Go 1.21 or newer
- AWS credentials configured (same as for the Python version)

### Build

From the project root:

```bash
# Build for current platform
make build

# Build for macOS (Intel)
make build-mac-amd64

# Build for macOS (Apple Silicon)
make build-mac-arm64

# Build for Windows (x86_64)
make build-windows
```

The binaries are placed in the `bin/` directory (for example, `bin/terminal-ai-go-windows-amd64.exe`).

### Usage (Go CLI)

```bash
# Basic usage
./bin/terminal-ai-go "list all files in current directory"

# Execute the command (with confirmation unless disabled via env)
./bin/terminal-ai-go --execute "show disk usage"

# Skip confirmation prompt
./bin/terminal-ai-go --execute --yes "show system info"

# Verbose output
./bin/terminal-ai-go --verbose "git commit with message about fixing login bug"
```

## Configuration

Create a `.env` file in the project root:

```env
# AWS Configuration
AWS_REGION=us-east-1
AWS_PROFILE=default

# Bedrock Configuration
BEDROCK_MODEL_ID=anthropic.claude-3-sonnet-20240229-v1:0

# App Configuration
TERMINAL_AI_CONFIRM_BEFORE_EXECUTE=true
TERMINAL_AI_VERBOSE=false
```

Or set environment variables directly.

## Usage

```bash
# Basic usage
terminal-ai "list all files in current directory"
tai "find all python files modified in the last week"

# Execute the command directly (with confirmation)
terminal-ai --execute "show disk usage"

# Skip confirmation prompt
terminal-ai --execute --yes "show system info"

# Use a specific provider
terminal-ai --provider bedrock "compress all images in this folder"

# Verbose output
terminal-ai --verbose "git commit with message about fixing login bug"
```

## Architecture

```
src/terminal_ai/
├── main.py              # Entry point
├── cli.py               # CLI argument handling
├── config.py            # Configuration management
├── providers/           # AI provider implementations
│   ├── base.py          # Abstract base provider
│   └── bedrock.py       # AWS Bedrock provider
├── services/            # Business logic
│   └── command_generator.py
├── plugins/             # Plugin system for extensions
│   └── base.py
└── utils/               # Utility functions
    └── helpers.py
```

## Extending

### Adding a new AI Provider

1. Create a new file in `src/terminal_ai/providers/`
2. Inherit from `BaseProvider`
3. Implement the `generate_command` method
4. Register in `providers/__init__.py`

Example:

```python
from terminal_ai.providers.base import BaseProvider

class OpenAIProvider(BaseProvider):
    name = "openai"
    
    async def generate_command(self, instruction: str) -> str:
        # Implementation here
        pass
```

### Adding Plugins

Create a new plugin by implementing the `BasePlugin` interface:

```python
from terminal_ai.plugins.base import BasePlugin

class MyPlugin(BasePlugin):
    name = "my-plugin"
    
    def pre_process(self, instruction: str) -> str:
        # Modify instruction before sending to AI
        return instruction
    
    def post_process(self, command: str) -> str:
        # Modify command after receiving from AI
        return command
```

## License

MIT
