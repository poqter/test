from importlib import import_module

from .config import (
    CORE_FRESHNESS_HOURS,
    DISCOVERY_LANES,
    LIGHT_FRESHNESS_HOURS,
    SHARED_DISCOVERY_HARD_LIMIT,
    SHARED_DISCOVERY_SOFT_LIMIT,
    SHARED_DISCOVERY_TARGET,
)
from .models import (
    AnalysisUsage,
    DiscoveryLaneResult,
    DiscoveryUsage,
    PhaseBResult,
    PhaseCResult,
    ProfileEventAnalysis,
    SharedEventCandidate,
    SourceCandidate,
)
_GENERATION_EXPORTS = {
    "DirectSourceSpec": "direct_sources",
    "load_direct_source_specs_from_env": "direct_sources",
    "OpenAIAnalysisClient": "openai_analysis",
    "OpenAIWebDiscoveryClient": "openai_discovery",
    "run_phase_b": "phase_b",
    "run_phase_c": "phase_c",
    "preflight_ready": "preflight",
    "run_runtime_preflight": "preflight",
    "BriefingGenerationResult": "runtime",
    "GeneratedProfileResult": "runtime",
    "generate_and_store_briefings": "runtime"
}


def __getattr__(name):
    module = _GENERATION_EXPORTS.get(name)
    if module is None:
        raise AttributeError(name)
    value = getattr(import_module("." + module, __name__), name)
    globals()[name] = value
    return value


__all__ = [
    "CORE_FRESHNESS_HOURS",
    "DISCOVERY_LANES",
    "LIGHT_FRESHNESS_HOURS",
    "SHARED_DISCOVERY_HARD_LIMIT",
    "SHARED_DISCOVERY_SOFT_LIMIT",
    "SHARED_DISCOVERY_TARGET",
    "DirectSourceSpec",
    "load_direct_source_specs_from_env",
    "AnalysisUsage",
    "DiscoveryLaneResult",
    "DiscoveryUsage",
    "PhaseBResult",
    "PhaseCResult",
    "ProfileEventAnalysis",
    "SharedEventCandidate",
    "SourceCandidate",
    "OpenAIAnalysisClient",
    "OpenAIWebDiscoveryClient",
    "run_phase_b",
    "run_phase_c",
    "preflight_ready",
    "run_runtime_preflight",
    "BriefingGenerationResult",
    "GeneratedProfileResult",
    "generate_and_store_briefings",
]
