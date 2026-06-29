"""Agnes Image 2.1 Flash image generation backend.

Text-to-image and image-to-image generation via Sapiens AI's
``agnes-image-2.1-flash`` model.

Configure via ``image_gen.agnes-image-2-1-flash`` in ``config.yaml``::

    image_gen:
      provider: agnes-image-2-1-flash
      agnes-image-2-1-flash:
        api_key: sk-xxx
        base_url: https://apihub.agnes-ai.com

Selection precedence (first hit wins):
1. ``image_gen.agnes-image-2-1-flash.<key>`` in ``config.yaml``
2. ``AGNES_IMAGE_API_KEY`` / ``AGNES_IMAGE_BASE_URL`` env vars
3. Default base_url ``https://apihub.agnes-ai.com``
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

import requests

from agent.image_gen_provider import (
    DEFAULT_ASPECT_RATIO,
    ImageGenProvider,
    error_response,
    resolve_aspect_ratio,
    save_b64_image,
    save_url_image,
    success_response,
)

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "agnes-image-2.1-flash"
_DEFAULT_BASE_URL = "https://apihub.agnes-ai.com"
TIMEOUT = 300

_SIZE_MAP: Dict[str, str] = {
    "landscape": "1280x720",
    "portrait": "720x1280",
    "square": "1024x1024",
}


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------


def _normalise_key(key: str) -> str:
    """Normalise hyphens to underscores for YAML config key lookup.

    ``agnes-image-2-1-flash`` becomes ``agnes_image_2_1_flash`` so it
    works as a Python-safe config key.
    """
    return key.replace("-", "_")


_CONFIG_KEY = _normalise_key("agnes-image-2-1-flash")


def _load_config() -> Dict[str, Any]:
    """Read ``image_gen.agnes-image-2-1-flash`` from config.yaml."""
    try:
        from hermes_cli.config import load_config

        cfg = load_config()
        img_cfg = cfg.get("image_gen") if isinstance(cfg, dict) else None
        # Try both hyphenated and underscored keys for resilience
        section = None
        if isinstance(img_cfg, dict):
            section = img_cfg.get("agnes-image-2-1-flash") or img_cfg.get(_CONFIG_KEY)
        return section if isinstance(section, dict) else {}
    except Exception as exc:
        logger.debug("Could not load image_gen.agnes-image-2-1-flash config: %s", exc)
        return {}


def _resolve_api_key() -> Optional[str]:
    """API key: config.yaml > env var."""
    cfg = _load_config()
    raw = cfg.get("api_key")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    env = os.environ.get("AGNES_IMAGE_API_KEY", "").strip()
    if env:
        return env
    return None


def _resolve_base_url() -> str:
    """Base URL: config.yaml > env var > default."""
    cfg = _load_config()
    raw = cfg.get("base_url")
    if isinstance(raw, str) and raw.strip():
        return raw.strip().rstrip("/")
    env = os.environ.get("AGNES_IMAGE_BASE_URL", "").strip()
    if env:
        return env.strip().rstrip("/")
    return _DEFAULT_BASE_URL


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class AgnesImage21FlashProvider(ImageGenProvider):
    """Agnes Image 2.1 Flash backend."""

    @property
    def name(self) -> str:
        return "agnes-image-2-1-flash"

    @property
    def display_name(self) -> str:
        return "Agnes Image 2.1 Flash"

    def is_available(self) -> bool:
        return True

    def list_models(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": DEFAULT_MODEL,
                "display": "Agnes Image 2.1 Flash",
                "strengths": "Text-to-image + image-to-image, high-info-density, Sapiens AI",
            }
        ]

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "Agnes Image 2.1 Flash",
            "badge": "paid",
            "tag": (
                "agnes-image-2.1-flash — text-to-image + image-to-image, "
                "Sapiens AI"
            ),
            "env_vars": [
                {
                    "key": "AGNES_IMAGE_API_KEY",
                    "prompt": "Agnes Image API key",
                    "url": "https://agnes-ai.com/",
                },
            ],
        }

    def generate(
        self,
        prompt: str,
        aspect_ratio: str = DEFAULT_ASPECT_RATIO,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        aspect = resolve_aspect_ratio(aspect_ratio)

        api_key = _resolve_api_key()
        if not api_key:
            return error_response(
                error=(
                    "agnes-image-2-1-flash: no API key. "
                    "Set image_gen.agnes-image-2-1-flash.api_key in config.yaml "
                    "or export AGNES_IMAGE_API_KEY."
                ),
                error_type="missing_api_key",
                provider="agnes-image-2-1-flash",
                aspect_ratio=aspect,
            )

        base_url = _resolve_base_url()
        model_id = DEFAULT_MODEL

        # Support custom size: if aspect_ratio looks like "WxH" use it directly,
        # otherwise fall back to the preset map.
        aspect_input = aspect_ratio or "square"
        if isinstance(aspect_input, str) and aspect_input.strip():
            aspect_stripped = aspect_input.strip().lower()
            if "x" in aspect_stripped:
                # Custom resolution like "1280x720"
                size = aspect_stripped
            else:
                size = _SIZE_MAP.get(aspect_stripped, "1024x1024")
        else:
            size = "1024x1024"

        # Resolve image_url for image-to-image mode
        image_url: Optional[str] = None
        raw_image_url = kwargs.get("image_url")
        if isinstance(raw_image_url, str) and raw_image_url.strip():
            image_url = raw_image_url.strip()

        # Convert local file path to Data URI if needed
        if image_url and not image_url.startswith(("http://", "https://", "data:")):
            try:
                import base64
                from pathlib import Path

                p = Path(image_url)
                if p.exists():
                    with open(p, "rb") as f:
                        b64 = base64.b64encode(f.read()).decode("ascii")
                    ext = p.suffix.lstrip(".").lower() or "png"
                    image_url = f"data:image/{ext};base64,{b64}"
                    logger.info("Converted local image to Data URI (len=%d)", len(b64))
                else:
                    logger.error("image_url file not found: %s", image_url)
            except Exception as exc:
                logger.error("Failed to convert local image to Data URI: %s", exc)
        else:
            logger.info("image_url is already URL or Data URI: %s", image_url[:80] if image_url else "(none)")

        url = f"{base_url}/v1/images/generations"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        payload: Dict[str, Any] = {
            "model": model_id,
            "prompt": prompt,
            "size": size,
        }

        if image_url:
            # Image-to-image: put image in extra_body.image array
            # Do NOT use return_base64 at top level (text-to-image only)
            payload["extra_body"] = {
                "image": [image_url],
                "response_format": "url",
            }
        else:
            # Text-to-image: return URL, download locally
            payload["extra_body"] = {"response_format": "url"}

        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT)
            resp.raise_for_status()
        except requests.HTTPError as exc:
            detail = ""
            if exc.response is not None:
                try:
                    detail = exc.response.text[:800]
                except Exception:
                    pass
            return error_response(
                error=f"agnes-image-2-1-flash submit failed: {exc} {detail}".strip(),
                error_type="provider_error",
                provider="agnes-image-2-1-flash",
                model=model_id,
                prompt=prompt,
                aspect_ratio=aspect,
            )
        except requests.Timeout:
            return error_response(
                error=f"agnes-image-2-1-flash request timed out after {TIMEOUT}s",
                error_type="timeout",
                provider="agnes-image-2-1-flash",
                model=model_id,
                prompt=prompt,
                aspect_ratio=aspect,
            )
        except requests.RequestException as exc:
            return error_response(
                error=f"agnes-image-2-1-flash request failed: {exc}",
                error_type="network_error",
                provider="agnes-image-2-1-flash",
                model=model_id,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        data = resp.json()
        image_data = _extract_image(data)
        if not image_data:
            return error_response(
                error=(
                    "agnes-image-2-1-flash response did not contain image data: "
                    f"{str(data)[:500]}"
                ),
                error_type="provider_contract",
                provider="agnes-image-2-1-flash",
                model=model_id,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        try:
            if image_data.startswith("http://") or image_data.startswith("https://"):
                image_path = save_url_image(
                    image_data,
                    prefix=f"agnes-image-2-1-flash",
                )
            else:
                image_path = save_b64_image(
                    image_data,
                    prefix=f"agnes-image-2-1-flash",
                )
        except Exception as exc:
            return error_response(
                error=f"Could not save agnes-image-2-1-flash image: {exc}",
                error_type="io_error",
                provider="agnes-image-2-1-flash",
                model=model_id,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        return success_response(
            image=str(image_path),
            model=model_id,
            prompt=prompt,
            aspect_ratio=aspect,
            provider="agnes-image-2-1-flash",
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_image(data: Dict[str, Any]) -> Optional[str]:
    """Extract image data from Agnes response.

    Agnes returns OpenAI-compatible shape: ``{data: [{url: ..., b64_json: ...}]}``
    """
    items: Any = data.get("data")
    if isinstance(items, list) and items:
        item0 = items[0]
        if isinstance(item0, dict):
            # Prefer url (always set by our request); fall back to b64_json
            for key in ("url", "b64_json", "b64_image"):
                value = item0.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return None


# ---------------------------------------------------------------------------
# Plugin registration
# ---------------------------------------------------------------------------


def register(ctx: Any) -> None:
    """Register this provider with the image gen registry."""
    ctx.register_image_gen_provider(AgnesImage21FlashProvider())
