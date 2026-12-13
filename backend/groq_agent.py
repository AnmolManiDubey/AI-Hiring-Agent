"""Compatibility import for consumers using the backend directory as their root."""

if __package__:
    from .app.core.sourcing import EnhancedLinkedInSourcingAgent
else:
    from app.core.sourcing import EnhancedLinkedInSourcingAgent

__all__ = ["EnhancedLinkedInSourcingAgent"]
