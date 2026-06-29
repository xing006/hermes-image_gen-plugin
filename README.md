# Hermes Image Gen Plugins

[![中文](https://img.shields.io/badge/README-%E4%B8%AD%E6%96%87-blue)](README.zh-CN.md)

A collection of image generation provider plugins for [Hermes Agent](https://hermes-agent.nousresearch.com/).

## Plugins

| Plugin | Description |
|--------|-------------|
| **gpt-image-2** | Generic OpenAI-compatible image generation. Works with any proxy/self-hosted endpoint that exposes the `POST /v1/images/generations` API (e.g. lmuai, one-api, etc.). Supports text-to-image and image-to-image. |
| **agnes-image-2-1-flash** | Sapiens AI's Agnes Image 2.1 Flash model via `apihub.agnes-ai.com`. Supports text-to-image and image-to-image. |

## Features

- **Configurable API endpoint** — base URL is set via config.yaml or env var, no code changes needed
- **Custom aspect ratio** — pass arbitrary resolution like `1280x720` or `1920x1080` (or `1280*720` for DashScope)
- **Image-to-image** — local file paths are auto-converted to Data URI Base64
- **Env/Config fallback** — config.yaml > environment variable > default
- **Hermes tools integration** — `hermes tools` → Image Generation  detects and configures each plugin

## Installation

Plugins are installed per-profile. Each plugin goes into:

```
~/.hermes/profiles/<profile>/plugins/image_gen/<plugin-name>/
```

### Quick install

```bash
# Copy the plugin you need
cp -r image_gen/gpt-image-2 ~/.hermes/profiles/developer/plugins/image_gen/

# Enable it
hermes plugins enable image_gen/gpt-image-2

# Configure (or edit config.yaml directly)
hermes tools
```

### Configuration

Edit `config.yaml` in your profile directory:

```yaml
image_gen:
  provider: gpt-image-2            # or: agnes-image-2-1-flash
  gpt-image-2:
    api_key: sk-xxx
    base_url: https://your-proxy.com/v1
    model: gpt-image-2
```

Or use environment variables that `hermes tools` sets:

| Plugin | Env Var | Description |
|--------|---------|-------------|
| gpt-image-2 | `GPT_IMAGE_2_API_KEY` | API key |
| gpt-image-2 | `GPT_IMAGE_2_BASE_URL` | Base URL (e.g. `https://your-proxy.com/v1`) |
| agnes-image-2-1-flash | `AGNES_IMAGE_API_KEY` | API key |
| agnes-image-2-1-flash | `AGNES_IMAGE_BASE_URL` | Base URL (default: `https://apihub.agnes-ai.com`) |

## Usage

### Text-to-image

```python
# Agent tool call
image_generate(prompt="A cat on a chair", aspect_ratio="landscape")
```

### Image-to-image

```python
image_generate(
    prompt="Transform into cyberpunk style",
    image_url="/path/to/source.png",
    aspect_ratio="1920x1080"
)
```

### Custom resolution

Pass any resolution string supported by the backend:

```python
image_generate(
    prompt="A cityscape",
    aspect_ratio="1280x720"      # gpt-image-2 / agnes-image-2-1-flash
    # aspect_ratio="1280*720"    # dashscope (uses * separator)
)
```

## Plugin Development

See [Hermes Plugin Development Guide](https://hermes-agent.nousresearch.com/docs/guides/plugin-development) for the full reference.

Each plugin must provide:

1. **plugin.yaml** — metadata (`name`, `version`, `kind: backend`)
2. **\_\_init\_\_.py** — a `register(ctx)` function that calls `ctx.register_image_gen_provider()`

The provider class inherits from `ImageGenProvider` and implements:

- `name` / `display_name` properties
- `generate(prompt, aspect_ratio, **kwargs)` → `Dict[str, Any]`
- `is_available()` → `bool`
- `get_setup_schema()` → `Dict[str, Any]`
- `list_models()` → `List[Dict[str, Any]]` (optional)

## License

MIT
