"""Core Pydantic data schemas for VeraProse."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, computed_field

Severity = Literal["high", "medium", "low"]
RiskBand = Literal["low", "moderate", "elevated", "high"]
FactKind = Literal[
    "percentage",
    "currency",
    "number",
    "year_date",
    "citation",
    "quote",
    "url",
    "qualifier",
]
RewriteMode = Literal["balanced", "structural", "academic", "casual", "minimal"]


class FlaggedSpan(BaseModel):
    """A specific substring flagged by the local AI-pattern auditor."""

    start: int
    end: int
    text: str
    category: str
    rule_id: str
    severity: Severity
    explanation: str
    suggestion: str


class WindowScore(BaseModel):
    """Style pattern score for an overlapping sliding sentence window."""

    window_index: int
    start_sentence: int
    end_sentence: int
    text_preview: str
    risk_score: float = Field(ge=0.0, le=100.0)


class StylometryMetrics(BaseModel):
    """Quantitative linguistic and structural metrics for a text."""

    word_count: int
    sentence_count: int
    avg_sentence_length: float
    sentence_length_std: float
    burstiness_cv: float
    lexical_diversity_ttr: float
    flesch_reading_ease: float
    flesch_kincaid_grade: float
    passive_voice_ratio: float
    em_dash_per_100_words: float
    transition_per_100_words: float
    cliche_count: int
    repeated_opener_ratio: float
    contraction_rate: float


class WatermarkFinding(BaseModel):
    """A detected invisible Unicode character or mixed-script homoglyph artifact."""

    kind: str
    codepoint: str
    label: str
    count: int


class WatermarkReport(BaseModel):
    """Zero-dependency watermark & invisible artifact forensics report."""

    has_hidden_artifacts: bool = False
    invisible_char_count: int = 0
    homoglyph_word_count: int = 0
    findings: list[WatermarkFinding] = Field(default_factory=list)


class NeuralDetectorReport(BaseModel):
    """Optional zero-shot Binoculars & Fast-DetectGPT local neural scoring report."""

    available: bool = False
    observer_model: str = "Qwen/Qwen2.5-0.5B"
    performer_model: str = "Qwen/Qwen2.5-0.5B-Instruct"
    binoculars_score: float | None = None
    fast_detectgpt_z: float | None = None
    verdict: Literal["human-like", "mixed", "ai-like", "unavailable"] = "unavailable"
    message: str = ""


class AuditReport(BaseModel):
    """Full local multi-signal audit of an input text."""

    overall_risk_score: float = Field(
        ge=0.0, le=100.0, description="Style pattern score (0–100). It does not predict Turnitin or any other AI detector."
    )
    risk_band: RiskBand
    metrics: StylometryMetrics
    flagged_spans: list[FlaggedSpan] = Field(default_factory=list)
    window_scores: list[WindowScore] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    watermark_report: WatermarkReport | None = None
    neural_signals: NeuralDetectorReport | None = None


class FactItem(BaseModel):
    """An atomic factual anchor extracted from source prose."""

    kind: FactKind
    value: str
    normalized: str
    context: str = ""

    @property
    def match_key(self) -> tuple[str, str]:
        """Compare bare years with equivalent counts without changing their reported kind."""
        if self.kind == "year_date" and self.normalized.isdecimal():
            return "number", self.normalized
        return self.kind, self.normalized


class FactManifest(BaseModel):
    """All factual anchors extracted prior to rewriting."""

    items: list[FactItem] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)


class FactIssue(BaseModel):
    """A factual drift or qualifier-strengthening issue detected post-rewrite."""

    kind: str
    severity: Literal["critical", "warning"]
    expected: str
    message: str


ReviewLevel = Literal["fact_changed", "meaning_changed", "reworded"]


class ReviewReason(BaseModel):
    """Why a sentence review has its level."""

    kind: str
    message: str


class SentenceReview(BaseModel):
    """One changed sentence group, its level and the reasons for it.

    fact_changed: a hard anchor in this group is unmatched.
    meaning_changed: a targeted meaning check gave a reason.
    reworded: changed, but no check matched. Compare it yourself.
    """

    original: str
    edited: str
    changed_words: str
    level: ReviewLevel = "reworded"
    reasons: list[ReviewReason] = Field(default_factory=list)


class FactAuditReport(BaseModel):
    """Verification report comparing source facts against rewritten text."""

    decision: Literal["clear", "flag", "review"] = "review"
    total_facts: int
    preserved_count: int
    sentence_reviews: list[SentenceReview] = Field(default_factory=list)
    dropped_facts: list[FactItem] = Field(default_factory=list)
    qualifier_warnings: list[FactIssue] = Field(default_factory=list)
    issues: list[FactIssue] = Field(default_factory=list)


    @computed_field
    @property
    def passed(self) -> bool:
        return self.decision == "clear"

    @computed_field
    @property
    def anchor_match_score(self) -> float | None:
        """Percent of source hard anchors matched. Undefined for an empty source set."""
        if not self.total_facts:
            return None
        return round(100 * self.preserved_count / self.total_facts, 1)


class VoiceProfile(BaseModel):
    """Reusable stylometric fingerprint extracted from an author's writing samples."""

    name: str
    sample_count: int
    word_count: int
    avg_sentence_length: float
    sentence_length_std: float
    burstiness_cv: float
    contraction_rate: float
    formality_score: float = Field(ge=0.0, le=100.0)
    em_dash_rate: float
    question_rate: float
    exclamation_rate: float
    avg_word_length: float
    common_openers: list[str] = Field(default_factory=list)
    sample_excerpts: list[str] = Field(default_factory=list)
    style_directive: str


class SkeletonComparison(BaseModel):
    """Measures whether a rewrite changed syntactic structure or only swapped nouns."""

    verbatim_5gram_overlap: float = Field(ge=0.0, le=1.0)
    function_word_skeleton_similarity: float = Field(ge=0.0, le=1.0)
    length_ratio: float = Field(ge=0.0)
    structure_changed: bool


class RewriteRequest(BaseModel):
    """Input payload for the VeraProse rewriting pipeline."""

    text: str = Field(min_length=1)
    provider: str = "local-clean"
    model: str | None = None
    api_key: str | None = None
    base_url: str | None = None
    mode: RewriteMode = "balanced"
    voice_profile: VoiceProfile | None = None
    voice_samples: list[str] = Field(default_factory=list)
    max_repair_passes: int = Field(default=1, ge=0, le=3)
    temperature: float = Field(default=0.7, ge=0.0, le=1.5)
    preserve_markup: bool = True
    clean_watermarks: bool = True


class RewriteResult(BaseModel):
    """Complete output of the VeraProse multi-pass pipeline."""

    original: str
    rewritten: str
    provider: str
    model: str
    mode: RewriteMode
    audit_before: AuditReport
    audit_after: AuditReport
    fact_audit: FactAuditReport
    skeleton_comparison: SkeletonComparison
    repair_passes: int = 0
    locked_markup_blocks: int = 0
    warnings: list[str] = Field(default_factory=list)
