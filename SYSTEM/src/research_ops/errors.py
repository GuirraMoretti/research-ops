"""Domain errors surfaced by the command-line interface."""


class ResearchOpsError(RuntimeError):
    """Base class for actionable operational failures."""


class ConfigurationError(ResearchOpsError):
    """Required local or external configuration is missing or invalid."""


class SafetyError(ResearchOpsError):
    """A safety invariant prevented a potentially destructive operation."""


class AmbiguousResultError(SafetyError):
    """An external query returned more than one plausible target."""

