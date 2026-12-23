"""VeraProse: local-first AI writing auditor, personal voice matcher, and fact-locked naturalizer."""

from veraprose.analyzer import audit_text, compare_syntactic_skeleton
from veraprose.fact_guard import extract_facts, verify_facts
from veraprose.models import (
    AuditReport,
    FactAuditReport,
    FactManifest,
    RewriteRequest,
    RewriteResult,
    SkeletonComparison,
    VoiceProfile,
)
from veraprose.pipeline import run_pipeline
from veraprose.providers import list_providers
from veraprose.voice import (
    build_voice_profile,
    list_voice_profiles,
    load_voice_profile,
    save_voice_profile,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "AuditReport",
    "FactAuditReport",
    "FactManifest",
    "RewriteRequest",
    "RewriteResult",
    "SkeletonComparison",
    "VoiceProfile",
    "audit_text",
    "build_voice_profile",
    "compare_syntactic_skeleton",
    "extract_facts",
    "list_providers",
    "list_voice_profiles",
    "load_voice_profile",
    "run_pipeline",
    "save_voice_profile",
    "verify_facts",
]
