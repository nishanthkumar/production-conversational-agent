# TPS App

The TPS App is a Flask-based platform for The Perfume Shop. It combines three product surfaces in one web application:

- A conversational perfume finder powered by a LangGraph agent on AWS Bedrock
- An AI Studio surface that proxies image, video, chat, and social publishing workflows to upstream services
- A Local Discovery surface that proxies business, scan, and content generation workflows to an external platform

The most agentic part of this repository is the Perfume Finder. That is the focus of this README.

## Architecture Summary

At a high level, this application is a monolithic Flask service with a modular blueprint structure:

- `app/__init__.py` creates the Flask app, loads config, initializes SQLAlchemy, login, and CSRF, and registers blueprints.
- `app/agent/` contains the LangGraph-based perfume recommendation agent.
- `app/auth/` provides Google OAuth and local login.
- `app/perfumes/` exposes a catalogue API over the local perfume dataset.
- `app/studio/` proxies AI Studio capabilities to upstream CVKnowledge and ninar.ai services.
- `app/local/` proxies Local Discovery capabilities to ninar.ai.
- `app/models.py` defines users, perfume catalogue entries, and persisted chat history.

The app defaults to SQLite for development and can be pointed at Postgres with `DATABASE_URL`.

## Platform View

The platform is split into distinct execution modes:

- Perfume Finder is an in-process agentic workflow implemented inside this repo.
- AI Studio is an integration layer. Requests are forwarded to external APIs rather than planned locally.
- Local Discovery is also an integration layer. The Flask app acts as an authenticated proxy.

That distinction matters technically: only the Perfume Finder currently uses graph-based orchestration, tool calling, multi-step reasoning, and conversation persistence as part of an agent loop.

## Agentic Approach

The Perfume Finder uses a pragmatic two-stage agent design:

- A fast model handles the first turn and most simple follow-up turns.
- If the fast model decides external data is needed, it calls tools.
- After tools complete, a stronger model synthesizes the final answer from tool outputs and conversation context.

This is not a multi-agent architecture. It is a single agent graph with model escalation.

### Why this design

This pattern keeps common interactions cheap and fast, while still allowing deeper reasoning when the request requires search, scraping, or personalization. In practical terms:

- Basic conversational turns can terminate after a single model call.
- Data-backed recommendation turns can branch into tool use.
- Complex post-tool synthesis is delegated to a more capable model.

## LangGraph Execution Model

The graph is built in `app/agent/graph.py` using `StateGraph` and `ToolNode`.

```mermaid
flowchart LR
    A["User message"] --> B["Flask agent route"]
    B --> C["Load or create chat session"]
    C --> D["Load recent message history"]
    D --> E["LangGraph: respond"]
    E -->|No tool calls| H["Return answer"]
    E -->|Tool calls| F["ToolNode executes tools"]
    F --> G["LangGraph: synthesize"]
    G -->|More tool calls| F
    G -->|Final answer| H
    H --> I["Persist assistant reply"]
    I --> J["HTTP JSON or SSE response"]
```

### State model

The graph state is intentionally small:

- `messages`: the LangChain message list used for reasoning and tool context
- `user_id`: the logged-in user identifier, passed so tools can personalize results

The current implementation does not maintain a planner state, working memory object, or scratchpad in the database. It relies on message history plus tool outputs.

### Nodes

There are three runtime nodes:

- `respond`
  - Uses the fast Bedrock model
  - Binds all tools
  - Produces either a direct answer or tool calls
- `tools`
  - Executes tool calls via LangGraph's `ToolNode`
- `synthesize`
  - Uses the smart Bedrock model
  - Re-enters with the full conversation plus tool results
  - Produces the final answer, or in rare cases more tool calls

### Conditional routing

Routing is determined by inspecting the last AI message:

- If the last AI message contains `tool_calls`, execution moves to `tools`
- Otherwise the graph ends

This check is used after both `respond` and `synthesize`, which allows the synthesize step to trigger a second tool round when needed.

## Model Strategy

The agent uses AWS Bedrock through `langchain_aws.ChatBedrockConverse`.

