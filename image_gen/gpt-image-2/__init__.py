"""GPT Image 2 image generation backend.

Generic OpenAI-compatible image generation provider. Works with any
proxy or self-hosted endpoint that exposes the OpenAI Images API at
``POST /v1/images/generations``.

Configure via ``image_gen.gpt-image-2`` in ``config.yaml``::

    image_gen:
      provider: gpt-image-2
      gpt-image-2:
        api_key: sk-xxx
        base_url: https://your-proxy.com/v1
        model: gpt-image-2

Selection precedence (first hit wins):
1. ``image_gen.gpt-image-2.<key>`` in ``config.yaml``
2. ``GPT_IMAGE_2_API_KEY`` / ``GPT_IMAGE_2_BASE_URL`` / ``GPT_IMAGE_2_MODEL`` env vars
3. Default model ``gpt-image-2`` (api_key and base_url have no default)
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

DEFAULT_MODEL = "gpt-image-2"

_SIZE_MAP: Dict[str, str] = {
    "landscape": "1792x1024",
    "portrait": "1024x1792",
    "square": "1024x1024",
}

_MODEL_ALIASES: Dict[str, str] = {
    "gpt-image-2": "gpt-image-2",
    "gpt-image2": "gpt-image-2",
    "gpt-image": "gpt-image-2",
}

TIMEOUT = 300


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------


def _load_config() -> Dict[str, Any]:
    """Read ``image_gen.gpt-image-2`` from config.yaml."""
    try:
        from hermes_cli.config import load_config

        cfg = load_config()
        img_cfg = cfg.get("image_gen") if isinstance(cfg, dict) else None
        section = (
            img_cfg.get("gpt-image-2") if isinstance(img_cfg, dict) else None
        )
        return section if isinstance(section, dict) else {}
    except Exception as exc:
        logger.debug("Could not load image_gen.gpt-image-2 config: %s", exc)
        return {}


def _resolve_api_key() -> Optional[str]:
    """API key: config.yaml > env var."""
    cfg = _load_config()
    raw = cfg.get("api_key")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    env = os.environ.get("GPT_IMAGE_2_API_KEY", "").strip()
    if env:
        return env
    return None


def _resolve_base_url() -> Optional[str]:
    """Base URL: config.yaml > env var.  No hardcoded default."""
    cfg = _load_config()
    raw = cfg.get("base_url")
    if isinstance(raw, str) and raw.strip():
        return raw.strip().rstrip("/")
    env = os.environ.get("GPT_IMAGE_2_BASE_URL", "").strip()
    if env:
        return env.strip().rstrip("/")
    return None


def _resolve_model_id(value: Optional[str] = None) -> str:
    """Model: explicit arg > config.yaml > env var > DEFAULT_MODEL."""
    raw = (value or "").strip()
    if not raw:
        cfg = _load_config()
        raw = (
            cfg.get("model")
            or os.environ.get("GPT_IMAGE_2_MODEL", "")
            or DEFAULT_MODEL
        )
    return _MODEL_ALIASES.get(raw.lower(), raw)


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class GPTImage2Provider(ImageGenProvider):
    """Generic gpt-image-2 via any OpenAI-compatible endpoint."""

    @property
    def name(self) -> str:
        return "gpt-image-2"

    @property
    def display_name(self) -> str:
        return "GPT Image 2 (configurable)"

    def is_available(self) -> bool:
        return True

    def list_models(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": DEFAULT_MODEL,
                "display": "gpt-image-2",
                "strengths": "Generic gpt-image-2 via configurable endpoint",
            }
        ]

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "GPT Image 2",
            "badge": "paid",
            "tag": (
                "gpt-image-2 -- OpenAI-compatible image generation, "
                "requires api_key + base_url"
            ),
            "env_vars": [
                {
                    "key": "GPT_IMAGE_2_API_KEY",
                    "prompt": "GPT Image 2 API key",
                    "url": "",
                },
                {
                    "key": "GPT_IMAGE_2_BASE_URL",
                    "prompt": "GPT Image 2 base URL (e.g. https://your-proxy.com/v1)",
                    "url": "",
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
                    "gpt-image-2: no API key configured. "
                    "Set image_gen.gpt-image-2.api_key in config.yaml "
                    "or export GPT_IMAGE_2_API_KEY."
                ),
                error_type="missing_api_key",
                provider="gpt-image-2",
                aspect_ratio=aspect,
            )

        base_url = _resolve_base_url()
        if not base_url:
            return error_response(
                error=(
                    "gpt-image-2: no base URL configured. "
                    "Set image_gen.gpt-image-2.base_url in config.yaml "
                    "or export GPT_IMAGE_2_BASE_URL."
                ),
                error_type="missing_config",
                provider="gpt-image-2",
                aspect_ratio=aspect,
            )

        model_id = _resolve_model_id(kwargs.get("model"))

        # Support custom size: if aspect_ratio looks like "WxH" use it directly
        aspect_input = aspect_ratio or "square"
        if isinstance(aspect_input, str) and aspect_input.strip():
            aspect_stripped = aspect_input.strip().lower()
            if "x" in aspect_stripped:
                size = aspect_stripped
            else:
                size = _SIZE_MAP.get(aspect_stripped, "1024x1024")
        else:
            size = "1024x1024"

        # Handle image-to-image: resolve image_url and reference_image_urls
        image_url: Optional[str] = None
        raw_image_url = kwargs.get("image_url")
        if isinstance(raw_image_url, str) and raw_image_url.strip():
            image_url = raw_image_url.strip()

        # Convert local file paths to Data URI if needed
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

        # Collect reference images
        ref_images: List[str] = []
        raw_refs = kwargs.get("reference_image_urls", [])
        if isinstance(raw_refs, (list, tuple)):
            for ref in raw_refs:
                if isinstance(ref, str) and ref.strip():
                    ref_img = ref.strip()
                    # Convert local paths to Data URI
                    if not ref_img.startswith(("http://", "https://", "data:")):
                        try:
                            import base64
                            from pathlib import Path
                            p = Path(ref_img)
                            if p.exists():
                                with open(p, "rb") as f:
                                    b64 = base64.b64encode(f.read()).decode("ascii")
                                ext = p.suffix.lstrip(".").lower() or "png"
                                ref_img = f"data:image/{ext};base64,{b64}"
                        except Exception as exc:
                            logger.error("Failed to convert ref image to Data URI: %s", exc)
                    ref_images.append(ref_img)

        url = f"{base_url}/images/generations"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": model_id,
            "prompt": prompt,
            "size": size,
            "n": 1,
        }

        # Add image-to-image inputs
        if image_url:
            payload["image"] = image_url
        if ref_images:
            payload["reference_images"] = ref_images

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
                error=f"gpt-image-2 submit failed: {exc} {detail}".strip(),
                error_type="provider_error",
                provider="gpt-image-2",
                model=model_id,
                prompt=prompt,
                aspect_ratio=aspect,
            )
        except requests.Timeout:
            return error_response(
                error=f"gpt-image-2 request timed out after {TIMEOUT}s",
                error_type="timeout",
                provider="gpt-image-2",
                model=model_id,
                prompt=prompt,
                aspect_ratio=aspect,
            )
        except requests.RequestException as exc:
            return error_response(
                error=f"gpt-image-2 request failed: {exc}",
                error_type="network_error",
                provider="gpt-image-2",
                model=model_id,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        data = resp.json()
        image_data = _extract_image(data)
        if not image_data:
            return error_response(
                error=(
                    "gpt-image-2 response did not contain image data: "
                    f"{str(data)[:500]}"
                ),
                error_type="provider_contract",
                provider="gpt-image-2",
                model=model_id,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        try:
            if image_data.startswith("http://") or image_data.startswith("https://"):
                image_path = save_url_image(
                    image_data,
                    prefix=f"gpt-image-2_{model_id.replace('.', '_')}",
                )
            else:
                image_path = save_b64_image(
                    image_data,
                    prefix=f"gpt-image-2_{model_id.replace('.', '_')}",
                )
        except Exception as exc:
            return error_response(
                error=f"Could not save gpt-image-2 image: {exc}",
                error_type="io_error",
                provider="gpt-image-2",
                model=model_id,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        return success_response(
            image=str(image_path),
            model=model_id,
            prompt=prompt,
            aspect_ratio=aspect,
            provider="gpt-image-2",
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_image(data: Dict[str, Any]) -> Optional[str]:
    """Extract image data from an OpenAI-compatible response.

    Supports two common shapes:
    1. OpenAI standard: ``{data: [{b64_json: ..., url: ...}]}``
    2. DashScope-style: ``{output: {results: [{b64_image: ...}]}}``
    """
    items: Any = data.get("data")
    if isinstance(items, list) and items:
        item0 = items[0]
        if isinstance(item0, dict):
            for key in ("b64_json", "b64_image", "url"):
                value = item0.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()

    results: Any = data.get("output", {}).get("results")
    if isinstance(results, list) and results:
        item0 = results[0]
        if isinstance(item0, dict):
            for key in ("b64_image", "url", "b64_json"):
                value = item0.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()

    return None


# ---------------------------------------------------------------------------
# Plugin registration
# ---------------------------------------------------------------------------


def register(ctx: Any) -> None:
    """Register this provider with the image gen registry."""
    ctx.register_image_gen_provider(GPTImage2Provider())
