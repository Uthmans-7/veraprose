"""VeraProse: local-first AI writing auditor, personal voice matcher, and prose editor with factual review."""

from veraprose.analyzer import audit_text, compare_syntactic_skeleton
from veraprose.documents import read_document, write_document
from veraprose.fact_guard import extract_facts, verify_facts
from veraprose.markup import ShieldedDocument, restore_markup, shield_markup
from veraprose.models import (
    AuditReport,
    FactAuditReport,
    FactManifest,
    NeuralDetectorReport,
    RewriteRequest,
    RewriteResult,
    SkeletonComparison,
    VoiceProfile,
    WatermarkReport,
)
from veraprose.neural_detector import (
    analyze_watermarks,
    run_neural_detectors,
    strip_invisible_watermarks,
)
from veraprose.pipeline import run_pipeline
from veraprose.providers import list_providers
from veraprose.voice import (
    build_voice_profile,
    list_voice_profiles,
    load_voice_profile,
    save_voice_profile,
)

__version__ = "0.3.1"

__all__ = [
    "AuditReport",
    "FactAuditReport",
    "FactManifest",
    "NeuralDetectorReport",
    "RewriteRequest",
    "RewriteResult",
    "ShieldedDocument",
    "SkeletonComparison",
    "VoiceProfile",
    "WatermarkReport",
    "__version__",
    "analyze_watermarks",
    "audit_text",
    "build_voice_profile",
    "compare_syntactic_skeleton",
    "extract_facts",
    "list_providers",
    "list_voice_profiles",
    "load_voice_profile",
    "read_document",
    "restore_markup",
    "run_neural_detectors",
    "run_pipeline",
    "save_voice_profile",
    "shield_markup",
    "strip_invisible_watermarks",
    "verify_facts",
    "write_document",
]
