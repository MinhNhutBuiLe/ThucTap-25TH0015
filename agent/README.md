# Optional AI service

The website does not load or expose this module. `assistant.py` contains the previous Northwind assistant logic for future, separately configured integration work. Its imports point to the website's database helpers, so importing it requires the project dependencies and a valid `DATABASE_URL`; API handlers are intentionally not registered by the web app.

Install `agent/requirements.txt` only when working on this integration. Copy `.env.example` to `.env` inside this folder to configure AI providers. Never commit the resulting `.env` file or credentials.
