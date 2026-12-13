# Deploy the sourcing agent

The live frontend is a Vercel project rooted at `frontend/`. Its API is a separate Docker Space. Ship the backend update before the frontend update so both callers receive the new search behavior.

## Hugging Face Space

1. Clone [AMD8/Agent](https://huggingface.co/spaces/AMD8/Agent). Copy the GitHub checkout's `backend/app/`, `backend/groq_agent.py`, `backend/start_enhanced_server.py`, and `backend/requirements.txt` into the Space root. Keep the Space's `Dockerfile` and `README.md`, which specify the runtime and Space configuration.
2. In Space Settings, set the variable `SEARCH_PROVIDER=brave` and the secret `BRAVE_SEARCH_API_KEY`. Set `GROQ_API_KEY` as a secret to enable AI. Optional variables include `GROQ_MODEL` and a comma-separated `FRONTEND_ORIGINS` for additional Vercel domains.
3. Commit and push those backend files to the Space. Once it rebuilds, check [the health endpoint](https://amd8-agent.hf.space/health) for `"search_configured": true` and `"search_provider": "brave"`. These fields report configuration. To verify live access, use [the API docs](https://amd8-agent.hf.space/docs) to send a `POST /search-fast` request with `{"description":"Django Python engineer in Delhi","profile_count":5}`.

An empty array means the provider responded and yielded no matching profile URLs within the search limit. A search error identifies missing configuration, denied access, quota, or a provider timeout when known.

## Vercel

Deploy the updated GitHub branch with the project root set to `frontend` and the Framework Preset set to Other. The frontend points to the existing Space URL. If you use a different Space, update `API_BASE` in `frontend/index.html` and configure the Space's frontend origin.

Open [the frontend](https://ai-hiring-agent.vercel.app) and try Fast Search, Search Only, and Run Full Pipeline.

## Other Python hosts

For Railway, Render, Heroku, or DigitalOcean, use the platform's Python or Docker service. From the repository root, install `backend/requirements.txt` and start the API with `uvicorn backend.app.enhanced_main:app --host 0.0.0.0 --port "$PORT"`. Set the same provider variables and secrets in the hosting dashboard, then update the frontend's API URL and allowed origin.
