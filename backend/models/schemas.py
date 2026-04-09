from pydantic import BaseModel
from typing import Optional


class AttackResult(BaseModel):
    attack_name: str
    attack_description: str
    transformed_image_b64: str
    watermark_detected: bool
    decoded_data: Optional[dict] = None
    survived: bool
    error: Optional[str] = None


class RobustnessResponse(BaseModel):
    original_image_b64: str
    watermarked_image_b64: str
    watermark_payload: dict
    results: list[AttackResult]
    attacks_survived: int
    total_attacks: int
    robustness_score: float
    summary: str


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
