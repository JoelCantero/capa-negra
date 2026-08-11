# Capa Negra (agente IA)

Capa Negra implements an LLM agent built with LangGraph and exposed through an independent FastAPI service. It uses retrieval-augmented generation (RAG) to consult the Club Tiempo Libre knowledge base indexed in Qdrant, and its architecture is designed to grow with external tools provided through Model Context Protocol (MCP) servers.

The goal is not to build a simple chatbot. Capa Negra is an agent layer that can consult structured knowledge, decide when context should be retrieved from Qdrant, and evolve toward integrations with operational systems such as Google Sheets, calendars, forms, internal APIs, and automation platforms.

> **Project status:** implemented MVP. The repository contains the LangGraph graph,
> process-local conversational memory, FastAPI service, Qdrant and LLM adapters,
> container deployment, tests, and CI/CD. MCP tools, durable memory, streaming,
> and production evaluation remain future work.

## 🧭 Overview

Capa Negra separates the conversational agent from both the HTTP transport and the documentation source. This separation makes each part independently deployable, testable, and replaceable:

- **LangGraph** models the agent as a stateful decision graph. It decides whether to retrieve knowledge, answer directly, call a tool, ask for clarification, or return a fallback response.
- **FastAPI** provides the public HTTP interface and validates requests and responses without containing the agent's business logic.
- **Qdrant** stores vector embeddings, document chunks, and source metadata. It retrieves relevant context but does not generate answers.
- **The LLM** generates the final answer from the user's request and any context selected by the agent.
- **Traefik** is the HTTP/HTTPS entry point in production. It routes requests to FastAPI, manages TLS, and avoids exposing unnecessary container ports.

