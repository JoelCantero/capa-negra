# External tools

This directory is the extension point for MCP and other operational tools. Tool
adapters must remain independent from FastAPI and expose a narrow asynchronous
interface to LangGraph nodes.

Before enabling a tool:

1. Define the exact read or write operations it may perform.
2. Validate all model-produced arguments with typed schemas.
3. Apply least-privilege credentials and explicit timeouts.
4. Return structured results rather than provider-specific responses.
5. Redact credentials and sensitive records from logs and traces.
6. Add routing, authorization, failure, and timeout tests.

The initial graph intentionally returns a controlled fallback for `tool_query`
requests until an authorized tool is registered.
