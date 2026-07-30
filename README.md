<h1 align="center">DevMind</h1>

<p align="center">
  <strong>AI-powered codebase assistant for indexing public GitHub repositories and asking grounded questions about the code.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11+-3776ab?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-18-61dafb?style=for-the-badge&logo=react&logoColor=black" alt="React" />
  <img src="https://img.shields.io/badge/LangGraph-0.2-1a1a2e?style=for-the-badge" alt="LangGraph" />
  <img src="https://img.shields.io/badge/Gemini-2.5_Flash--Lite-4285f4?style=for-the-badge&logo=google&logoColor=white" alt="Gemini" />
  <img src="https://img.shields.io/badge/ChromaDB-Vector_Store-orange?style=for-the-badge" alt="ChromaDB" />
</p>

DevMind lets you paste a GitHub repository URL, indexes the codebase, and opens a chat interface backed by retrieval-augmented generation. Answers are grounded in indexed files and can cite the relevant code context.

## Features

- RAG-powered code search over functions, classes, modules, and source files.
- Gemini 2.5 Flash-Lite chat responses with retrieved code context.
- tree-sitter based parsing for common programming languages.
- ChromaDB vector storage with local sentence-transformer embeddings.
- Server-sent events for ingestion progress and streamed chat responses.
- Sandboxed code execution through Docker, with subprocess fallback for local development.
- React and Tailwind interface with repository history, file browsing, cancellation, and settings controls.

## Tech Stack

| Layer | Technology |
| --- | --- |
| LLM | Google Gemini 2.5 Flash-Lite |
| Agent | LangGraph + LangChain |
| Backend | FastAPI |
| Vector DB | ChromaDB |
| Embeddings | sentence-transformers (`all-MiniLM-L6-v2`) |
| Code parsing | tree-sitter |
| Sandbox | Docker SDK for Python |
| Frontend | React 18 + Vite |
| Styling | Tailwind CSS |
| State | Zustand |
| Streaming | Server-Sent Events |

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+
- Git
- Docker, optional but recommended for sandboxed execution
- Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

### Backend

```bash
cd backend
cp .env.example .env
# Edit .env and set GEMINI_API_KEY.

python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

On macOS or Linux, activate the virtual environment with:

```bash
source venv/bin/activate
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### Docker Compose

```bash
docker-compose up --build
```

The frontend is served on `http://localhost:5173` and the backend on `http://localhost:8000`.

## Configuration

Create `backend/.env` from `backend/.env.example`.

| Variable | Default | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | required | Gemini API key used by the chat agent. |
| `GEMINI_MODEL` | `gemini-2.5-flash-lite` | Chat model used by LangChain. |
| `CHROMA_DB_PATH` | `./chroma_db` | Local ChromaDB persistence directory. |
| `REPOS_TEMP_PATH` | `./tmp/devmind_repos` | Temporary clone directory for indexed repositories. |
| `MAX_REPO_SIZE_MB` | `200` | Maximum cloned repository size. |
| `ALLOWED_ORIGINS` | `http://localhost:5173,http://localhost:3000` | Comma-separated CORS allowlist. |
| `DOCKER_SANDBOX_TIMEOUT` | `10` | Sandbox execution timeout in seconds. |

## API

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/api/ingest` | Index a GitHub repository. |
| `GET` | `/api/ingest/status/{repo_id}` | Stream ingestion progress. |
| `POST` | `/api/chat` | Stream an AI response for a repository. |
| `POST` | `/api/execute` | Execute code in the sandbox. |
| `GET` | `/api/repos` | List indexed repositories. |
| `GET` | `/api/repos/{repo_id}/files` | List indexed file paths. |
| `DELETE` | `/api/repos/{repo_id}` | Delete an indexed repository. |
| `GET` | `/api/health` | Health check. |

## Tests

From `backend/`:

```bash
python smoke_test.py
python test_devmind.py
```

`test_devmind_full.py` contains the broader 42-check suite. It expects the backend server to be running at `DEVMIND_TEST_BASE_URL` or `http://localhost:8000`.

From `frontend/`:

```bash
npm run build
```

## Project Structure

```text
devmind/
  backend/
    main.py
    agent/
    db/
    ingestion/
    models/
    sandbox/
    smoke_test.py
    test_devmind.py
    test_devmind_full.py
  frontend/
    src/
      components/
      hooks/
      store/
      App.jsx
      index.css
    index.html
  docker-compose.yml
```

## Security Notes

The sandbox runs code with strict limits when Docker is available:

- 128 MB memory limit
- network disabled
- read-only filesystem except `/tmp`
- process count limit
- dropped Linux capabilities
- execution timeout

The subprocess fallback is useful for local development, but Docker should be used for untrusted code.

## License

MIT License.