The source documentation does not live in this repository. It is maintained as Doc-as-Code in the [Club Tiempo Libre knowledge site](https://clubtiempolibre.github.io/club-tiempo-libre-knowledge/), built with Zensical and indexed separately into Qdrant. Capa Negra consumes that indexed knowledge.

The project is designed as an evolutionary MVP. The implemented baseline
validates the complete RAG path while preserving clear extension points for
richer metrics, durable memory, evaluation, and MCP-based tools.

## Objectives

- Query the Club Tiempo Libre knowledge base through RAG.
- Expose the agent through an HTTP API.
- Separate the agent layer from the documentation layer.
- Maintain a modular and extensible architecture.
- Support future integrations with MCP servers.
- Make deployment to a Raspberry Pi straightforward with Docker Compose.
- Automate deployments with GitHub Actions and a self-hosted runner.
- Publish the service through Traefik, with routing and certificates managed by the reverse proxy.
- Keep the LangGraph orchestration independent from FastAPI and infrastructure concerns.
- Preserve source traceability in every knowledge-based answer.

## 🏗️ System architecture

```mermaid
flowchart TD
user[User] --> traefik[Traefik]
traefik --> api[FastAPI]
api --> agent[LangGraph Agent]
agent --> qdrant[Qdrant]
qdrant --> chunks[Knowledge chunks]
chunks --> llm[LLM]
llm --> response[Response]
```

- **Traefik** is the external HTTP/HTTPS entry point.
- **FastAPI** exposes and validates the agent's public endpoints.
- **LangGraph** contains decision-making, routing, and orchestration logic.
- **Qdrant** stores indexed embeddings and their associated chunks and metadata.
- **The LLM** produces the final response using the context retrieved by the graph.

LangGraph remains responsible for the full flow even when the diagram shows data moving from Qdrant toward the LLM: the graph selects the retrieved chunks, builds the prompt context, invokes the configured model, and returns the structured result to FastAPI.

## 🚀 Deployment architecture

```mermaid
flowchart TD
github[GitHub] --> actions[GitHub Actions]
actions --> runner[Self-hosted runner: k4nts-capa-negra]
runner --> compose[Docker Compose]
compose --> containers[Containers on Raspberry Pi]
containers --> traefik[Traefik]
traefik --> service[FastAPI / Agent]
```

Deployments can be initiated by GitHub Actions after changes reach `main`. The self-hosted runner named `k4nts-capa-negra` executes the deployment directly within the private infrastructure. Docker Compose builds or updates the containers, while Traefik discovers or routes published services through Docker labels.

Qdrant should not be exposed directly to the Internet. It should remain on an internal Docker network or be reachable only by explicitly authorized services. FastAPI is the controlled public boundary for agent interactions.

## Main components

### LangGraph

LangGraph models the agent as a decision graph with explicit state and conditional transitions. The compiled graph contains:

- `local_greeting`
- `classify_intent`
- `retrieve_knowledge`
- `build_context`
- `generate_answer`
- `call_tool`
- `fallback_response`

This design keeps retrieval, prompt construction, model invocation, and fallback behavior independently testable. It also makes future tool branches easier to add without coupling them to the HTTP layer.

The graph is compiled with LangGraph's `MemorySaver`. Each API `session_id`
becomes the graph `thread_id`, allowing the classifier, retrieval query, and
answer generator to use prior turns from the same conversation. Prompt history
is limited to the most recent 20 messages.

### FastAPI

FastAPI acts as the agent's HTTP boundary. It is responsible for request validation,
response serialization, sanitized error mapping, optional API-key authentication,
request IDs, and OpenAPI documentation. The public contract includes:

- `GET /health`
- `POST /chat`

Route handlers should call an application or agent service rather than implementing retrieval and generation directly.

### Qdrant

Qdrant stores:

- Numeric vectors generated from knowledge chunks.
- Payloads containing the chunk text.
- Source metadata.
- Document paths.
- Titles and section names.
- Source references used for answer traceability.

Qdrant does not generate answers. It performs similarity search and returns the fragments most relevant to the query vector. LangGraph decides how those fragments are used.

### Traefik

Traefik acts as the reverse proxy and provides a shared ingress layer for the Raspberry Pi or server. Its responsibilities include:

- Exposing FastAPI through a hostname.
- Managing HTTPS and certificate resolution.
- Centralizing external traffic.
- Avoiding unnecessary publication of internal ports.
- Integrating Capa Negra with other containers running on the same host.

### LLM

The LLM backend must be configurable. The architecture should support, without requiring a single provider:

- Ollama.
- An OpenAI-compatible API.
- Another backend that implements the required chat or completion interface.

Provider-specific configuration belongs behind an adapter so the LangGraph nodes do not depend directly on one SDK.

### Future MCP servers

The agent should be able to incorporate external tools through MCP servers. Potential integrations include:

- Google Sheets.
- Calendars.
- Forms and registration systems.
- Internal applications.
- Automation services.
- Other external APIs.

MCP integrations should be isolated behind tool adapters, with explicit permissions, input validation, timeouts, and auditable results.

## Relationship with the knowledge repository

The three layers have different responsibilities:

| Layer | Responsibility | Typical contents |
| --- | --- | --- |
| Knowledge repository | Human-readable source of truth | Markdown, Doc-as-Code structure, Zensical configuration, source documentation, assets |
| Capa Negra | Agent runtime and delivery | LangGraph agent, FastAPI API, RAG query logic, Qdrant integration, Docker deployment, Traefik integration, MCP extension points |
| Qdrant | Retrieval index | Embeddings, chunks, metadata, and references to source documents |

The knowledge repository owns documentation lifecycle and indexing inputs. Capa Negra does not duplicate or edit that documentation; it queries the resulting Qdrant collection. Qdrant is a derived index and must not be treated as the source of truth.

## Request lifecycle

1. The user sends a question to the API.
2. FastAPI receives and validates the request.
3. LangGraph analyzes the user's intent.
4. If the request requires documentary knowledge, the agent selects the Qdrant retrieval branch.
5. The agent generates an embedding for the question using the same model used during indexing.
6. Qdrant returns the most relevant chunks and their metadata.
7. The agent builds a bounded context from the selected chunks.
8. The LLM generates an answer grounded in that context.
9. FastAPI returns the answer and its source references.
10. In future versions, a request requiring operational data can be routed to an MCP tool instead.

## Deciding when to query Qdrant

Not every question should trigger a vector search. A LangGraph intent-classification node can decide whether a request should:

- Query Qdrant.
- Be answered directly.
- Call an external tool.
- Return a fallback response.
- Ask the user for more information.

```mermaid
flowchart TD
start([START]) --> entry{Standalone greeting?}
entry -->|yes| greeting[local_greeting<br/>Predefined response]
greeting --> finish([END])
entry -->|no| classify[classify_intent<br/>LLM]
classify -->|knowledge_query| retrieve[retrieve_knowledge<br/>BGE-M3 + Qdrant]
retrieve --> context[build_context]
context --> generate[generate_answer<br/>LLM]
classify -->|general_query| generate
classify -->|tool_query| tool[call_tool]
tool --> fallback[fallback_response<br/>LLM]
classify -->|incomplete_query| fallback
classify -->|unsupported_query| fallback
generate --> finish
fallback --> finish
```

Classification can begin with structured LLM output and deterministic safeguards. As the project matures, evaluation data should be used to measure routing accuracy and identify cases where retrieval was unnecessary or missing.

## Repository structure

```text
.
├── app/
│   ├── main.py
│   ├── api/
│   │   ├── routes.py
│   │   └── schemas.py
│   ├── agent/
│   │   ├── graph.py
│   │   ├── state.py
│   │   ├── nodes.py
│   │   └── prompts.py
│   ├── rag/
│   │   ├── qdrant.py
│   │   ├── embeddings.py
│   │   └── retriever.py
│   ├── llm/
│   │   ├── base.py
│   │   └── client.py
│   ├── tools/
│   │   └── README.md
│   ├── bootstrap.py
│   ├── config.py
│   └── observability.py
├── docker/
│   └── traefik/
│       └── README.md
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── deploy.yml
├── tests/
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── uv.lock
├── requirements.txt
├── requirements-dev.txt
├── requirements-runtime.txt
├── .env.example
└── README.md
```

| Path | Purpose |
| --- | --- |
| `app/main.py` | Creates the FastAPI application and registers routes and lifecycle hooks. |
| `app/api/` | Defines HTTP routes and request/response schemas. |
| `app/agent/` | Contains graph state, nodes, transitions, and prompts. |
| `app/rag/` | Encapsulates embeddings, Qdrant access, and retrieval policy. |
| `app/llm/` | Implements Ollama and OpenAI-compatible chat adapters. |
| `app/tools/` | Hosts MCP and other external-tool adapters. |
| `app/bootstrap.py` | Assembles runtime dependencies without coupling them to FastAPI routes. |
| `app/config.py` | Loads and validates environment-based configuration. |
| `app/observability.py` | Provides structured JSON logs and request correlation. |
| `docker/traefik/` | Documents host-specific Traefik integration without storing secrets. |
| `.github/workflows/` | Contains validation and deployment automation. |
| `tests/` | Covers contracts, graph routing, adapters, authentication, and failures. |
| `Dockerfile` | Builds the agent API image. |
| `docker-compose.yml` | Defines services, networks, volumes, and Traefik labels. |
| `.env.example` | Documents required variables with non-sensitive placeholders. |

Dependencies point inward: API and infrastructure code invoke the agent, while the
agent core does not depend on FastAPI or Traefik. External systems are accessed
through narrow protocols that can be replaced with test doubles.

## Environment variables

| Variable | Purpose | Example or default |
| --- | --- | --- |
| `QDRANT_URL` | Qdrant REST endpoint reachable by the agent. | `http://qdrant:6333` |
| `QDRANT_API_KEY` | API key when authentication is enabled. | Empty only for a trusted local development instance |
| `QDRANT_COLLECTION` | Collection containing the knowledge chunks. | `club-tiempo-libre-knowledge` |
| `QDRANT_TIMEOUT_SECONDS` | Timeout for Qdrant operations. | `30` |
| `QDRANT_SEARCH_LIMIT` | Maximum chunks requested per query. | `5` |
| `QDRANT_SCORE_THRESHOLD` | Minimum cosine similarity accepted. | `0.35` |
| `EMBEDDING_MODEL` | Model used to embed user queries. It must match the indexing model. | `BAAI/bge-m3` |
| `EMBEDDING_DEVICE` | Device used by Sentence Transformers. | `cpu` |
| `EMBEDDING_DIMENSION` | Expected vector size used to reject incompatible models. | `1024` |
| `LLM_PROVIDER` | Selects the LLM adapter. | `ollama` or another configured provider |
| `LLM_MODEL` | Model name passed to the selected provider. | Provider-specific |
| `LLM_BASE_URL` | Base URL for the configured LLM backend. | Backend-specific |
| `LLM_API_KEY` | Bearer token for an OpenAI-compatible backend when required. | Empty for local Ollama |
| `LLM_TIMEOUT_SECONDS` | Timeout for model requests. | `120` |
| `API_HOST` | Interface on which Uvicorn listens. | `0.0.0.0` |
| `API_PORT` | Internal FastAPI/Uvicorn port. | `8000` |
| `AGENT_API_KEY` | Protects `POST /chat`; required in production. | No real default |
| `MAX_CONTEXT_CHARS` | Maximum retrieved context sent to the LLM. | `14000` |
| `LOG_LEVEL` | Application logging level. | `INFO` |
| `ENVIRONMENT` | Runtime environment name. | `development`, `staging`, or `production` |
| `TRAEFIK_HOST` | Hostname routed by Traefik. | Environment-specific hostname |
| `TRAEFIK_ENTRYPOINT` | Internal Traefik entrypoint receiving Cloudflare Tunnel traffic. | `web` |

Configuration should be validated at startup. Missing credentials or incompatible provider settings should fail fast with an actionable error that does not reveal secret values.

## Example `.env`

```dotenv
QDRANT_URL=http://qdrant:6333
QDRANT_API_KEY=
QDRANT_COLLECTION=club-tiempo-libre-knowledge
QDRANT_TIMEOUT_SECONDS=30
QDRANT_SEARCH_LIMIT=5
QDRANT_SCORE_THRESHOLD=0.35

EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_DEVICE=cpu
EMBEDDING_DIMENSION=1024

LLM_PROVIDER=ollama
LLM_MODEL=qwen3
LLM_BASE_URL=http://ollama:11434
LLM_API_KEY=
LLM_TIMEOUT_SECONDS=120

API_HOST=0.0.0.0
API_PORT=8000
AGENT_API_KEY=
MAX_CONTEXT_CHARS=14000

LOG_LEVEL=INFO
ENVIRONMENT=development

TRAEFIK_HOST=agent.example.com
TRAEFIK_ENTRYPOINT=web
```

These values are examples only. Adapt hostnames, credentials, model names, networks, and endpoints to the real environment. Never commit a populated `.env` file.

### Google AI Studio

Use the Gemini OpenAI-compatible endpoint with these GitHub Repository Variables:

```text
LLM_PROVIDER=openai-compatible
LLM_MODEL=gemini-flash-latest
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
```

Store the Google AI Studio key as the `LLM_API_KEY` GitHub Repository Secret. The
client preserves the `/v1beta/openai` API root and calls
`/v1beta/openai/chat/completions` with Bearer authentication.

## Local development

Create a virtual environment, install the project dependencies, and create a local configuration file:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

Review `.env`, then start FastAPI with reload enabled:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Once the application is running, check the health endpoint:

```bash
curl --fail http://localhost:8000/health
```

The Qdrant and LLM endpoints configured in `.env` must be reachable from the local process. Development credentials should be separate from production credentials.

Run the same checks enforced by CI:

```bash
ruff check .
ruff format --check .
pytest --cov=app --cov-report=term-missing --cov-fail-under=80
```

## Running with Docker Compose

Build and start the configured services:

```bash
docker compose up -d
```

Inspect their status and follow logs:

```bash
docker compose ps
docker compose logs -f
```

Stop and remove the Compose containers and networks:

```bash
docker compose down
```

The committed Compose project contains `agent-api`. It expects Qdrant and the
selected LLM backend to be managed separately. On `k4nts`, the API joins the
existing external `traefik_network`, where Qdrant is reachable as
`http://qdrant:6333`. The FastAPI port is also bound to host loopback for runner
health checks, never to a public interface.

Production deployments should pin image versions, define health checks, set resource limits appropriate for the host, and persist only the data that must survive container replacement.

## Docker Compose configuration with Traefik

The committed Compose file follows this deployment model:

```yaml
services:
  agent-api:
    build: .
    container_name: club-tiempo-libre-agent
    restart: unless-stopped
    env_file:
      - .env
    networks:
      - traefik
      - internal
    ports:
      - "127.0.0.1:8000:8000"
    labels:
      - "traefik.enable=true"
      - "traefik.docker.network=traefik_network"
      - "traefik.http.routers.capa-negra.rule=Host(`${TRAEFIK_HOST}`)"
      - "traefik.http.services.capa-negra.loadbalancer.server.port=8000"

networks:
  traefik:
    external: true
    name: traefik_network
  internal:
    internal: true
```

- The external `traefik` network allows the reverse proxy to route requests to `agent-api`.
- Cloudflare Tunnel publishes `TRAEFIK_HOST` and forwards it to `http://traefik:80`.
- Cloudflare terminates public TLS; Traefik receives HTTP on its internal `web` entrypoint.
- The `internal` network provides private communication with Qdrant or other application services.
- The loopback port lets the runner check health without exposing FastAPI publicly.
- Qdrant is not defined or exposed by this Compose project.
- The full file also drops Linux capabilities, enables `no-new-privileges`, uses
  a read-only root filesystem, and persists only the Hugging Face model cache.

## API endpoints

FastAPI publishes the exact validation constraints and error responses in its
generated OpenAPI schema.

### `GET /health`

Expected response:

```json
{
  "status": "ok"
}
```

The endpoint should remain lightweight. A separate readiness check can be added if deployment tooling needs to verify Qdrant and LLM connectivity.

### `POST /chat`

Example request:

```json
{
  "session_id": "n8n-session-123",
  "message": "How is a registration managed?"
}
```

Example response:

```json
{
  "answer": "Response text...",
  "sources": [
    {
      "title": "Registrations",
      "source_path": "docs/inscripciones/index.md",
      "score": 0.82
    }
  ]
}
```

When `AGENT_API_KEY` is configured, include either header:

```http
Authorization: Bearer <agent-api-key>
```

```http
X-API-Key: <agent-api-key>
```

The `sources` field provides traceability and helps users and maintainers validate knowledge-grounded answers. A source should contain enough metadata to identify the original document without exposing internal credentials or unrelated payload data.

`session_id` is a required opaque identifier of 1 to 128 characters. Reuse the
same value for every turn in one conversation; a different value starts an
isolated conversation. Allowed characters are letters, numbers, `.`, `_`, `:`,
and `-`.

Memory is held inside the API process by `MemorySaver`. It is lost whenever the
container restarts or is redeployed and is not shared across replicas. Use a
durable LangGraph checkpointer before scaling beyond one replica or requiring
long-term conversation retention.

### n8n chat integration

Connect a Chat Trigger to an HTTP Request node configured with:

- Method: `POST`
- URL: `http://club-tiempo-libre-agent:8000/chat`
- Header: `X-API-Key` with the agent API key stored in an n8n credential
- JSON body:

```json
{
  "session_id": "={{ $json.sessionId }}",
  "message": "={{ $json.chatInput }}"
}
```

The Chat Trigger must pass the same `sessionId` on follow-up messages. Map the
HTTP response's `answer` field to the chat output; `sources` remains available
for links or audit metadata.

## Agent design with LangGraph

The compiled graph keeps routing, retrieval, context construction, and generation in separate nodes.

| Initial node | Responsibility |
| --- | --- |
| `local_greeting` | Return an in-character predefined greeting without external calls. |
| `classify_intent` | Classify the request and select the next branch. |
| `retrieve_knowledge` | Embed the query and retrieve relevant chunks from Qdrant. |
| `build_context` | Deduplicate, bound, and format retrieved evidence. |
| `generate_answer` | Invoke the configured LLM and build a sourced response. |
| `fallback_response` | Handle unsupported requests and controlled failures. |

`BASE_SYSTEM_PROMPT` defines La Capa Negra's identity, mystery, child-friendly
tone, and safety boundaries. The response nodes prepend it to their specific
general, knowledge, or fallback instructions. Task instructions and authorized
knowledge remain authoritative, and the intent classifier uses its own isolated
JSON-only prompt.

Standalone greetings such as `Hola`, `Buenos días`, `Hello`, or `Bon dia` are
normalized and answered by the local greeting branch. This path calls neither
the LLM nor Qdrant, but its response is still stored in the session history.
Messages that contain a greeting plus another request continue through intent
classification so the request is not discarded.

Potential future nodes include:

- `call_mcp_tool`
- `query_google_sheets`
- `validate_answer`
- `summarize_context`

LangGraph is used because it supports:

- Conditional flows.
- Explicit, independently testable nodes.
- Shared typed state.
- Extension with new branches and tools.
- Future human-in-the-loop or approval steps.
- Traceability of the decision path.

The graph state carries bounded conversation messages alongside the input
message, classified intent, retrieved chunks, built context, final answer,
sources, and controlled error information. Sensitive values must not be copied
into that state or emitted in traces.

## Qdrant integration

The source documents are indexed separately from the knowledge repository. Their chunks, embeddings, and metadata are already stored in Qdrant before Capa Negra handles a request.

At query time:

1. The agent normalizes the user's question.
2. It generates a query embedding.
3. It searches the configured Qdrant collection.
4. Qdrant returns the closest chunks and similarity scores.
5. The agent filters and formats those chunks as model context.
6. The LLM generates a grounded response.
7. The API returns both the answer and source metadata.

The agent must use the same embedding model and compatible normalization settings used to index the collection. If the embedding model changes, the entire collection must be reindexed; vectors produced by different models are not directly comparable.

Retrieval limit, score threshold, vector dimension, and maximum context size are
explicit settings covered by tests. Qdrant, embedding, and LLM errors become a
sanitized HTTP `503` with a request ID rather than an unhandled failure.

## Future MCP integration

MCP servers can extend the agent from documentary retrieval into controlled access to operational data and actions. Candidate integrations include:

- Google Sheets for tabular data.
- Google Calendar for events.
- Forms or registration systems.
- Internal APIs.
- External automation services.
- n8n workflows.

Example: an operational question

> **User:** How many people are registered for the camp?

LangGraph classifies the request as requiring current operational data, invokes the authorized Google Sheets MCP tool, receives the result, and generates a response from that tool output.

Example: a documentary question

> **User:** What is the registration process?

LangGraph classifies the request as a knowledge query, retrieves the relevant Qdrant chunks, and returns an answer grounded in the knowledge repository.

Tool access should follow least privilege. The agent should validate tool inputs, constrain available operations, handle timeouts, and preserve an audit trail without logging credentials or sensitive returned data.

## Deployment on Raspberry Pi

Capa Negra is intended to run on a Raspberry Pi or another self-hosted server through Docker Compose. The application image and all dependencies must support the host architecture.

Recommended operational controls:

- Do not expose Qdrant directly to the Internet.
- Publish only FastAPI through Traefik.
- Require HTTPS for external traffic.
- Store credentials in secrets or environment variables.
- Keep Qdrant on an internal Docker network.
- Back up the Qdrant volume if Qdrant is deployed locally and cannot be rebuilt quickly.
- Monitor container status and logs.
- Separate environment configuration from source code.
- Pin container image versions and plan upgrades deliberately.
- Apply memory and CPU limits based on the LLM and embedding workloads selected for the host.

If embeddings or the LLM run locally, resource usage must be measured on the target Raspberry Pi. Remote model backends can reduce local compute requirements while introducing network and credential considerations.

## CI/CD with GitHub Actions

Deployment is automated with a self-hosted GitHub Actions runner labeled:

```text
k4nts-capa-negra
```

```mermaid
flowchart TD
push[Push to main] --> actions[GitHub Actions]
actions --> runner[Self-hosted runner: k4nts-capa-negra]
runner --> deploy[docker compose pull / build]
deploy --> up[docker compose up -d]
up --> traefik[Traefik publishes the new version]
```

The committed workflows:

- Run Ruff, formatting, the full test suite, and an 80% coverage gate.
- Build the Docker image on GitHub-hosted CI.
- Deploy only the exact `main` revision whose CI workflow succeeded.
- Select the `k4nts-capa-negra` self-hosted runner by label.
- Write a protected `.env` from GitHub Secrets and Variables.
- Synchronize code to `/home/k4nts/docker-compose/capa-negra`.
- Build and update the service with `docker compose up --wait`.
- Verify `http://127.0.0.1:8000/health` and show bounded logs on failure.

Deployment requires these GitHub Repository Variables:

- `QDRANT_URL`
- `LLM_PROVIDER`
- `LLM_MODEL`
- `LLM_BASE_URL`
- `TRAEFIK_HOST`

`QDRANT_COLLECTION`, `EMBEDDING_MODEL`, and `TRAEFIK_ENTRYPOINT` are optional
Repository Variables with defaults in the workflow. `QDRANT_API_KEY` and
`AGENT_API_KEY` are required Repository Secrets.
`LLM_API_KEY` is a required Repository Secret when `LLM_PROVIDER` is `openai` and
can also be set for authenticated OpenAI-compatible providers.

Real keys, tokens, private hostnames, and populated `.env` files must never be
committed. The workflows define concurrency, timeouts, and failure logs. A rollback
or blue/green strategy remains roadmap work.

## 🔐 Security

- Do not expose Qdrant publicly.
- Protect the FastAPI service when it is reachable from the Internet.
- Terminate public HTTPS at Cloudflare and forward tunnel traffic to Traefik over the private Docker network.
- Set `AGENT_API_KEY` in every production deployment and rotate it deliberately.
- Store deployment credentials in GitHub Secrets.
- Keep the real `.env` file out of Git.
- Apply least-privilege access to MCP servers and their tools.
- Validate user input before passing it to models or tools.
- Set timeouts and payload-size limits for external calls.
- Review logs and traces to prevent disclosure of prompts, credentials, personal data, and tool output.
- Keep dependencies and container images updated through a controlled process.

API-key authentication is implemented for `POST /chat` and required by production
configuration. Retrieval and future tool results remain untrusted inputs and are
explicitly separated from system instructions.

## Observability

The MVP emits structured JSON logs, stable request IDs, request latency, status,
and sanitized dependency failures. Future observability should add:

- Retrieval latency.
- LLM generation time.
- Number of chunks retrieved and retained in context.
- Intent-routing decisions and fallback counts.
- Token usage when exposed by the selected provider.
- Health, readiness, and container metrics.

Logs and metrics should support diagnosis without recording secrets or unnecessary personal data. Tracing should make it possible to understand which graph path executed and which sources supported the answer.

## 🗺️ Roadmap

- [x] Add API-key authentication.
- Add response streaming.
- [x] Add process-local conversational memory.
- Add a Google Sheets MCP integration.
- [x] Document the n8n chat integration.
- Add response-quality evaluation.
- [x] Add baseline structured observability.
- [x] Add automated tests and a coverage gate.
- Add result reranking.
- Add support for multiple Qdrant collections.
- Add support for external tools.
- Add blue/green deployment or a rollback strategy.
- Add extended OpenAPI documentation.

## Project status

This project is in the implemented MVP phase. The repository now provides the
complete application and deployment path:

```mermaid
flowchart TD
knowledge[Knowledge repository] --> qdrant[Qdrant]
qdrant --> agent[LangGraph Agent]
agent --> api[FastAPI]
api --> traefik[Traefik]
traefik --> user[User]
```

The remaining production step is environment provisioning: configure GitHub
Secrets and Variables for Qdrant, the chosen LLM backend, API authentication, and
the public Traefik hostname. After that, a successful CI run on `main` can deploy
through `k4nts-capa-negra`.

## License

To be defined.
