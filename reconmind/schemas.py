from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class InvestigationDecision(BaseModel):
    model_config = ConfigDict(extra='forbid')
    exception_type: Literal['MISSING_LEASE','MISSING_INVOICE','ASSIGNMENT_MISMATCH','AMOUNT_MISMATCH','DUPLICATE_CANDIDATE','INSUFFICIENT_EVIDENCE']
    root_cause: str = Field(min_length=5,max_length=1200)
    recommendation: str = Field(min_length=5,max_length=1200)
    evidence_ids: list[str] = Field(default_factory=list)
    proposed_action: Literal['INVESTIGATE','WAIT_FOR_POSTING','REQUEST_CORRECTION','PROPOSE_PNL_POSTING']
    confidence_hint: float | None = Field(default=None,ge=0,le=1,description='Uncalibrated LLM estimate; never an approval threshold')
    requires_human_approval: bool = True

class RiskAssessment(BaseModel):
    model_config = ConfigDict(extra='forbid')
    supported: bool
    policy_compliant: bool
    concerns: list[str] = Field(default_factory=list)
    requires_manual_investigation: bool = False
