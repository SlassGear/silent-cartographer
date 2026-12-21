# Slassgear.com LoRA Registry Feed

This directory contains the static JSON catalog for **Krea Image Studio**'s built-in LoRA Store.

- **Default Remote Endpoint**: `https://slassgear.com/krea-studio/loras-registry.json`
- **File to Deploy**: [`loras-registry.json`](./loras-registry.json) (60 RTX 4070 SUPER real-GPU-verified `.safetensors` LoRAs across Krea 2, Z-Image-Turbo, and MOSS-Image)
- **Design Principle**: Krea Image Studio ships **zero** third-party community LoRAs pre-installed by default. Users browse this remote catalog (or paste any HuggingFace / ModelScope / direct `.safetensors` URL) and download only the LoRAs they want into `~/Models/shared/loras/` via China mirrors first (`modelscope.cn` → `hf-mirror.com`) with automatic fallback to `huggingface.co`.

## Deploying to `slassgear.com`

Serve `loras-registry.json` as static JSON at:

```text
https://slassgear.com/krea-studio/loras-registry.json
```

Recommended HTTP response headers:
- `Content-Type: application/json; charset=utf-8`
- `Cache-Control: public, max-age=300`
- `Access-Control-Allow-Origin: *`

Override the endpoint locally during testing with `KREA_STUDIO_LORA_REGISTRY_URL` or directly inside the Desktop **LoRA 商店** header bar.
