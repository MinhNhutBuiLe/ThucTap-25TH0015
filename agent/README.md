# Northwind AI assistant

`assistant.py` implements the read-only chat service mounted by `web.app.main`. The browser calls authenticated endpoints on the website; it never receives provider API keys or connects directly to SQL Server or an AI provider.

Create `agent/.env` from `.env.example` to configure Ollama (local) or Gemini (cloud). Install dependencies from the repository root with `python -m pip install -r requirements.txt`. See [`../agent.txt`](../agent.txt) for the complete architecture, setup, privacy boundaries, and operations guide.
