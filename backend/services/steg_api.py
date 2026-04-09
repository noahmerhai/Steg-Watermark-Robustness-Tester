import time
import httpx
import logging

logger = logging.getLogger(__name__)

BASE_URL      = "https://server.api.steg.ai"
POLL_INTERVAL = 2    # seconds between status checks
POLL_TIMEOUT  = 120  # max seconds to wait before giving up
CREDIT_LIMIT    = 90   # enforced ceiling — 10 below 100 billing threshold
CREDITS_PER_RUN = 14   # 1 encode + 13 decodes


class StegAPIError(Exception):
    pass


class StegAIClient:
    def __init__(self, api_key: str):
        self.headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
        }

    # ── CREDIT GUARD ──────────────────────────────────────────────────────

    def get_usage_raw(self) -> dict:
        r = httpx.get(f"{BASE_URL}/usage", headers=self.headers,
                      params={"category": "credit", "timeframe": "current_month"}, timeout=15)
        if r.status_code != 200:
            raise StegAPIError(f"Usage fetch failed [{r.status_code}]: {r.text}")
        raw = r.json()
        logger.info(f"Raw usage response: {raw}")
        return raw

    def get_credits_used(self) -> int:
        data = self.get_usage_raw().get("data", [])
        if not data:
            raise StegAPIError("Usage response returned empty data")
        entry = data[0] if isinstance(data, list) else data
        for field in ["total", "credits_used", "used", "count", "value", "amount"]:
            if field in entry:
                logger.info(f"Credits used (field='{field}'): {entry[field]}")
                return int(entry[field])
        raise StegAPIError(f"Could not parse credits from: {entry}")

    def get_remaining_credits(self) -> int:
        used = self.get_credits_used()
        remaining = CREDIT_LIMIT - used
        logger.info(f"Used: {used} | Remaining: {remaining} | Limit: {CREDIT_LIMIT}")
        return remaining

    def _check_credits(self):
        remaining = self.get_remaining_credits()
        if remaining < CREDITS_PER_RUN:
            raise StegAPIError(
                f"Not enough credits. {remaining} remaining, {CREDITS_PER_RUN} needed "
                f"(1 encode + 13 decodes). Billing threshold: 100, safe limit: {CREDIT_LIMIT}."
            )
        logger.info(f"Credit check passed — {remaining} remaining, {remaining // CREDITS_PER_RUN} run(s) left")

    # ── INTERNAL ──────────────────────────────────────────────────────────

    def _upload_asset(self, image_bytes: bytes, filename: str, mime_type: str) -> str:
        """
        Upload image to Steg.AI. Returns asset_id.
        Step 1: request presigned URL
        Step 2: upload file to S3 via presigned URL
        """
        # Step 1 — get presigned URL
        payload = {
            "name": filename,
            "mime_type": mime_type,
            "file_size": len(image_bytes),
        }
        r = httpx.post(f"{BASE_URL}/upload", headers=self.headers, json=payload, timeout=30)
        if r.status_code != 200:
            raise StegAPIError(f"Upload presign failed [{r.status_code}]: {r.text}")

        data       = r.json()["data"][0]
        asset_id   = data["asset_id"]
        post_to    = data["post_to"]
        url        = post_to["url"]
        fields     = post_to["fields"]

        # Step 2 — upload to S3 (no auth header, goes direct to S3)
        files = {"file": (filename, image_bytes, mime_type)}
        r2 = httpx.post(url, data=fields, files=files, timeout=60)
        if r2.status_code not in (200, 204):
            raise StegAPIError(f"S3 upload failed [{r2.status_code}]: {r2.text}")

        logger.info(f"Uploaded asset: {asset_id}")
        return asset_id

    def _poll_status(self, request_id: str) -> dict:
        """
        Poll GET /status/{request_id} every POLL_INTERVAL seconds.
        Returns data[0] when status == completed.
        Raises StegAPIError on failure or timeout.
        """
        deadline = time.time() + POLL_TIMEOUT
        while time.time() < deadline:
            r = httpx.get(
                f"{BASE_URL}/status/{request_id}",
                headers=self.headers,
                timeout=15,
            )
            if r.status_code != 200:
                raise StegAPIError(f"Status check failed [{r.status_code}]: {r.text}")

            data   = r.json().get("data", [{}])[0]
            status = data.get("status")
            logger.info(f"Job {request_id} — status: {status}")

            if status == "completed":
                return data
            if status == "failed":
                raise StegAPIError(f"Steg.AI job failed: {data}")

            time.sleep(POLL_INTERVAL)

        raise StegAPIError(f"Timed out after {POLL_TIMEOUT}s waiting for job {request_id}")

    # ── PUBLIC ────────────────────────────────────────────────────────────

    def encode(self, image_bytes: bytes, filename: str = "image.png") -> tuple[bytes, dict]:
        """
        Forensic watermark an image.
        Returns (watermarked_image_bytes, payload_that_was_embedded).
        """
        self._check_credits()
        mime     = "image/png" if filename.lower().endswith(".png") else "image/jpeg"
        asset_id = self._upload_asset(image_bytes, filename, mime)

        payload_data = {
            "message":    "steg-robustness-tester",
            "location":   "robustness-test",
            "ip_address": "10.0.0.1",
        }

        encode_body = {
            "assets": [{
                "asset_id": asset_id,
                "forensic": [{"data": payload_data}],
            }]
        }

        r = httpx.post(f"{BASE_URL}/encode", headers=self.headers, json=encode_body, timeout=30)
        if r.status_code != 200:
            raise StegAPIError(f"Encode request failed [{r.status_code}]: {r.text}")

        request_id  = r.json()["request_id"]
        status_data = self._poll_status(request_id)

        watermarked_path = status_data["request_data"][0]["watermarked_path"]
        dl = httpx.get(watermarked_path, timeout=60)
        if dl.status_code != 200:
            raise StegAPIError(f"Failed to download watermarked image [{dl.status_code}]")

        return dl.content, payload_data

    def decode(self, image_bytes: bytes, filename: str = "attacked.png") -> dict:
        """
        Attempt to decode watermark from image.
        Returns: { "detected": bool, "data": dict|None, "error": str|None }
        Never raises — always returns a dict so the caller can continue.
        """
        self._check_credits()
        mime = "image/png" if filename.lower().endswith(".png") else "image/jpeg"

        try:
            asset_id = self._upload_asset(image_bytes, filename, mime)
        except StegAPIError as e:
            return {"detected": False, "data": None, "error": str(e)}

        decode_body = {"assets": [{"asset_id": asset_id}]}

        r = httpx.post(f"{BASE_URL}/decode", headers=self.headers, json=decode_body, timeout=30)
        if r.status_code != 200:
            return {"detected": False, "data": None, "error": f"Decode request failed [{r.status_code}]"}

        request_id = r.json()["request_id"]

        try:
            status_data = self._poll_status(request_id)
        except StegAPIError as e:
            return {"detected": False, "data": None, "error": str(e)}

        request_data = status_data.get("request_data", [])
        if not request_data:
            return {"detected": False, "data": None, "error": None}

        data_found = request_data[0].get("data_found")
        if data_found:
            return {"detected": True, "data": data_found.get("data"), "error": None}

        return {"detected": False, "data": None, "error": None}
