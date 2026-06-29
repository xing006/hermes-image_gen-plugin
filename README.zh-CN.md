# Hermes Image Gen 插件集

[![English](https://img.shields.io/badge/README-English-blue)](README.md)

[Hermes Agent](https://hermes-agent.nousresearch.com/) 的图片生成 provider 插件集合。

## 插件列表

| 插件 | 说明 |
|------|------|
| **gpt-image-2** | 通用 OpenAI 兼容图片生成。适配任意支持 `POST /v1/images/generations` 的代理站（如 lmuai、one-api 等）。支持文生图和图生图。 |
| **agnes-image-2-1-flash** | Sapiens AI 出品的 Agnes Image 2.1 Flash 模型，通过 `apihub.agnes-ai.com` 调用。支持文生图和图生图。 |

## 特性

- **可配置 API 地址** — base_url 通过 config.yaml 或环境变量设定，无需改代码
- **自定义分辨率** — 传任意尺寸如 `1280x720` 或 `1920x1080`（DashScope 用 `*` 分隔）
- **图生图** — 本地文件路径自动转 Data URI Base64
- **配置优先级** — config.yaml > 环境变量 > 默认值
- **Hermes tools 集成** — `hermes tools` → Image Generation 自动发现和配置每个插件

## 安装

插件按 profile 安装。每个插件放在：

```
~/.hermes/profiles/<profile>/plugins/image_gen/<plugin-name>/
```

### 快速安装

```bash
# 复制需要的插件
cp -r image_gen/gpt-image-2 ~/.hermes/profiles/developer/plugins/image_gen/

# 启用
hermes plugins enable image_gen/gpt-image-2

# 配置（或直接编辑 config.yaml）
hermes tools
```

### 配置

编辑 profile 目录下的 `config.yaml`：

```yaml
image_gen:
  provider: gpt-image-2            # 或: agnes-image-2-1-flash
  gpt-image-2:
    api_key: sk-xxx
    base_url: https://your-proxy.com/v1
    model: gpt-image-2
```

或用 `hermes tools` 设置的环境变量：

| 插件 | 环境变量 | 说明 |
|------|----------|------|
| gpt-image-2 | `GPT_IMAGE_2_API_KEY` | API 密钥 |
| gpt-image-2 | `GPT_IMAGE_2_BASE_URL` | 接口地址（如 `https://your-proxy.com/v1`） |
| agnes-image-2-1-flash | `AGNES_IMAGE_API_KEY` | API 密钥 |
| agnes-image-2-1-flash | `AGNES_IMAGE_BASE_URL` | 接口地址（默认: `https://apihub.agnes-ai.com`） |

## 使用方法

### 文生图

```python
# Agent 工具调用
image_generate(prompt="一只猫坐在椅子上", aspect_ratio="landscape")
```

### 图生图

```python
image_generate(
    prompt="改成赛博朋克风格",
    image_url="/path/to/source.png",
    aspect_ratio="1920x1080"
)
```

### 自定义分辨率

传后端支持的任意分辨率字符串：

```python
image_generate(
    prompt="城市天际线",
    aspect_ratio="1280x720"      # gpt-image-2 / agnes-image-2-1-flash
    # aspect_ratio="1280*720"    # dashscope（用 * 分隔）
)
```

## 插件开发规范

每个插件需提供：

1. **plugin.yaml** — 元数据（`name`, `version`, `kind: backend`）
2. **\_\_init\_\_.py** — `register(ctx)` 函数，调用 `ctx.register_image_gen_provider()`

provider 类继承 `ImageGenProvider`，需实现：

- `name` / `display_name` 属性
- `generate(prompt, aspect_ratio, **kwargs)` → `Dict[str, Any]`
- `is_available()` → `bool`
- `get_setup_schema()` → `Dict[str, Any]`
- `list_models()` → `List[Dict[str, Any]]`（可选）

## 许可证

MIT
