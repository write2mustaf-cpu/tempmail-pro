"""Multi-provider temporary mail subsystem."""

from . import engine, store
from .base import Account, Adapter, Domain, Message, ProviderError

__all__ = ["Account", "Adapter", "Domain", "Message", "ProviderError", "engine", "store"]
