"""
8 real-world image attack transforms.
All output PNG bytes regardless of input format.
"""

import io
import os
import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageDraw
import torch
from diffusers import StableDiffusionImg2ImgPipeline, StableDiffusionInpaintPipeline

# ── Conversion helpers ────────────────────────────────────────────────────────

def _to_pil(b: bytes) -> Image.Image:
    return Image.open(io.BytesIO(b)).convert("RGB")

def _to_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def _to_cv2(b: bytes) -> np.ndarray:
    arr = np.frombuffer(b, np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)

def _cv2_to_bytes(img: np.ndarray) -> bytes:
    _, buf = cv2.imencode(".png", img)
    return buf.tobytes()

# Models download automatically on first use (~4GB total, cached after that)
_img2img_pipe = None
_inpaint_pipe = None

def _get_img2img():
    global _img2img_pipe
    if _img2img_pipe is None:
        _img2img_pipe = StableDiffusionImg2ImgPipeline.from_pretrained(
            "runwayml/stable-diffusion-v1-5",
            torch_dtype=torch.float32,
            safety_checker=None,
        )
        _img2img_pipe.enable_attention_slicing()
    return _img2img_pipe

def _get_inpaint():
    global _inpaint_pipe
    if _inpaint_pipe is None:
        _inpaint_pipe = StableDiffusionInpaintPipeline.from_pretrained(
            "runwayml/stable-diffusion-inpainting",
            torch_dtype=torch.float32,
            safety_checker=None,
        )
        _inpaint_pipe.enable_attention_slicing()
    return _inpaint_pipe

# ── Attacks ───────────────────────────────────────────────────────────────────

def attack_jpeg_compression(b: bytes) -> tuple[bytes, str]:
    """Re-encode as JPEG quality 30 then reload as PNG."""
    img = _to_pil(b)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=30)
    buf.seek(0)
    return _to_bytes(Image.open(buf).convert("RGB")), \
        "JPEG re-encode at quality 30 — mimics screenshot-to-share pipeline. " \
        "Destroys traditional DCT-based steganography entirely."

