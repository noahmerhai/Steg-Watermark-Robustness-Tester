# Steg.AI Watermark Robustness Tester

Upload any image, embed an invisible forensic watermark via the [Steg.AI](https://steg.ai) API, run 13 real-world attacks against it, and see exactly which attacks the watermark survives — with a robustness score, per-attack breakdown, and decoded payload readout.

---

## What it does

Forensic watermarking is only as useful as its resistance to tampering. This tool automates the full test loop:

1. **Embeds** a forensic watermark in your image via Steg.AI's encode API
2. **Runs 13 attacks** — 8 classical transforms and 5 AI-model attacks — against the watermarked image
3. **Decodes** each attacked image through Steg.AI to check whether the watermark survived
4. **Reports** a robustness score, per-attack survival status, and the decoded payload where detected

### Attack suite

| # | Attack | Method |
|---|--------|--------|
| 1 | JPEG Compression | Re-encode quality 30 |
| 2 | Resize 50% | Downscale + upscale (Lanczos) |
| 3 | Center Crop | Remove 10% each edge |
| 4 | Gaussian Blur | σ=2, 5×5 kernel |
| 5 | Color Grade | Brightness +30%, contrast −15%, saturation +20% |
| 6 | Screenshot Sim | Gaussian noise + JPEG Q75 |
| 7 | Horizontal Flip | Mirror image |
| 8 | Text Overlay | Semi-transparent banner + caption |
| 9 | AI Style Transfer | SD img2img strength 0.1 |
| 10 | AI Upscaling | SD img2img strength 0.3 + resize |
| 11 | AI Inpainting | SD inpaint center 30% ellipse |
| 12 | AI Img2Img | SD img2img strength 0.85 |
| 13 | Simulated Deepfake | OpenCV face detect + SD inpaint replacement |

AI attacks 9–13 use `runwayml/stable-diffusion-v1-5` and `runwayml/stable-diffusion-inpainting` downloaded from HuggingFace (~4 GB total, cached after first run). They add roughly 3–5 minutes to total run time.

---

## Architecture

```
steg-robustness-tester/
├── backend/                  # FastAPI — Python 3.11
│   ├── main.py               # App factory, CORS, router mount
│   ├── requirements.txt      # Core dependencies
│   ├── .env.example          # API key template
│   ├── routers/
│   │   └── watermark.py      # POST /api/test-robustness, GET /api/credits
│   ├── services/
│   │   ├── steg_api.py       # Steg.AI API client + credit guard
│   │   └── attacks.py        # All 13 attack implementations
│   └── models/
│       └── schemas.py        # Pydantic request/response models
└── frontend/                 # Next.js 14 — TypeScript, Tailwind, Recharts
    ├── src/app/
    │   ├── page.tsx           # Main UI — upload, results, attack cards
    │   └── globals.css        # Tailwind base + custom animations
    └── .env.local.example    # API URL template
```

**Backend → Steg.AI flow per run:**
1. Presign upload URL → PUT image to S3
2. POST `/encode` → poll `/status/{id}` → download watermarked image
3. For each of the 13 attacks: presign → upload attacked image → POST `/decode` → poll status

**Credit accounting:** `CREDIT_LIMIT = 90` (safe ceiling, 10 below the 100 billing threshold). Each full run costs `CREDITS_PER_RUN = 14` credits (1 encode + 13 decodes). The backend checks remaining credits before every run and blocks with HTTP 402 if insufficient.

---

## Requirements

### System

| Tool | Minimum version |
|------|----------------|
| Python | 3.11 |
| Node.js | 18 |
| npm | 9 |

### Steg.AI API key

You need a [Steg.AI](https://steg.ai) account with API access. Get your key from the Steg.AI dashboard.

---

## Installation

### 1. Clone the repo

```bash
git clone  https://github.com/noahmerhai/Steg-Watermark-Robustness-Tester.git
cd steg-robustness-tester
```

### 2. Backend

```bash
cd backend
python -m venv venv
```

Activate the virtualenv:

```bash
# macOS / Linux
source venv/bin/activate

# Windows (Command Prompt)
venv\Scripts\activate.bat

# Windows (PowerShell)
venv\Scripts\Activate.ps1
```

Install core dependencies:

```bash
pip install -r requirements.txt
```

Install AI attack dependencies (required for attacks 9–13):

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install diffusers transformers accelerate
```

> **GPU (optional):** If you have a CUDA-capable GPU, replace the torch install with the appropriate CUDA wheel from [pytorch.org](https://pytorch.org/get-started/locally/). AI attacks will run significantly faster.

Set your API key:

```bash
cp .env.example .env
# Edit .env and set STEG_API_KEY=<your key>
```

### 3. Frontend

```bash
cd ../frontend
npm install
```

Set the backend URL:

```bash
cp .env.local.example .env.local
# Default value is correct for local development:
# NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## Running locally

Open two terminals.

**Terminal 1 — backend:**

```bash
cd backend
source venv/bin/activate   # or venv\Scripts\activate on Windows
uvicorn main:app --reload --port 8000
```

**Terminal 2 — frontend:**

```bash
cd frontend
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

---

## Verifying the setup

Once the backend is running, hit the health and credits endpoints to confirm everything is wired up:

```bash
# Backend health
curl http://localhost:8000/health
# → {"status":"ok"}

# Credit status
curl http://localhost:8000/api/credits
```

Expected credits response (values will reflect your actual usage):

```json
{
  "used": 65,
  "remaining": 25,
  "limit": 90,
  "credits_per_run": 14,
  "runs_remaining": 1,
  "safe": true
}
```

The frontend header will show remaining credits and runs. An amber banner appears above the run button when you are on your last run; a red banner appears if credits are exhausted and the run button is disabled.

---

## Environment variables

### Backend — `backend/.env`

| Variable | Required | Description |
|----------|----------|-------------|
| `STEG_API_KEY` | Yes | Your Steg.AI API key |

### Frontend — `frontend/.env.local`

| Variable | Required | Description |
|----------|----------|-------------|
| `NEXT_PUBLIC_API_URL` | No | Backend base URL. Defaults to `http://localhost:8000` |

---

## API reference

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Backend health check |
| `GET` | `/api/credits` | Credit usage, remaining runs, safe-to-run flag |
| `POST` | `/api/test-robustness` | Run full watermark + 13-attack test on uploaded image |

### POST `/api/test-robustness`

**Request:** `multipart/form-data` with a `file` field. Accepts PNG, JPEG, WEBP up to 10 MB.

**Response:**

```json
{
  "original_image_b64": "...",
  "watermarked_image_b64": "...",
  "watermark_payload": { "message": "...", "location": "...", "ip_address": "..." },
  "results": [
    {
      "attack_name": "JPEG Compression",
      "attack_description": "...",
      "transformed_image_b64": "...",
      "watermark_detected": true,
      "decoded_data": { ... },
      "survived": true,
      "error": null
    }
  ],
  "attacks_survived": 9,
  "total_attacks": 13,
  "robustness_score": 69.2,
  "summary": "Moderate robustness — survived 9/13 attacks."
}
```

**Error codes:**

| Code | Meaning |
|------|---------|
| 400 | Unsupported file type or file exceeds 10 MB |
| 402 | Insufficient credits — not enough for a full run |
| 500 | `STEG_API_KEY` not configured |
| 502 | Steg.AI API error (encode or decode failed) |

---

## Credit management

Each test run consumes **14 credits** (1 encode + 13 decodes). The backend enforces a soft ceiling of **90 credits** — 10 below the Steg.AI billing threshold of 100 — to prevent unexpected charges.

The preflight check runs before encode so no credits are spent if you are already at the limit. Check your balance at any time:

```bash
curl http://localhost:8000/api/credits
```

If the raw usage response does not parse correctly (field name mismatch from the API), the backend logs `Raw usage response: ...` at INFO level. Paste that log output and update the `get_credits_used` field-name list in `services/steg_api.py` accordingly.

---

## Notes on AI attacks

- **First run:** Stable Diffusion models are downloaded from HuggingFace Hub on demand (~4 GB). Subsequent runs use the local cache.
- **Attack 13 (Simulated Deepfake)** requires a clear, front-facing portrait. If no face is detected via OpenCV Haar cascade, that attack returns an error in the result and is scored as defeated — the test still completes for all other attacks.
- **CPU vs GPU:** All AI attacks default to `torch.float32` CPU inference. Expect 3–5 minutes per run on CPU. A CUDA GPU reduces this to under a minute.
- **Memory:** Running all 5 AI attacks requires approximately 8 GB RAM on CPU. The pipelines share model weights where possible and use `enable_attention_slicing()` to reduce peak usage.

---

## Built with

- [Steg.AI](https://steg.ai) — forensic watermarking API
- [FastAPI](https://fastapi.tiangolo.com) — backend framework
- [httpx](https://www.python-httpx.org) — async HTTP client
- [Pillow](https://pillow.readthedocs.io) + [OpenCV](https://opencv.org) — classical image transforms
- [PyTorch](https://pytorch.org) + [Diffusers](https://huggingface.co/docs/diffusers) — AI attack pipelines
- [Next.js 14](https://nextjs.org) — frontend framework
- [Tailwind CSS](https://tailwindcss.com) — styling
- [Recharts](https://recharts.org) — results bar chart
