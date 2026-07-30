# Product Requirements Document (PRD): DevMind

## 1. Document Information
- **Product Name:** DevMind
- **Document Version:** 2.0
- **Status:** Approved
- **Last Updated:** July 2026

## 2. Product Vision & Overview
### 2.1 Elevator Pitch
**DevMind** is an AI-powered, RAG-driven codebase assistant that allows developers to index public GitHub repositories instantly and ask contextually grounded questions about the code. It eliminates the friction of manually reading through sprawling, undocumented codebases by providing an intelligent chat interface backed by Google’s Gemini model.

### 2.2 Problem Statement
Developers spend a disproportionate amount of time reading and understanding existing code when onboarding to new projects, reviewing pull requests, or exploring open-source libraries. Traditional search is limited by keywords, and standard LLM chats hallucinate without direct access to the specific codebase context. 

### 2.3 Solution
DevMind solves this by automatically cloning a provided GitHub URL, parsing its syntax structure, embedding the code chunks into a local vector database, and providing a chat interface that generates precise, cited answers based directly on the actual codebase. It also offers a secure Docker-based sandbox to test generated code snippets in isolation.

## 3. Target Audience & User Personas
1. **The Onboarding Developer (Alex):** Needs to quickly understand the architecture of a new project they just joined. They want to ask "Where are the API routes defined?" or "How is authentication handled?"
2. **The Open-Source Explorer (Taylor):** Researching libraries for a side project. They want to paste a repo URL and ask "Show me an example of how to use the main client class."
3. **The Code Reviewer (Sam):** Needs to understand the blast radius of a complex change. They want to ask "If I change the structure of `UserContext`, what other files are affected?"

## 4. Value Proposition & Business Goals
### 4.1 Key Performance Indicators (KPIs) & Success Metrics
- **Time to First Query (TTFQ):** Time elapsed between pasting a GitHub URL and the user being able to ask their first question (Target: < 2 minutes for a 50MB repo).
- **Answer Accuracy & Grounding:** 95%+ of LLM responses must cite actual, existing files from the ingested codebase.
- **Sandbox Execution Success Rate:** Percentage of code snippets executed correctly in the sandbox without environment failures.
- **System Stability:** Zero crashes during concurrent ingestion of multiple repositories.

## 5. Scope
### 5.1 In Scope (v1.0)
- Ingestion of public GitHub repositories up to a configurable size limit (default 200MB).
- RAG-based chat utilizing Google's Gemini 2.5 Flash-Lite.
- Real-time Server-Sent Events (SSE) streaming for both ingestion progress and chat responses.
- Local vector search via ChromaDB and `sentence-transformers`.
- Secure code execution sandbox using Docker (with local subprocess fallback).
- Web-based UI for repository management, file browsing, and chat interaction.

### 5.2 Out of Scope (For v1.0)
- Private GitHub repository access (OAuth/PAT authentication).
- Webhooks for automatic re-indexing on GitHub push events.
- Multi-user authentication and personalized workspaces.
- Cloud deployment (v1 is designed as a locally run tool).
- Cross-repository querying.

## 6. Detailed Functional Requirements (Epics & User Stories)

### Epic 1: Repository Ingestion & Indexing
- **US 1.1 - URL Input:** As a user, I want to input a public GitHub repository URL so that the system can begin processing it.
- **US 1.2 - Cloning & Validation:** As the system, I must validate the URL, check repo size limits (max 200MB), and clone it temporarily to disk using Git.
- **US 1.3 - AST Code Parsing:** As the system, I must parse supported code files using `tree-sitter` to extract meaningful chunks (classes, functions, methods) rather than arbitrary text splits.
- **US 1.4 - Vector Embeddings:** As the system, I must generate embeddings for these code chunks using `all-MiniLM-L6-v2` and store them in ChromaDB with metadata (filepath, line numbers, language).
- **US 1.5 - Progress Streaming (SSE):** As a user, I want to see a real-time progress bar detailing the current ingestion phase (Cloning, Parsing, Embedding, Completed) so I know the system is working.
- **US 1.6 - Concurrency Prevention:** As the system, I must prevent concurrent ingestions of the exact same repository to avoid race conditions and corrupted indexes.

### Epic 2: Intelligent Chat Interface (RAG)
- **US 2.1 - Context Retrieval:** As a user, when I ask a question, the system must retrieve the top `K` most relevant code chunks from ChromaDB to provide context to the LLM.
- **US 2.2 - Grounded Responses:** As a user, I want the AI to answer my question accurately based on the retrieved code and explicitly cite the file paths and line numbers.
- **US 2.3 - Streamed Output:** As a user, I want the AI's response to stream token-by-token (via SSE) so I don't have to wait for the entire response to generate.
- **US 2.4 - Conversation History:** As a user, I want the chat to remember my previous questions in the current session (sliding window of up to 20 turns) so I can ask follow-up questions without repeating context.