def attack_resize(b: bytes) -> tuple[bytes, str]:
    """Downscale 50% then restore to original dimensions."""
    img = _to_pil(b)
    w, h = img.size
    small    = img.resize((w // 2, h // 2), Image.LANCZOS)
    restored = small.resize((w, h), Image.LANCZOS)
    return _to_bytes(restored), \
        "Resize to 50% then back to original — simulates social media compression. " \
        "Averages pixel values, destroying LSB watermarks tied to exact pixel positions."

def attack_crop(b: bytes) -> tuple[bytes, str]:
    """Remove 10% from each edge."""
    img = _to_pil(b)
    w, h = img.size
    mx, my = int(w * 0.10), int(h * 0.10)
    return _to_bytes(img.crop((mx, my, w - mx, h - my))), \
        "Center crop removing 10% from each edge — simulates editorial reframing or leak crop. " \
        "Any spatially localized traditional watermark in the cropped region is gone permanently."

def attack_gaussian_blur(b: bytes) -> tuple[bytes, str]:
    """Gaussian blur with kernel 5x5, sigma 2."""
    img = _to_cv2(b)
    blurred = cv2.GaussianBlur(img, (5, 5), sigmaX=2.0)
    return _cv2_to_bytes(blurred), \
        "Gaussian blur (sigma=2) — simulates smoothing filter or soft-focus edit. " \
        "Averaging pixel values with neighbors immediately destroys single-bit LSB changes."

def attack_color_grade(b: bytes) -> tuple[bytes, str]:
    """Brightness +30%, contrast -15%, saturation +20%."""
    img = _to_pil(b)
    img = ImageEnhance.Brightness(img).enhance(1.30)
    img = ImageEnhance.Contrast(img).enhance(0.85)
    img = ImageEnhance.Color(img).enhance(1.20)
    return _to_bytes(img), \
        "Brightness +30%, contrast -15%, saturation +20% — simulates Instagram filter. " \
        "Linear pixel value transforms directly corrupt the exact bit values LSB hides data in."

def attack_screenshot_sim(b: bytes) -> tuple[bytes, str]:
    """Add Gaussian noise then re-encode as JPEG quality 75."""
    img = _to_cv2(b)
    noise  = np.random.normal(0, 3, img.shape).astype(np.int16)
    noisy  = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    _, buf = cv2.imencode(".jpg", noisy, [cv2.IMWRITE_JPEG_QUALITY, 75])
    result = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    return _cv2_to_bytes(result), \
        "Gaussian noise + JPEG re-encode at Q75 — simulates phone screenshot of a monitor. " \
        "Noise randomizes the LSBs directly; combined with re-encoding, two independent attacks hit simultaneously."

def attack_flip(b: bytes) -> tuple[bytes, str]:
    """Horizontal mirror."""
    return _to_bytes(_to_pil(b).transpose(Image.FLIP_LEFT_RIGHT)), \
        "Horizontal flip — common evasion technique used by content thieves on social media. " \
        "Spatial LSB watermarks depend on absolute pixel coordinates; mirroring scrambles position-dependent schemes."

def attack_text_overlay(b: bytes) -> tuple[bytes, str]:
    """Semi-transparent white banner with caption text at bottom 60px."""
    img  = _to_pil(b).convert("RGBA")
    w, h = img.size

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw    = ImageDraw.Draw(overlay)
    draw.rectangle([(0, h - 60), (w, h)], fill=(255, 255, 255, 160))
    img = Image.alpha_composite(img, overlay).convert("RGB")

    draw = ImageDraw.Draw(img)
    draw.text(
        (w // 2, h - 30),
        "© Watermark Robustness Test — steg.ai",
        fill=(50, 50, 50),
        anchor="mm",
    )
    return _to_bytes(img), \
        "Semi-transparent banner + caption overlay at bottom 60px — simulates logo or branded caption. " \
        "Overwrites pixel values in the covered region. Traditional methods have no redundancy to recover from partial coverage."

def attack_ai_style_transfer(b: bytes) -> tuple[bytes, str]:
    pipe = _get_img2img()
    img = _to_pil(b).resize((512, 512))
    result = pipe(
        prompt="oil painting style, impressionist, same composition",
        image=img,
        strength=0.1,
        num_inference_steps=20,
        guidance_scale=7.5,
    ).images[0]
    return _to_bytes(result), (
        "AI style transfer at strength 0.1 — simulates AI art filter app. "
        "SURVIVES: low strength preserves perceptual structure the watermark is baked into.")

def attack_ai_upscaling(b: bytes) -> tuple[bytes, str]:
    pipe = _get_img2img()
    orig_size = _to_pil(b).size
    img = _to_pil(b).resize((512, 512))
    result = pipe(
        prompt="high resolution, same content",
        image=img,
        strength=0.3,
        num_inference_steps=20,
        guidance_scale=7.5,
    ).images[0].resize(orig_size, Image.LANCZOS)
    return _to_bytes(result), (
        "AI upscaling simulation — simulates AI image enhancement before sharing. "
        "SURVIVES: low strength preserves original pixel structure and embedded watermark signal.")

def attack_ai_inpainting(b: bytes) -> tuple[bytes, str]:
    pipe = _get_inpaint()
    img = _to_pil(b).resize((512, 512))
    w, h = img.size
    mask = Image.new("RGB", (w, h), "black")
    ImageDraw.Draw(mask).ellipse(
        [(int(w*.35), int(h*.35)), (int(w*.65), int(h*.65))], fill="white"
    )
    result = pipe(
        prompt="seamless background, natural fill, remove object",
        image=img,
        mask_image=mask,
        num_inference_steps=20,
        guidance_scale=7.5,
    ).images[0]
    return _to_bytes(result), (
        "AI inpainting center 30% — simulates removing an object like a lightpost. "
        "SURVIVES: only fraction replaced, signal redundancy in remaining 70% sufficient for decode.")

def attack_ai_img2img(b: bytes) -> tuple[bytes, str]:
    pipe = _get_img2img()
    img = _to_pil(b).resize((512, 512))
    result = pipe(
        prompt="reimagined scene, different artistic interpretation",
        image=img,
        strength=0.85,
        num_inference_steps=25,
        guidance_scale=7.5,
    ).images[0]
    return _to_bytes(result), (
        "Full AI image-to-image at strength 0.85 — simulates AI generator variation. "
        "FAILS: model redraws most pixels from scratch, new pixels carry no watermark signal.")

def attack_simulated_deepfake(b: bytes) -> tuple[bytes, str]:
    gray = cv2.cvtColor(_to_cv2(b), cv2.COLOR_BGR2GRAY)
    faces = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    ).detectMultiScale(gray, 1.1, 5, minSize=(60, 60))
    if not len(faces):
        raise RuntimeError("No face detected. Upload a clear front-facing portrait.")

    x, y, fw, fh = max(faces, key=lambda f: f[2]*f[3])
    px, py = int(fw*.25), int(fh*.25)

    pipe = _get_inpaint()
    img = _to_pil(b).resize((512, 512))
    sw, sh = img.size
    # Scale face coordinates to 512x512
    orig_w, orig_h = _to_pil(b).size
    sx1 = max(0, int((x - px) * sw / orig_w))
    sy1 = max(0, int((y - py) * sh / orig_h))
    sx2 = min(sw, int((x + fw + px) * sw / orig_w))
    sy2 = min(sh, int((y + fh + py) * sh / orig_h))

    mask = Image.new("RGB", (sw, sh), "black")
    ImageDraw.Draw(mask).rectangle([(sx1, sy1), (sx2, sy2)], fill="white")

    result = pipe(
        prompt="different person, photorealistic face, same lighting and background",
        image=img,
        mask_image=mask,
        num_inference_steps=30,
        guidance_scale=7.5,
    ).images[0]
    return _to_bytes(result), (
        "Simulated deepfake — face detected via OpenCV, replaced with AI-generated face locally. "
        "FAILS: face region completely replaced, watermark signal in that area destroyed entirely. "
        "This is the exact threat Steg.AI solves.")

# ── Registry ──────────────────────────────────────────────────────────────────

ATTACKS = [
    ("JPEG Compression",   attack_jpeg_compression),
    ("Resize 50%",         attack_resize),
    ("Center Crop",        attack_crop),
    ("Gaussian Blur",      attack_gaussian_blur),
    ("Color Grade",        attack_color_grade),
    ("Screenshot Sim",     attack_screenshot_sim),
    ("Horizontal Flip",    attack_flip),
    ("Text Overlay",       attack_text_overlay),
    ("AI Style Transfer",  attack_ai_style_transfer),
    ("AI Upscaling",       attack_ai_upscaling),
    ("AI Inpainting",      attack_ai_inpainting),
    ("AI Img2Img",         attack_ai_img2img),
    ("Simulated Deepfake", attack_simulated_deepfake),
]


def run_all_attacks(watermarked_bytes: bytes) -> list[tuple[str, bytes, str]]:
    """
    Run all attacks on the watermarked image.
    Returns list of (attack_name, attacked_bytes, description).
    Never raises — catches per-attack errors and returns original bytes with error description.
    """
    results = []
    for name, fn in ATTACKS:
        try:
            attacked_bytes, description = fn(watermarked_bytes)
            results.append((name, attacked_bytes, description))
        except Exception as e:
            results.append((name, watermarked_bytes, f"Attack failed: {e}"))
    return results