- `MODEL_FAST` defaults to Anthropic Claude Haiku and is used in `respond`
- `MODEL_SMART` defaults to Anthropic Claude Sonnet and is used in `synthesize`
- `AWS_REGION` configures the Bedrock region

This creates a tiered reasoning strategy:

- Haiku for speed and first-pass routing
- Sonnet for higher-quality synthesis after data retrieval

The graph is compiled once and cached in-process through a module-level singleton in `get_agent()`.

## Prompting Strategy

The primary system prompt lives in `app/agent/prompts.py`. It defines the perfume consultant persona and a guided discovery flow:

- Identify who the fragrance is for
- Understand occasion or mood
- Narrow to a scent family
- Search and recommend products

The prompt also encodes tool policy:

- Use `search_catalogue` first for recommendations
- Use `search_tps_website` when current TPS pricing or availability is needed
- Use `scrape_perfume_info` for richer product detail, reviews, and accords
- Use saved user preferences when available

The prompt is doing real orchestration work here. There is no separate policy engine outside the system instruction and graph edges.

## Tooling Layer

The tool layer is defined in `app/agent/tools.py`.

### `search_catalogue`

This is the primary retrieval tool.

- Queries the local `Perfume` table through SQLAlchemy
- Supports free text, brand, note, and gender filters
- Returns structured JSON with notes, price, rating, and TPS URLs

This tool is the most reliable and lowest-latency data source because it avoids network calls.

### `search_tps_website`

This is a live fallback for catalogue gaps.

- Scrapes `theperfumeshop.com` search results
- Extracts product names, prices, links, and images
- Returns a direct search URL even if parsing fails

This gives the agent a path to current website information, but it is inherently more brittle than local catalogue retrieval because it depends on external HTML structure.

### `scrape_perfume_info`

This enriches recommendations with third-party fragrance metadata.

- Searches Fragrantica
- Follows the first matching perfume page
- Extracts description, notes, rating, accords, and backlinks

This is useful for comparative explanations and richer scent descriptions, but it is another scraper and carries the same structural fragility risk as any HTML parser.

### `get_user_preferences`

This is the personalization hook.

- Reads the logged-in user from the database
- Returns gender and stored JSON preferences
- Falls back cleanly for anonymous users

This is the only tool that directly personalizes recommendations from first-party user data.

## API and Runtime Flow

The agent is exposed through `app/agent/routes.py`.

### `POST /api/agent/chat`

This is the non-streaming path.

1. Accept the user message and optional `session_id`
2. Create or load a `ChatSession`
3. Persist the user message to `ChatMessage`
4. Load recent history from the database
5. Invoke the compiled LangGraph agent
6. Extract the final assistant text
7. Persist the assistant response
8. Return JSON with `reply` and `session_id`

### `POST /api/agent/stream`

This is the streaming path.

1. Perform the same session and history preparation
2. Execute `get_agent().stream(..., stream_mode="messages")`
3. Convert emitted `AIMessage` content into SSE chunks
4. Accumulate the full response server-side
5. Persist the assistant message after streaming finishes
6. Emit a final `done` event with the `session_id`

This gives the UI faster perceived latency without changing the underlying graph design.

### `GET /api/agent/history/<session_id>`

This endpoint rehydrates the conversation transcript from the database so the frontend can resume prior chats.

## Persistence Model

Conversation and catalogue data are stored locally through SQLAlchemy models:

- `User`
  - Identity, Google login mapping, password hash, gender, and JSON preferences
- `Perfume`
  - Local searchable catalogue used by the agent
- `ChatSession`
  - Stable logical conversation id exposed to the frontend
- `ChatMessage`
  - Individual user and assistant turns

### Memory behavior

The agent uses persisted transcript history, not vector memory.

- The last 20 messages are loaded per chat request
- History is converted into LangChain `HumanMessage` and `AIMessage` objects
- Tool outputs are not separately normalized into a long-term store
- `ChatSession.preferences` exists but is not currently populated by the graph

That means the current memory model is simple, deterministic, and easy to debug, but not especially rich.

## Application Integration

The agent is part of a larger platform rather than a standalone service.

### Auth

- Flask-Login manages session auth
- Google OAuth is available through `app/auth/routes.py`
- Demo account creation is optional and environment-driven through `seed.py`

### Catalogue API