### Epic 3: Secure Code Execution (Sandbox)
- **US 3.1 - Code Block Detection:** As the system, I must detect code blocks in the AI's response that are designated with an `# EXECUTE` comment to trigger execution.
- **US 3.2 - Docker Sandboxing:** As the system, I must run the code in an isolated Docker container (limited to 128MB RAM, no network, read-only filesystem except `/tmp`, dropped capabilities) to protect the host machine.
- **US 3.3 - Fallback Mechanism:** As the system, if Docker is unavailable on the host, I must gracefully fallback to a local subprocess execution and warn the user.
- **US 3.4 - Execution Results:** As a user, I want to see the standard output (`stdout`), standard error (`stderr`), and exit code of the executed snippet directly in the chat interface.

### Epic 4: Application UI & History Management
- **US 4.1 - Sidebar Navigation:** As a user, I want a sidebar that lists all previously indexed repositories so I can easily switch between them.
- **US 4.2 - File Explorer:** As a user, I want to view the file tree of all indexed files within the currently selected repository to understand its structure visually.
- **US 4.3 - Index Deletion:** As a user, I want the ability to delete a repository index to free up ChromaDB space.
- **US 4.4 - System Settings Panel:** As a user, I want a settings panel to verify my system health (Docker availability, ChromaDB connection, Gemini API configuration).
- **US 4.5 - Cancellation:** As a user, I want the ability to cancel an ongoing ingestion process if I change my mind or if it's taking too long.

## 7. Non-Functional Requirements (NFRs)
### 7.1 Performance
- **Startup Time:** The backend should load `sentence-transformers` models into memory on startup to avoid cold-start penalties during the first ingestion.
- **Asynchronous Execution:** Heavy operations (Git cloning, Docker execution, ChromaDB indexing, AST parsing) must run via `asyncio.run_in_executor` to prevent blocking the FastAPI event loop.

### 7.2 Security
- **Sandbox Constraints:** Docker containers must run with `network_mode="none"`, `mem_limit="128m"`, read-only filesystems, and drop all Linux capabilities. Execution must be strictly timed out (default 10 seconds).
- **Payload Limits:** Implement `MaxBodySizeMiddleware` to reject HTTP payloads over 1MB.
- **CORS Policies:** Restrict API access to allowed frontend origins only (configurable via `ALLOWED_ORIGINS` in `.env`).
- **Rate Limiting:** Implement in-memory sliding window rate limiting for critical endpoints.
- **Secrets Management:** Sensitive keys must be read strictly from environment variables and never exposed to the client.

### 7.3 Reliability & Resilience
- **LLM Fallback Strategy:** If the primary LLM model (`gemini-2.5-flash-lite`) encounters errors (e.g., 404s or rate limits), the system should gracefully degrade or attempt fallbacks.
- **Graceful Sandbox Fallback:** If the Docker daemon is down, seamlessly fallback to local subprocesses (with appropriate logging and UI warnings).

## 8. System Architecture & Tech Stack
- **Frontend (User Interface):**
  - React 18 + Vite, Tailwind CSS for styling.
  - Zustand for state management.
  - Markdown rendering via `react-markdown`, `react-syntax-highlighter`, `remark-gfm`, and `rehype-raw`.
- **Backend (API & Agent):**
  - FastAPI (Python 3.11+).
  - LangChain & LangGraph for agent orchestration.
  - `sse-starlette` for server-sent event streaming.
- **Data & AI Layer:**
  - Google Gemini 2.5 Flash-Lite (Chat Model).
  - ChromaDB (Vector Store, local persistence).
  - `sentence-transformers` (`all-MiniLM-L6-v2`) for local embeddings.
  - `tree-sitter` for advanced, language-aware AST parsing.
- **Execution Sandbox:**
  - Docker SDK for Python (Primary).
  - `subprocess` module (Fallback).

## 9. Error Handling & Edge Cases
- **Invalid Repositories:** Frontend and backend validation must reject non-GitHub URLs or inaccessible/private repositories gracefully.
- **Size Limit Exceeded:** Repositories exceeding the `MAX_REPO_SIZE_MB` must trigger an immediate abort before deep cloning.
- **Docker Unavailable:** Executing code without Docker must trigger a warning to the user that local execution is happening.
- **Unsupported Languages:** Files written in languages not supported by the configured `tree-sitter` parsers should be skipped during ingestion without causing the entire process to fail.

## 10. Future Enhancements (V2 Roadmap)
1. **Private Repository Integration:** Support indexing private GitHub repositories via OAuth / Personal Access Tokens.
2. **Cross-Repository RAG:** Enable querying across multiple indexed repositories simultaneously.
3. **Advanced AST Tracking:** Include dependency graphs and cross-file reference tracking in the embedding context.
4. **Automated Sync (Webhooks):** Listen to GitHub webhooks to automatically re-index specific files when new commits are pushed.
5. **Distributed Rate Limiting:** Switch in-memory rate limiting to Redis for multi-worker backend scaling.
