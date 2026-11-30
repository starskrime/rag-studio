from pydantic import BaseModel, Field

# Bump whenever SearchRepresentation or the message layout changes; part of the cache key.
SCHEMA_VERSION = 1


class FormulaTranscription(BaseModel):
    source_id: str = Field(
        description="Artifact id or element id of the formula; empty string when unknown."
    )
    latex: str = Field(description="LaTeX of the formula, exactly as readable.")
    confidence_note: str = Field(
        description="What is unclear or uncertain about this transcription; empty if nothing."
    )


class SearchRepresentation(BaseModel):
    search_text: str = Field(
        description="Search-optimized text describing the chunk. Use only what is visible or stated."
    )
    formula_transcriptions: list[FormulaTranscription] = Field(
        description="Formulas that can be read. Return an empty list rather than guess."
    )
    warnings: list[str] = Field(
        description="Unreadable, cut off or ambiguous parts, stated instead of invented."
    )
