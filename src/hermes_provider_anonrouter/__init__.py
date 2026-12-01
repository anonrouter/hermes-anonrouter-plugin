"""AnonRouter compatibility-mode provider for Hermes Agent."""

from providers import register_provider

from .profile import AnonRouterProfile

__version__ = "0.1.0"

register_provider(AnonRouterProfile())
