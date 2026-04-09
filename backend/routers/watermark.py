import base64
import os
import logging
from fastapi import APIRouter, UploadFile, File, HTTPException
from models.schemas import RobustnessResponse, AttackResult
from services.steg_api import StegAIClient, StegAPIError, CREDIT_LIMIT, CREDITS_PER_RUN
from services.attacks import run_all_attacks, ATTACKS

logger = logging.getLogger(__name__)
router = APIRouter()

ALLOWED_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/webp"}
MAX_BYTES     = 10 * 1024 * 1024  # 10 MB


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("utf-8")


@router.post("/test-robustness", response_model=RobustnessResponse)
async def test_robustness(file: UploadFile = File(...)):
    # Validate API key is set
    api_key = os.environ.get("STEG_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="STEG_API_KEY environment variable is not set.")

    # Validate file type
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported type: {file.content_type}. Use PNG or JPEG.")

    image_bytes = await file.read()

    # Validate file size
    if len(image_bytes) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="File too large. Maximum 10MB.")

    logger.info(f"Starting robustness test — file: {file.filename}, size: {len(image_bytes)} bytes")

    client = StegAIClient(api_key)

    # Preflight: ensure enough credits for full run (1 encode + 13 decodes)
    try:
        client._check_credits()
    except StegAPIError as e:
        raise HTTPException(status_code=402, detail=str(e))

    # Step 1: Watermark the original image
    try:
        watermarked_bytes, payload_data = client.encode(
            image_bytes,
            file.filename or "image.png"
        )
    except StegAPIError as e:
        logger.error(f"Encode failed: {e}")
        raise HTTPException(status_code=502, detail=f"Steg.AI encode failed: {str(e)}")

    logger.info(f"Watermark embedded. Running {len(ATTACKS)} attacks...")

    # Step 2: Run all 8 attacks on the watermarked image
    attacked_images = run_all_attacks(watermarked_bytes)

    # Step 3: Decode each attacked image via Steg.AI
    results: list[AttackResult] = []
    for i, (attack_name, attacked_bytes, description) in enumerate(attacked_images):
        logger.info(f"Decoding attack {i + 1}/{len(ATTACKS)}: {attack_name}")
        safe_name = attack_name.lower().replace(" ", "_")
        decode_result = client.decode(attacked_bytes, f"attacked_{safe_name}.png")

        detected = decode_result.get("detected", False)
        results.append(AttackResult(
            attack_name=attack_name,
            attack_description=description,
            transformed_image_b64=b64(attacked_bytes),
            watermark_detected=detected,
            decoded_data=decode_result.get("data"),
            survived=detected,
            error=decode_result.get("error"),
        ))

    # Step 4: Compute score and build summary
    survived = sum(1 for r in results if r.survived)
    total    = len(results)
    score    = round((survived / total) * 100, 1) if total > 0 else 0.0

    if score == 100:
        summary = "Perfect robustness — the watermark survived every attack."
    elif score >= 75:
        summary = f"Strong robustness — survived {survived}/{total} attacks. Minor vulnerabilities detected."
    elif score >= 50:
        summary = f"Moderate robustness — survived {survived}/{total} attacks. Several attack vectors defeated the watermark."
    else:
        summary = f"Low robustness — only survived {survived}/{total} attacks. Significant vulnerabilities found."

    logger.info(f"Test complete — score: {score}% ({survived}/{total})")

    return RobustnessResponse(
        original_image_b64=b64(image_bytes),
        watermarked_image_b64=b64(watermarked_bytes),
        watermark_payload=payload_data,
        results=results,
        attacks_survived=survived,
        total_attacks=total,
        robustness_score=score,
        summary=summary,
    )


@router.get("/credits")
def check_credits():
    api_key = os.environ.get("STEG_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="STEG_API_KEY not set")
    client = StegAIClient(api_key)
    try:
        used = client.get_credits_used()
        remaining = CREDIT_LIMIT - used
        runs_remaining = remaining // CREDITS_PER_RUN
        return {
            "used": used,
            "remaining": remaining,
            "limit": CREDIT_LIMIT,
            "credits_per_run": CREDITS_PER_RUN,
            "runs_remaining": runs_remaining,
            "safe": remaining >= CREDITS_PER_RUN,
        }
    except StegAPIError as e:
        raise HTTPException(status_code=502, detail=str(e))
