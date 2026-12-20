"""One selection, two editions. No generated field can supply a primary text."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Language = Literal["en", "sv"]
RelationLabel = Literal["Resonates with", "Deepens", "Contrasts with", "Grounds"]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Reflection(Contract):
    plain_reading_text: Line
    deeper_reading_text: Line
    why_matched_text: Line
    interpretation_text: Line
    tension_text: Line | None
    practical_step_text: Line
    reflection_questions: list[Line] = Field(min_length=3, max_length=3)

    @field_validator("reflection_questions")
    @classmethod
    def distinct_questions(cls, questions: list[str]) -> list[str]:
        if len({q.casefold() for q in questions}) != 3:
            raise ValueError("Provide three different questions")
        return questions

    def public_fields(self) -> dict:
        return {key.removesuffix("_text") + "_ai_assisted": value for key, value in self.model_dump().items()}


class AskNotes(Reflection):
    theme_labels: list[Line] = Field(min_length=1, max_length=3)

    def public_fields(self) -> dict:
        fields = super().public_fields()
        fields["theme_labels"] = fields.pop("theme_labels_ai_assisted")
        return fields


class DailyNotes(Reflection):
    daily_rationale_text: Line


class AskRelationItem(Contract):
    id: str
    relation_label: RelationLabel


class AskLLMOutput(Contract):
    selected_canonical_ids: list[str] = Field(min_length=2, max_length=2)
    selected_thomas_id: str
    relations: list[AskRelationItem] = Field(min_length=3, max_length=3)
    en: AskNotes
    sv: AskNotes

    @model_validator(mode="after")
    def check_relations(self) -> AskLLMOutput:
        ids = {*self.selected_canonical_ids, self.selected_thomas_id}
        if len(ids) != 3 or {r.id for r in self.relations} != ids:
            raise ValueError("Select distinct texts and label each exactly once")
        return self

    def check_sources(self, canonical: set[str], thomas: set[str]) -> None:
        if not set(self.selected_canonical_ids) <= canonical or self.selected_thomas_id not in thomas:
            raise ValueError("Invalid source selection")


class DailyLLMOutput(Contract):
    selected_canonical_id: str
    selected_thomas_id: str
    en: DailyNotes
    sv: DailyNotes

    def check_sources(self, canonical: set[str], thomas: set[str]) -> None:
        if self.selected_canonical_id not in canonical or self.selected_thomas_id not in thomas:
            raise ValueError("Invalid source selection")
