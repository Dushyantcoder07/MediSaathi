"""Provider-neutral access to an LLM.

Other modules import only from this package, never from `providers`, and never name a vendor.
The active provider is chosen by the LLM_PROVIDER setting.
"""

from . import registry
from .base import LLMProvider
from .gateway import LLMGateway, get_gateway
from .providers import register_builtin_providers
from .registry import registered_names
from .types import (
    JsonMode,
    JsonResult,
    LLMAuthError,
    LLMError,
    LLMInvalidJson,
    LLMNotConfigured,
    LLMRateLimited,
    LLMRequest,
    LLMResponse,
    LLMUnavailable,
    ProviderCapabilities,
)

register_builtin_providers()

__all__ = [
    "JsonMode",
    "JsonResult",
    "LLMAuthError",
    "LLMError",
    "LLMGateway",
    "LLMInvalidJson",
    "LLMNotConfigured",
    "LLMProvider",
    "LLMRateLimited",
    "LLMRequest",
    "LLMResponse",
    "LLMUnavailable",
    "ProviderCapabilities",
    "get_gateway",
    "registered_names",
    "registry",
]