`app/perfumes/routes.py` exposes a direct search API over the same `Perfume` table used by the agent. This makes the catalogue usable both through the conversational interface and through explicit UI/API calls.

### AI Studio

`app/studio/routes.py` proxies:

- Upstream agent chat
- Image generation
- Video generation
- Social publishing

These flows are integrated into the same Flask app, but they are not orchestrated by the Perfume Finder graph.

### Local Discovery

`app/local/routes.py` proxies:

- Business CRUD
- Scans
- Content generation
- Publishing and discovery support flows

Again, this is platform functionality, but not graph-driven agent behavior inside this repository.

## Security and Secrets Handling

The repo is configured to keep operational secrets out of source control.

- `.gitignore` excludes `.env` files, database files, and common local artifacts
- `.env.example` documents required variables without embedding live secrets
- Bridge tokens and API keys are loaded from environment variables
- The Flask `SECRET_KEY` is environment-driven and falls back to a generated random value at runtime

Important environment variables include:

- `SECRET_KEY`
- `DATABASE_URL`
- `AWS_REGION`
- `MODEL_FAST`
- `MODEL_SMART`
- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `TPS_AUTH_TOKEN`
- `COGNITIVE_VIDEOS_API_KEY`
- `COGNITIVE_VIDEOS_TENANT_ID`
- `CVKNOWLEDGE_BASE_URL`
- `NINAR_API_URL`

## Local Development

### Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### Run locally

```bash
python run.py
```

### Run with Docker

```bash
docker build -t tps-app .
docker run --env-file .env -p 5000:5000 tps-app
```

The container entrypoint seeds the database and then starts Gunicorn.

## Data Loading

The local perfume catalogue comes from `data/perfumes.json`.

- `seed.py` creates tables and loads the perfume dataset
- It can optionally create a demo user if `TPS_DEMO_PASSWORD` is set

There is also an `import_stores.py` script for pushing store data into an external Local Discovery database when the relevant connection string is provided.

## Current Strengths

- Simple agent architecture with low conceptual overhead
- Clear separation between tool-free and tool-backed reasoning
- Persistent chat history for resumable conversations
- Local catalogue retrieval keeps core recommendation flows fast and reliable
- Easy to extend with more tools or richer prompts

## Current Limitations

The current implementation is intentionally straightforward, and that means some boundaries are worth stating explicitly:

- There is no explicit planning node, critique node, or evaluator loop
- There is no semantic memory, retrieval index, or embeddings pipeline
- Tool outputs are mostly raw JSON strings rather than typed domain objects
- The website and Fragrantica tools rely on scraping and can break if HTML changes
- The graph has a minimal state model and does not currently write derived preferences back to durable storage
- AI Studio and Local Discovery are proxied services, not first-class local agent workflows

## Where to Extend Next

If you want to evolve this into a stronger agentic platform, the most valuable next steps are:

- Add explicit preference extraction and persist it into `User.preferences` or `ChatSession.preferences`
- Introduce a recommendation ranking layer before the final response
- Add observability around tool selection, latency, and failures
- Replace scraping-based tools with stable first-party APIs where available
- Add a planner or router node if the product grows beyond perfume recommendation into broader multi-domain workflows
- Split the Perfume Finder prompt into separate system policy and response-style prompts for easier iteration

## File Guide

- `app/agent/graph.py`: LangGraph topology and model routing
- `app/agent/tools.py`: Tool definitions and external retrieval logic
- `app/agent/prompts.py`: Persona and decision policy
- `app/agent/routes.py`: Chat, streaming, and history endpoints
- `app/models.py`: Users, catalogue, sessions, and messages
- `app/perfumes/routes.py`: Direct catalogue API
- `app/studio/routes.py`: AI Studio proxy integrations
- `app/local/routes.py`: Local Discovery proxy integrations
- `app/config.py`: Environment-driven application configuration

## Bottom Line

The agentic implementation in this platform is best described as a focused, production-pragmatic retrieval-and-reasoning assistant embedded inside a broader Flask application. It is not trying to be an autonomous general agent. It is optimized for a narrow task, uses tools when needed, persists conversation state, and escalates from a fast model to a stronger model only when the interaction warrants the extra cost.
