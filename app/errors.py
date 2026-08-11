class AgentServiceError(RuntimeError):
    """Base error for failures that can be reported safely by the API."""


class ConfigurationError(AgentServiceError):
    """Raised when runtime configuration is incomplete or incompatible."""


class EmbeddingError(AgentServiceError):
    """Raised when a query embedding cannot be generated."""


class RetrievalError(AgentServiceError):
    """Raised when Qdrant cannot serve a knowledge query."""


class ModelError(AgentServiceError):
    """Raised when the configured LLM backend cannot provide a valid response."""
