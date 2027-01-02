# SG-05 安静制图机（The Silent Cartographer）V2.1 — 生产运维与排障手册（RUNBOOK）

> **适用版本**：`v0.4.0`（V2.1 Release） · **代码基线**：`src/silent_cartographer/` · **硬件基准**：RTX 4070 SUPER（12 GB VRAM）+ 30 GB RAM
> **受众**：一线运维工程师、发版负责人、独立游戏工作室技术美术（TA）与本地/内网多机部署管理员。
> **文档约定**：所有 CLI 命令均基于 `silent-cartographer`（源码检出环境可等价替换为 `PYTHONPATH=src python3 -m silent_cartographer`）；全局可选参数 `--data-dir`、`--models-dir`、`--comfy-url`、`--backend {auto,comfyui,fixture}` 须置于子命令之前。

---

## 目录

1. [环境要求、安装与冷启动校验](#1-环境要求安装与冷启动校验)
2. [12 GB VRAM OOM 诊断决策树与显存治理](#2-12-gb-vram-oom-诊断决策树与显存治理)
3. [GPU 画风逆向运维与 0 MB 残留显存排障](#3-gpu-画风逆向运维与-0-mb-残留显存排障)
4. [国内网络加速、离线分发包与 Civitai Token 安全运维](#4-国内网络加速离线分发包与-civitai-token-安全运维)
5. [远程 ComfyUI 工作站路由与多机协同](#5-远程-comfyui-工作站路由与多机协同)
6. [LoRA 资产库策展与真像素/去水印入库 SOP](#6-lora-资产库策展与真像素去水印入库-sop)
7. [超高标准 7 域 QA 门禁与低分自动修复闭环](#7-超高标准-7-域-qa-门禁与低分自动修复闭环)
8. [SlassGear 全家桶跨工具交接与数据目录安全迁移](#8-slassgear-全家桶跨工具交接与数据目录安全迁移)
9. [Windows / Linux 发版检查清单（Release Checklist）](#9-windows--linux-发版检查清单release-checklist)

---

## 1. 环境要求、安装与冷启动校验

### 1.1 硬件与系统基准

| 维度 | 最低可用配置（CPU/Fixture 或轻量单引擎） | **生产推荐基准（V2.1 验证基线）** | 高阶多机/工作站配置 |
| :--- | :--- | :--- | :--- |
| **GPU / VRAM** | 无 GPU（仅 `--backend fixture` / CI）或 8 GB NVIDIA GPU（仅 Anima / 单阶） | **NVIDIA RTX 4070 SUPER（12 GB VRAM，Ada SM89）** | RTX 4090 / 5090（24–32 GB VRAM） |
| **系统内存（RAM）** | 16 GB | **30–32 GB**（保障跨模型换出与双阶零 swap 抖动） | 64 GB+（支持本地 Krea 2 12B LoRA 训练） |
| **NVIDIA 驱动 / CUDA** | CUDA 12.6+ 驱动 | **支持 CUDA 13.0 的最新驱动**（匹配 `comfy-runtime-cu130`） | 同左 |
| **操作系统** | Linux x64 / Windows 10/11 x64 | **Linux x64（Ubuntu/Fedora）** 或 **Windows 11 x64** | Linux x64 无头 GPU 节点 |
| **Python / Node** | Python `>=3.12,<3.14`（源码模式） | Python `3.12` + Node `22+`（桌面端构建） | Python `3.12`（CLI/HTTP 服务） |
| **磁盘空间（NVMe SSD）** | 15 GB（仅 Runtime + Anima） | **>= 65 GB**（常用四引擎推荐组合） | **>= 110 GB**（全 11 组权重 + 项目缓存） |

### 1.2 Linux & Windows 安装与 `kakunouko` 权重拉取

#### Linux（源码开发 / 服务器部署）

```bash
# 1. 创建虚拟环境并安装核心包（含 libkakunouko）
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .

# 2. 拉取 kakunouko 二进制到 desktop/kit/kakunouko（应用与测试均依赖它）
python3 desktop/package.py kit

# 3. 安装 ComfyUI 双包运行时（comfy-runtime-cu130 + silent-cartographer-comfy）
silent-cartographer runtime install --json

# 4. 按需下载核心引擎权重（所有文件均由 kakunouko 强制 SHA-256 校验）
silent-cartographer models download --group core-krea2
silent-cartographer models download --group core-moss
silent-cartographer models download --group core-anima
silent-cartographer models download --group pack-style-reverse
```

#### Windows（PowerShell，开发者或工作室安装包部署）

```powershell
# 方式 A：直接运行发布安装包 Silent-Cartographer-0.4.0-win-x64.exe（内置 Python + kakunouko）
# 方式 B：源码部署
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
python desktop/package.py kit

# 安装运行时与核心权重（可先用 --dry-run 预览下载清单与本地就绪态）
silent-cartographer models download --group core-krea2 --dry-run --json
silent-cartographer runtime install
silent-cartographer models download --group core-krea2
silent-cartographer models download --group core-moss
silent-cartographer models download --group core-anima
```

> **提示**：默认模型共享根目录由 `kakunouko` 跨 SlassGear 全家桶统一托管；如需指定独立高速盘存放新下载权重，可执行 `silent-cartographer --models-dir /mnt/nvme/sg-models models inspect --json` 或 `silent-cartographer kakunouko locations set models /mnt/nvme/sg-models`。

### 1.3 四引擎精简矩阵与磁盘空间预算表（明确不含 FLUX.2）

> **架构裁决**：SG-05 V2.1 **明确排除 FLUX.2 全系**（Dev 32B 在 12 GB 卡上严重触发 swap 不可日常用；Klein 4B 审美降级且被 Krea 2 / Z-Image / MOSS 全面覆盖；Klein 9B/9Bkv 为非商用许可）。所有生产管线严格收敛在以下 **4 引擎 + 6 可选包 + 1 运行时（共 11 个 `components.json` Feature Group）**：

| Feature Group (`--group`) | 核心引擎 / 功能定位 | 组件清单（`data/components.json` 精确落盘路径） | 磁盘体积（Linux / Win） | 商业授权摘要 | 推荐装机档 |
| :--- | :--- | :--- | :---: | :--- | :---: |
| `runtime` | ComfyUI 双包只读运行时 | `comfy-runtime-cu130` (4.06 / 2.91 GB) + `silent-cartographer-comfy` (0.11 / 0.10 GB) | **4.17 GB** / 3.01 GB | GPL-3.0 / Apache-2.0 / MIT | **必装** |
| `core-krea2` | **引擎 1 · Krea 2 Turbo**（主视觉/概念/S-Ref/像素/4K） | `krea2_turbo_int8_convrot` (13.49 GB)、`qwen3vl_4b_fp8_scaled` (5.24 GB)、`qwen_image_vae` (0.25 GB)、`krea2_style_reference` (0.46 GB) | **19.45 GB** | Krea 2 Community（年营收 < $1M 免费商用） | **必装** |
| `core-moss` | **引擎 2 · MOSS-Image SFT**（中文长句/UI/商用改图/8步） | `moss_image_sft_int8_convrot` (5.41 GB)、`qwen3.5_9b_w4a8_gptq` (7.34 GB)、`flux2-vae` (0.34 GB)、Edit/Depth/8-Step DMD LoRA (1.80 GB) | **14.89 GB** | **Apache-2.0**（全商用安全） | **必装** |
| `core-zimage` | **引擎 3 · Z-Image Base/Turbo**（东亚写实/去塑料感/姿态） | `z_image_int8_convrot` (6.20 GB)、`z_image_turbo_int8_convrot` (6.20 GB)、`qwen_3_4b` (8.05 GB)、`ae.safetensors` (0.34 GB)、8-Step LoRA (0.57 GB)、ControlNet Union 2.1 (6.71 GB) | **28.06 GB** | **Apache-2.0**（全商用安全） | 推荐 |
| `core-anima` | **引擎 4 · Anima 2D 二次元**（全精度 BF16 + Turbo v0.2） | `anima-aesthetic-v1.1` (4.18 GB)、`qwen_3_06b_base` (1.19 GB)、`anima-turbo-lora-v0.2` (0.15 GB)；**VAE 复用 `qwen_image_vae`（0 MB）** | **5.52 GB** | CircleStone NC v1.2（**生成图可商用**，权重非商用） | 推荐 |
| `pack-anima-lllite` | Anima LLLite 轻量可控四件套 | `lineart` (8 MB)、`depth` (8 MB)、`pose` (23 MB)、`inpainting-v2` (69 MB) | **0.11 GB** | 同 `core-anima` | 按需 |
| `pack-style-reverse` | GPU 画风逆向引擎包 | `Qwen3VL-4B-Instruct-Q4_K_M.gguf` (2.50 GB)、`mmproj-Qwen3VL-4B-Instruct-F16.gguf` (0.84 GB)、`wd-eva02-large-tagger-v3.onnx` (1.26 GB) | **4.59 GB** | **Apache-2.0** | 推荐 |
| `pack-pixel-art` | Krea 2 真像素 32/64/128 LoRA | `k2-pixel32` / `k2-pixel64` / `k2-pixel128`（各 74 MB） | **0.22 GB** | **MIT** | 推荐 |
| `pack-krea2-edit` | Krea 2 身份/通用编辑 V2 + 局部重绘 | `krea2_identity_edit_v2_r64` (457 MB)、`krea2_general_edit_v2_r64` (457 MB)、`krea2_inpaint_edit_v2_17500` (457 MB) | **1.37 GB** | Identity/General **非商用**；Inpaint 为 Community | 按需 |
| `pack-sr-upscalers` | 4K/6K 超分与 ToonOut 抠图 | `RealESRGAN_x4plus.pth` (67 MB)、`toonout.pth` (885 MB) | **0.95 GB** | BSD-3-Clause / MIT | 推荐 |
| `pack-nsfw-uncensored` | Opt-In NSFW 解锁组（默认关闭） | `qwen3-vl-4b-heretic_fp8_e4m3fn` (4.83 GB)、`MOSS-Image-NSFW-Uncensored-LoRA` (74 MB) | **4.91 GB** | **Apache-2.0** | 仅显式勾选 |
| **合计（全量 11 组）** | — | 共 37 项资产（单平台） | **84.25 GB** / 83.09 GB | — | 预留 `>= 110 GB` |

### 1.4 Anima 复用 `qwen_image_vae.safetensors` 验证 SOP（零重复下载）

`core-anima` 组内**不包含**独立 VAE 组件（仅含 `anima_aesthetic_v11`、`qwen_3_06b_base`、`anima_turbo_lora_v02`），图谱编译器 `graphs.py` 在 `anima_t2i` / `anima_pose` / `anima_inpaint` 中直接通过 `VAELoader(vae_name="qwen_image_vae.safetensors")` 复用 `core-krea2` 的 VAE。

```bash
# Step 1：确认 components.json 中 core-anima 不含重复 VAE 登记
silent-cartographer kakunouko status core-anima --json

# Step 2：通过 kakunouko 定位共享的 qwen_image_vae.safetensors 物理路径
VAE_PATH="$(silent-cartographer kakunouko path qwen_image_vae)"
echo "VAE Path: ${VAE_PATH}"

# Step 3：核对 SHA-256 必须以 a70580f0 开头（完整值见下）
sha256sum "${VAE_PATH}"
# 期望输出：
# a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f  .../vae/qwen_image_vae.safetensors

# Step 4：确认共享模型目录下仅存在一份 qwen_image_vae.safetensors（零冗余副本）
silent-cartographer models inspect --json | python3 -c '
import json, sys
d = json.load(sys.stdin)
hits = [
    (g["id"], m["id"], m["state"], m.get("path"))
    for g in d["groups"] for m in g["models"]
    if "qwen_image_vae" in m["filename"]
]
print(json.dumps(hits, indent=2, ensure_ascii=False))
assert len(hits) == 1 and hits[0][0] == "core-krea2", f"Unexpected VAE duplication: {hits}"
print("PASS: Anima zero-duplicate VAE invariant verified.")
'
```

> **Windows 校验哈希替代命令**：`Get-FileHash -Algorithm SHA256 "$VAE_PATH"`，确认 `Hash` 前缀为 `A70580F0213E6796...`。

### 1.5 `doctor --json` 冷启动健康检查关键指标解读

执行 `silent-cartographer doctor --json` 获取全栈诊断快照，重点核对下表字段：

| JSON 字段路径 | 正常期望值（12 GB 生产环境） | 异常信号与优先排查方向 |
| :--- | :--- | :--- |
| `hardware.gpu_name` / `vram_mib` | `NVIDIA GeForce RTX 4070 SUPER` / `12282` | `gpu_name == "None"` 或 `vram_mib == 0`：检查 NVIDIA 驱动与 `nvidia-smi` PATH |
| `hardware.recommended_profile` | `"rtx4070s-12gb"`（10000–16500 MiB） | 显示 `"low-vram"` 时禁止无 Tiled VAE 高分渲染 |
| `backend_effective` | `"comfyui"` | 若意外降级为 `"fixture"`，检查 `comfy_alive` 及 `models.runtime` 是否全部为 `"ready"` |
| `comfy_alive` / `comfy_url` | `true`（外接/远端常驻）或 `false`（托管运行时按需冷启） | 若 `models.runtime` 存在 `"missing"`，运行 `silent-cartographer runtime install` |
| `extra_model_paths` | `<data_dir>/runtime/extra_model_paths.yaml` 存在 | 确认内容包含所有挂载盘的 `diffusion_models / loras / text_encoders / vae / model_patches` |
| `style_count` / `lora_count` | `style_count == 397`；`lora_count >= 0` | `style_count != 397` 表示数据损坏，立即执行 `qa-gate check-static` |
| `models.groups[*].ready` | 已装组为 `true`；所有文件 `state ∈ {"ready", "unverified"}` | 出现 `"offline"` 说明外接磁盘未挂载；出现 `"damaged"` 立即执行 `kakunouko repair` |

---

## 2. 12 GB VRAM OOM 诊断决策树与显存治理

### 2.1 12 GB VRAM OOM 排障决策树

```mermaid
flowchart TD
    A["触发 CUDA OutOfMemoryError 或生成卡死/狂吃 Swap"] --> B{"先跑 nvidia-smi 查看占卡进程"}
    B -->|"残留 llama-server / llama-mtmd-cli"| C["画风逆向子进程未释放<br/>执行 release_reverse_vram / kill 孤儿进程<br/>或改用 --vlm-profile cpu_only"]
    B -->|"浏览器/其他 AI 进程占卡 > 1.5 GB"| D["关闭冗余 GPU 占用进程<br/>确保可用显存 >= 10.5 GB"]
    B -->|"仅 ComfyUI 占卡"| E{"发生在哪一阶段?"}
    E -->|"双阶管线 Stage 1 切模型时 OOM<br/>(moss+krea2 / zimage+krea2 / krea2+zimage)"| F["核查跨阶段 POST /free 屏障<br/>检查 comfy_runtime.py execute_compiled<br/>并手动执行 POST /free 释放缓存"]
    E -->|"VAE Encode / Decode 阶段 OOM<br/>或 4K/6K 超分阶段 OOM"| G{"输出分辨率是否 >= 4 MP?"}
    G -->|"是 (>= 4,000,000 px)"| H["核查编译图是否启用<br/>VAEEncodeTiled / VAEDecodeTiled (512/64)<br/>或改用 usdu_4k 低显存瓦片超分"]
    G -->|"否 (< 4 MP)"| I["检查是否误加载未量化 FP16/BF16 巨模<br/>或自定义权重而非官方 INT8 ConvRot"]
    E -->|"Anima 管线崩溃 / 维度报错 / 花屏"| J["核查 Anima 约束:<br/>1. 宽高 [512, 1536] 且 16px 对齐<br/>2. CLIPLoader type='stable_diffusion'<br/>3. 采样器 er_sde(CFG<=5.0) 或 Turbo euler(CFG<=1.5)"]
    E -->|"采样中期持续 OOM"| K["检查自定义 ComfyUI 启动参数<br/>可追加 SILENT_CARTOGRAPHER_COMFY_ARGS='--lowvram'<br/>或通过 runtime set-remote 路由至大显存工作站"]
```

### 2.2 四大 12 GB 显存安全不变量核查

SG-05 V2.1 在编译层（`graphs.py`）与执行层（`comfy_runtime.py`）硬编码了 **4 条不可妥协的显存不变量**，运维排查或新增管线时必须逐条验真：

| # | 显存安全不变量 | 代码权威实现位置 | 核查命令 / 验证标准 |
| :-: | :--- | :--- | :--- |
| **1** | **跨阶段 `/free` 显存屏障** | `comfy_runtime.py` `ComfyUIClient.execute_compiled()`（`idx > 0` 时强制调用 `free_vram(unload_models=True, free_memory=True)`，发送 `POST /free`） | `silent-cartographer compile --mode concept --pipeline moss+krea2 --prompt "test" --json` 确认 `vram_flush_barriers == 1` |
| **2** | **跨 VAE 像素空间 `__STAGE_0_OUTPUT__` 交接** | `graphs.py`（`moss` 用 `flux2-vae.safetensors`、`zimage` 用 `ae.safetensors`、`krea2/anima` 用 `qwen_image_vae.safetensors`，严禁跨 VAE 传递 Latent）；`comfy_runtime.py` 动态把 `__STAGE_0_OUTPUT__` 替换为 Stage 0 下载并重新上传的 PNG | 检查 `compiled_graph.json` 中 Stage 1 的 `LoadImage.inputs.image == "__STAGE_0_OUTPUT__"` 且 `cross_vae_handoff == true` |
| **3** | **`>= 4 MP` 自动 Tiled VAE（`512 / 64`）** | `graphs.py` `GraphBuilder.vae_encode/vae_decode`：`width * height >= 4_000_000` 自动切换 `VAEEncodeTiled` / `VAEDecodeTiled`（`tile_size=512, overlap=64, temporal_size=64, temporal_overlap=8`） | 对 `upscale` 或 `2048×2048+` 配方执行 `compile --json`，核对节点 `class_type` 为 `VAEDecodeTiled` |
| **4** | **Anima `[512, 1536]` 16px 对齐** | `graphs.py` `_anima_dimensions(w, h)` 强钳制至 `[512, 1536]` 且对齐 16 的倍数；`qa_linter.py` 拦截非 16px 倍数并下发 `align_dims_16` 修复 | `silent-cartographer compile --mode concept --pipeline anima --width 1000 --height 1005 --prompt "1girl" --json` 确认输出尺寸收敛为 `992×1008` |

### 2.3 常见 OOM 场景与快速恢复命令

| 故障现象 | 根因 | 快速恢复命令 |
| :--- | :--- | :--- |
| 双阶切模型时报错 `CUDA out of memory` | 外部自启 ComfyUI 驻留了其他工作流模型未释放，或 `--highvram` 锁死了显存 | `curl -sS -X POST http://127.0.0.1:8188/free -H 'Content-Type: application/json' -d '{"unload_models":true,"free_memory":true}'` |
| 取消任务后 ComfyUI 仍在跑残留队列占卡 | 前端断连未发送中断信号 | `curl -sS -X POST http://127.0.0.1:8188/interrupt -d '{}'` 且 `curl -sS -X POST http://127.0.0.1:8188/queue -H 'Content-Type: application/json' -d '{"clear":true}'` |
| 12 GB 卡运行超长上下文或叠加多枚 ControlNet 偶发 OOM | 托管 ComfyUI 默认正常显存策略吃满边缘余量 | 重启前设置环境变量：`export SILENT_CARTOGRAPHER_COMFY_ARGS="--lowvram"`（或 `--reserve-vram 1.2`） |
| 4K 超分 `sr4x_krea2_4k` 显存告警 | 源图已超过 2 MP，4× 放大后中间帧峰值过大 | 切换低显存分块超分管线：`silent-cartographer upscale --pipeline usdu_4k --source input.png --scale-by 2.0 --json` |
| ComfyUI 托管子进程异常退出 | 驱动超时 / 显存重置 / 节点报错 | 查看 `<data_dir>/runtime/comfyui.log` 末尾，并跑 `silent-cartographer runtime verify-nodes --json` |

---

## 3. GPU 画风逆向运维与 0 MB 残留显存排障

### 3.1 四层异构架构与临时子进程模型

SG-05 画风逆向（`src/silent_cartographer/style_reverse.py`）采用严格进程隔离设计，确保桌面端与长驻 `worker.py` **绝不触碰 CUDA 上下文**：

| 层次 | 组件 / 模型配置 | 进程归属与设备 | 磁盘 / VRAM 峰值 | 核心职责 |
| :--- | :--- | :--- | :---: | :--- |
| **L1** | Pillow + NumPy 确定性测量（`analyze_image_cpu`） | `worker.py`（纯 CPU，`< 0.2s`） | 0 MB / **0 MB** | CIE Lab 6 色 K-Means 色板、色相和谐度、像素网格 `edge_ratio`、画幅比对齐、显著性构图 |
| **L2** | `VlmReverseRunner`：<br>• `qwen3_vl_4b`（**默认**，4B Q4_K_M + mmproj）<br>• `qwen3_vl_8b`（精析，8B Q4_K_M + mmproj）<br>• `joycaption`（无审查英文艺评） | **临时子进程**（`llama-mtmd-cli` 或 `llama-server`，`-c 4096 --cache-type-k q8_0 --temp 0.15 -ngl 99`，GBNF `STYLE_REVERSE_JSON_SCHEMA`） | 3.3 GB / ~5.2 GB<br>5.7 GB / ~8.5 GB<br>按需放置于 `vlm/` | 彻底分离纯画风 DNA 与主体词，同步输出英/中/Anima 提示词与推荐引擎 |
| **L3** | `WD-EVA02-Large-Tagger-v3`（`wd-eva02-large-tagger-v3.onnx`） | `worker.py`（**强锁 `CPUExecutionProvider`**） | 1.26 GB / **0 MB** | 仅在二次元/2D 图像提取 Danbooru 标签（`general >= 0.35`, `character >= 0.85`），自动下划线转空格 |
| **L4** | 多特征检索 + 可选 `CSD-ViT-L`（`csd_vit_l.onnx` + `.npy`） | `worker.py`（**强锁 `CPUExecutionProvider`**） | 可选 ~0.6 GB / **0 MB** | 匹配 397 画风 Top-5、48 预设 Top-3、87 LoRA Top-5（商业安全优先、自动剔除高水印与 NSFW） |

> **关键设计**：`run_anime_tagger()` 与 `_optional_csd_style_scores()` 均硬编码 `ort.InferenceSession(..., providers=["CPUExecutionProvider"])`，并在 `finally:` 中 `del session`，从根源杜绝 `worker.py` 初始化 `CUDAExecutionProvider` 而常驻 400–800 MB 显存幽灵上下文。

### 3.2 自定义 `llama.cpp` 与扩展 VLM 权重发现路径

- **二进制自动发现顺序**（`_find_llama_binary`）：
  1. 环境变量 `SILENT_CARTOGRAPHER_LLAMA_BIN`（指向 `llama-mtmd-cli` 或 `llama-server`）；
  2. 系统 `PATH` 中的 `llama-mtmd-cli`（优先）或 `llama-server`；
  3. 模型目录 / `~/.local/bin` / `<repo>/bin` / `<repo>/desktop/kit` 及其 `bin/`、`llama/` 子目录。
- **GGUF 权重搜索顺序**（`_find_vlm_weights`）：优先读取 `SILENT_CARTOGRAPHER_VLM_DIR`，其次扫描所有共享模型目录下的 `vlm/`、`llm/`、`gguf/`、`reverse/`、`text_encoders/`（需同时包含匹配 profile 的模型 `.gguf` 与 `*mmproj*.gguf`）。

### 3.3 `release_reverse_vram()` 自动回收时机与 `nvidia-smi` 验真 SOP

**四大自动触发回收时机**：
1. **逆向推理结束即刻回收**：`VlmReverseRunner.analyze()` 的 `finally:` 块无条件调用 `self.release_vram()`（`terminate()` 3s 超时后 `kill()`），由 OS 内核回收 100% VRAM。
2. **逆向启动前释放 ComfyUI**：`StudioService.reverse_analyze()` 通过 `pre_release_cb` 先向活跃 ComfyUI 发送 `POST /free`，避免 VLM 与扩散模型抢卡。
3. **生图前全局强制屏障**：`StudioService._comfy()` 每次建立/获取 ComfyUI 客户端前均首先调用 `release_reverse_vram()`，清理 `_ACTIVE_VLM_PROCS` 中任何活跃子进程。
4. **服务退出清理**：`StudioService.close()` 调用 `release_reverse_vram()`。

#### 实机 0 MB 残留显存验真 SOP

```bash
# Step 1：记录基准空载显存（记录 MiB 数值）
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader

# Step 2：运行 GPU 画风逆向（默认 qwen3_vl_4b，可切换 qwen3_vl_8b / joycaption）
silent-cartographer reverse analyze /path/to/ref.png --vlm-profile qwen3_vl_4b --json > /tmp/rev.json
grep -E '"engine_used"|"vlm_available"|"vram_residual_mb"' /tmp/rev.json

# Step 3：命令返回后立即复检 nvidia-smi，确认无任何 llama-server / llama-mtmd-cli / python worker 占卡
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader
# 期望：输出为空（或仅含与 SG-05 无关的桌面合成器，llama-* 与 worker.py 占卡严格为 0 MiB）
```

### 3.4 显存紧张时一键降级 `cpu_only` 模式

当 GPU 正在满载渲染视频或外借给其他任务时，无需下载或卸载 VLM 权重，直接一键降级至 L1 确定性 CPU 模式（`< 0.2s` 完成，0 MB VRAM）：

```bash
# 仅分析（纯 CPU，零显存消耗）
silent-cartographer reverse analyze /path/to/ref.png --vlm-profile cpu_only --json

# 编译为可编辑配方（支持 --drop 剔除任意不保留维度）
silent-cartographer reverse compile /path/to/ref.png \
  --strategy fresh_twist \
  --subject "armored mecha knight in rain" \
  --drop "subject,aspect" --json
```

> 若异常崩溃导致残留僵尸 `llama-server`（极罕见硬杀场景），Linux 执行 `pkill -9 -f 'llama-server|llama-mtmd-cli'`、Windows 执行 `taskkill /F /IM llama-server.exe /IM llama-mtmd-cli.exe` 即可瞬间归零。

---

## 4. 国内网络加速、离线分发包与 Civitai Token 安全运维

### 4.1 国内镜像配置与下载超时排查

`data/components.json` 中绝大部分主力权重（Krea 2、MOSS-Image、Z-Image、Anima、Anima-LLLite、Qwen3-VL GGUF、Pixel Art）已优先配置 **ModelScope** 源并备选 **HuggingFace** 源；`kakunouko` 亦内置镜像切换机制：

```bash
# 查看当前镜像配置与网络诊断
silent-cartographer kakunouko mirrors --json
silent-cartographer kakunouko checkup --json

# 配置国内加速镜像（模型镜像 / 运行时包镜像）
silent-cartographer kakunouko mirrors --models https://hf-mirror.com
# 如需恢复默认官方源
silent-cartographer kakunouko mirrors --reset

# 校验已下载文件的完整性并自动断点修复损坏字节
silent-cartographer kakunouko repair core-krea2 core-moss core-anima
```

**已知特殊源排查清单**：
- `moss_nsfw_uncensored_lora`（`pack-nsfw-uncensored`）：`models.json` 已标记 `blocked_on_hf_mirror_403_requires_manual_or_explicit_fallback`，在部分国内镜像可能返回 HTTP 403，需直连 HuggingFace 或通过离线包/手工下载 `.safetensors` 后用 `models register` 导入。
- 仅托管在 HuggingFace 的组件（如 `z_image_fun_8steps_lora`、`z_image_fun_controlnet_union_21`、`anima_turbo_lora_v02`、`wd_eva02_large_tagger_v3`、`pack-krea2-edit`）：确认 `hf-mirror.com` 连通性，或通过一台联网机器打包离线分发包迁移。
- 打包全量诊断报告（供提交工单/排查网络问题）：`silent-cartographer kakunouko diagnostics /tmp/sg05-diag.zip ~/.local/share/silent-cartographer/runtime/comfyui.log`。

### 4.2 离线分发包（Bundle）导出 / 校验 / 导入 SOP

> **CLI 与底层工具命令对照**：统一 CLI 使用 `bundle create` / `bundle verify` / `bundle install`；底层 `kakunouko` 对应 `kakunouko bundle create` / `bundle inspect` / `bundle import`（功能完全一致，均执行全量 SHA-256 校验）。

```bash
# 1. 【联网机 / 导出端】创建离线分发包（可按 --groups 精准勾选，不传则打包全部已安装组）
silent-cartographer bundle create \
  --output /mnt/usb/sg05-offline-v21 \
  --groups runtime core-krea2 core-moss core-anima pack-style-reverse pack-pixel-art pack-sr-upscalers \
  --json

# 如需跨平台预打包（例如在 Linux 打包给 Windows 离线机），可直接调用 kakunouko 指定 --platform：
silent-cartographer kakunouko bundle create --platform windows-x64 /mnt/usb/sg05-win-v21 runtime core-krea2 core-anima

# 2. 【离线目标机 / 校验端】先验真所有文件大小与 SHA-256（退出码 0 = ready）
silent-cartographer bundle verify /mnt/usb/sg05-offline-v21 --json

# 3. 【离线目标机 / 导入端】
#   --mode copy：物理复制到目标机共享模型目录（U 盘拔出后仍可用，推荐）
#   --mode reference：就地引用 NAS/移动硬盘上的文件（零磁盘翻倍，需保持磁盘挂载）
silent-cartographer bundle install /mnt/usb/sg05-offline-v21 --mode copy --json

# 等价底层命令（如在无完整环境仅保留 kakunouko 时）：
# silent-cartographer kakunouko bundle import /mnt/usb/sg05-offline-v21
# silent-cartographer kakunouko bundle import --reference /mnt/nas/sg05-offline-v21
```

### 4.3 Civitai Token 安全配置与权重安全红线

#### Civitai API Token 管理（`0o600` 原子权限、永不回显明文）

Token 读取优先级为：环境变量 `CIVITAI_API_KEY` > `~/.config/civitai/token`。通过 CLI 写入时，后端强制父目录 `0o700`，并以 `os.open(..., 0o600)` + `os.fchmod(fd, 0o600)` 原子落盘，所有查询接口仅返回掩码（如 `abcd…wxyz`）：

```bash
# 写入 Token（落盘至 ~/.config/civitai/token，权限强制 0600）
silent-cartographer loras token --set "你的_CIVITAI_API_TOKEN" --json
# 仅返回掩码状态，例如：{"configured": true, "source": "file", "masked": "a1b2…9z8y"}

# 检查当前配置状态（绝不输出明文）
silent-cartographer loras token --json

# 校验 POSIX 文件权限是否为 -rw------- (600)
stat -c "%a %n" ~/.config/civitai/token

# 清除已保存的本地 Token
silent-cartographer loras token --set "" --json
```

> **运维纪律**：在共享跳板机或 CI 日志环境中，建议先 `set +o history` 或直接通过受控 Secret 注入 `CIVITAI_API_KEY`，避免 Token 留在 shell 历史记录中。

#### 权重格式安全红线（零 Pickle 反序列化攻击面）

| 资产类别 | 允许扩展名白名单 | 强制拦截黑名单（拒绝下载/注册/Lint） | 代码拦截点 |
| :--- | :--- | :--- | :--- |
| **LoRA 权重** | 仅 **`.safetensors`** | `.ckpt`、`.pkl`、`.pickle`、`.pt`、`.pth`、`.bin` | `lora_lab.py`（`parse_lora_url` / `install_lora_from_spec` / `import_lora`）、`models.py`（`inspect_safetensors_header`） |
| **主模型 / 逆向权重** | **`.safetensors`**、**`.gguf`**、**`.onnx`** | 同上（仅对 `RealESRGAN_x4plus.pth`、`RealESRNet_x4plus.pth`、`toonout.pth` 三个已锁 SHA-256 的受信任历史辅助工具开静态白名单） | `models.py`（`SAFE_WEIGHT_EXTENSIONS`）、`qa_linter.py`（`ALLOWED_WEIGHT_EXTENSIONS`）、`qa_gate.py`（`check-static`） |

---

## 5. 远程 ComfyUI 工作站路由与多机协同

适用于“轻薄本/美术机跑桌面端或 CLI + 局域网 24 GB/48 GB GPU 服务器集中跑 ComfyUI”的生产拓扑。

### 5.1 端点优先级与协议安全约束

ComfyUI 目标地址按以下严格优先级决策（`service.py` & `comfy_runtime.py`）：
1. 显式命令行 `--comfy-url <url>` 或环境变量 `SILENT_CARTOGRAPHER_COMFY_URL`（一旦指定则**只连此节点**，不自动启动本地托管进程）；
2. 运行期配置 `runtime set-remote <url>` 或环境变量 `SILENT_CARTOGRAPHER_REMOTE_COMFY_URL`；
3. 本机默认监听端口 `http://127.0.0.1:8188`（若已存活则优先复用，避免双实例抢卡）；
4. 本机 `kakunouko` 安装的只读托管运行时（自动绑定 `127.0.0.1` 随机空闲端口按需拉起）；
5. Zero-GPU `fixture` 确定性渲染器（仅当以上均不可用且 `backend=auto` 时兜底）。

> **安全红线**：`set_runtime_endpoint()` 严格校验 URL Scheme **仅允许 `http://` 或 `https://`** 且必须含合法 `netloc`，拒绝 `file://`、`ftp://` 或空主机名输入。

### 5.2 远端路由配置、健康探活与节点对齐校验

```bash
# 1. 【GPU 工作站端】启动 ComfyUI 监听内网网卡（禁止无鉴权直接暴露公网！）
# 建议仅监听内网 IP（如 192.168.10.50），或前置 Nginx/Caddy + TLS 反向代理
python3 main.py --listen 192.168.10.50 --port 8188 --extra-model-paths-config /path/to/model-paths.yaml

# 2. 【客户端】验证并切换至远程工作站
silent-cartographer runtime set-remote http://192.168.10.50:8188 --json
# 返回示例：{"remote_comfy_url": "http://192.168.10.50:8188", "comfy_url": "...", "comfy_alive": true, "backend_effective": "comfyui"}

# 3. 持续使用（CLI 为单次进程，持久化请写入环境变量或传 --comfy-url；桌面端/HTTP 服务在当前会话持久化）
export SILENT_CARTOGRAPHER_COMFY_URL="http://192.168.10.50:8188"

# 4. 运行状态与健康探活（等价 runtime status：检查 comfy_alive / comfy_url / backend_effective）
silent-cartographer doctor --json
# 若启动了本地 HTTP 服务（silent-cartographer serve），亦可探活：
curl -sS http://127.0.0.1:18660/health

# 5. 全管线实时节点 Schema 校验（拉取远端 /object_info 逐一核对全部模式与管线的节点输入）
silent-cartographer runtime verify-nodes --json
```

### 5.3 内网共享与断线回退策略

- **内网模型共享**：多机可通过 SMB/NFS 只读挂载统一权重库，执行 `silent-cartographer kakunouko locations set --only models /mnt/nas/sg-models` 或使用 `bundle install --mode reference`。
- **实时进度降级**：`_ComfyWSListener` 优先连接远端 `/ws?clientId=...`（支持 `https://` TLS + `Sec-WebSocket`）；若内网代理不支持 WebSocket 升级或连接闪断，自动平滑退回 `/history/{prompt_id}` + `/queue` HTTP 轮询，不中断出图。
- **断线回退至本地托管 ComfyUI**：
  ```bash
  # 清空远程地址，回退至本地 http://127.0.0.1:8188 或本地托管运行时
  unset SILENT_CARTOGRAPHER_COMFY_URL SILENT_CARTOGRAPHER_REMOTE_COMFY_URL
  silent-cartographer runtime set-remote "" --json
  silent-cartographer doctor --json
  ```

---

## 6. LoRA 资产库策展与真像素/去水印入库 SOP

### 6.1 87 款内置策展注册表规范（`registry/loras-registry.json`）

截至 V2.1，远端/种子注册表共收录 **87 款**经过筛选与元数据标定的 LoRA（默认**零预装**，全部按需下载），分布如下：

| 维度 | 当前分布（`count == 87`） | 策展硬规范 |
| :--- | :--- | :--- |
| **引擎家族 (`family`)** | `krea2: 56` · `zimage: 18` · `moss: 12` · `anima: 1` | 仅限 4 大现役引擎；Z-Image Turbo 变体归属 `zimage` + `base_variant: "turbo"` |
| **角色槽位 (`role_slot`)** | `style: 70` · `modifier: 11` · `format: 6`（加速类可用 `accelerator`） | 必填非空；决定自动预算平衡时的主副权重分配（主 `style/format` vs 副 `modifier`） |
| **真像素网格锁 (`pixel_grid_strict`)** | `true: 12` · `false: 75` | 仅当 `pixel_art` 域实测 `edge_ratio >= 2.0` 且 `dirty_pct <= 12%` 时允许标 `true`（如 `k2-pixel32/64/128`、`civ_3024672_moss_pixelart` 等 12 枚） |
| **水印风险 (`watermark_risk`)** | `true: 2`（`civ_2689816_krea2_1041uuu`、`civ_3050858_krea2_andras`）· `false: 85` | **一旦标为 `true` / `"high"`，静态门禁禁止进入 48 套商业精选配方，逆向推荐自动过滤** |
| **商用许可 (`commercial_ok`)** | `true: 76` · `false: 11`（含 7 枚 `nsfw: true`） | 非商用 LoRA 严禁进入商业安全精选配方；仅允许在 `opt_in_packs` 隔离展示 |

### 6.2 新 LoRA 审计、4 格 Strength Strip 标定与预算治理 SOP

```bash
# Step 1：先解析远端 URL 元数据（零下载，自动识别 HF / ModelScope / Civitai / 直链，拦截非 .safetensors）
silent-cartographer loras resolve-url "https://huggingface.co/<owner>/<repo>" --json

# Step 2：下载 + safetensors 头审计 + 入库（自动检测 PEFT base_model.model.* 键名不兼容告警、Rank、家族与触发词）
silent-cartographer loras install-url "https://huggingface.co/<owner>/<repo>" \
  --family krea2 --category style --strength 0.85 --json

# 本地已有 .safetensors 文件安全导入（默认 reference 软链，不复制大文件）
silent-cartographer loras import /path/to/my_style.safetensors --trigger "my_trigger" --strength 0.80 --json

# Step 3：1 键同种 A/B 生效验真（检查 delta_pct >= 2.0%，防止 PEFT 键名静默失效）
silent-cartographer loras quick-test <lora_id> --seed 4242 --json

# Step 4：4 格 Strength Strip 强度标定（固定种子 4242；通用默认 0.0,0.5,0.8,1.1；像素类默认 0.0,0.6,0.85,1.0）
silent-cartographer loras strength-sweep <lora_id> --strengths "0.0,0.5,0.8,1.1" --seed 4242 --json
```

#### 同家族 LoRA 堆叠预算与 `1.35` 自动平衡规则（`compute_lora_budget`）

- 仅统计**同家族、已启用、非蒸馏/非加速** LoRA（`8steps / dmd / turbo-lora / distill / category=="speed"` 自动豁免预算）：
  - `<= 1.40`：`safe`（安全区）
  - `1.41 – 1.55`：`rich`（饱满区）
  - `1.56 – 1.65`：`warning`（告警区，触发 Lint `-10` 分）
  - `> 1.65`：`overbake`（过烤高危区，触发 Lint `-16` 分）
- **一键自动平衡目标上限 `1.35`**：主 Look（`style`/`format`）调至 `0.75`，辅助/修饰（`modifier`）调至 `0.45`；若堆叠 `>= 3` 枚总和仍高于 `1.35`，按比例等比缩放至总和 `<= 1.35`（单片下限 `0.15`）。

```bash
# 检查多枚 LoRA 堆叠预算并获取自动平衡后权重
silent-cartographer loras budget \
  --lora "style_a.safetensors:0.95::krea2" \
  --lora "modifier_b.safetensors:0.85::krea2" --json
```

### 6.3 SHA-256 防误删安全卸载 SOP

`uninstall_lora(..., delete_file=True)` 内置防误删保护：
- **仅移除库记录（默认，安全无损）**：`silent-cartographer loras uninstall <lora_id> --json`
- **同时删除磁盘文件**：`silent-cartographer loras uninstall <lora_id> --delete-file --json`
  - 若目标为导入软链接（symlink）：**仅删除软链本身**，绝不删除源路径实体文件。
  - 若目标为实体文件但 `sha256` 为空（扫描发现而非本应用安装）或磁盘当前 SHA-256 与入库记录不一致：**硬拒绝删除并报错**，防止误删用户手工维护的同名权重。

---

## 7. 超高标准 7 域 QA 门禁与低分自动修复闭环

### 7.1 CI / 发版前全量门禁命令与发布总分公式

```bash
# 1. Tier 1 静态目录审计（397 画风、48 预设、36 视觉积木、87 LoRA、安全扩展名）— 要求 100.0
silent-cartographer qa-gate check-static --json

# 2. Tier 3 精选配方全量契约审计（48 配方 + 112 @variant + 20 别名 + opt_in_packs）— 要求 100.0
silent-cartographer qa-gate check-presets --json

# 3. Tier 2 12 图跨画风逆向基准（Zero-GPU CI 加 --backend fixture；实机不加）— 要求 >= 90.0（CPU >= 82.0）
silent-cartographer --backend fixture qa-gate check-reverse --json

# 4. 三层聚合发布总分报告（任一硬否决项未过即返回退出码 1）
silent-cartographer --backend fixture qa-gate report --json
```

**发布加权公式与一票否决（`qa_gate.compute_overall_release_score`）**：
- $\text{Overall} = 0.15 \times \text{Tier 1} + 0.35 \times \text{Tier 2} + 0.50 \times \text{Tier 3}$
- **硬否决红线**：`Tier 1 < 100.0`、`Tier 2 < 90.0`、`Tier 3 < 90.0`、任意层存在 `fatal_issues`、或 `Overall < 90.0` 均直接否决发版（降级 `B/C` 并返回非 0 退出码）。

### 7.2 单图 7 域打分与双层严重度判据

执行 `silent-cartographer qa <image_path> --mode <mode> [--pipeline <p>] [--reference <ref>] [--mask <mask>] --json`，按 `mode` 自动路由至对应域分析器（含 0-GPU `pre_render_linter` 合计 **7 大 QA 域**）：

| # | QA 域 (`analyzer_domain`) | 触发方式 / 覆盖模式 | 核心量化硬指标 |
| :-: | :--- | :--- | :--- |
| **1** | `pre_render_linter` | `qa-gate lint --recipe-json ...`（0-GPU 生成前） | 拦截非白名单权重、互斥编辑 LoRA、Krea2/Anima 过高 CFG、Anima 非 16px 对齐、LoRA 权重过烤 `>1.55/1.65`、视觉积木冲突、四视图 `grounding_px>0`、中文直投英通道 |
| **2** | `concept_style` | `qa` · `concept / style / pose / anima` | Laplacian 失焦防线、四角 12% 水印/签名异常 (`fatal`)、25% 缩略图剪影对比度、灰度明度焦点、参考图色偏、Anima 16px 对齐 |
| **3** | `pixel_art` | `qa` · `pixel` | 真像素 `edge_ratio >= 2.0` (`< 1.45` fatal)、`dirty_pct <= 12%` (`> 20%` fatal)、`nn_mae <= 6.5`、硬二值 Alpha (`semi_transparent == 0`)、调色板 `<= max_colors`、贴边裁切与 1px 孤立噪点 |
| **4** | `character_sheet` | `qa` · `sheet` | 横幅比例、4 面板独立前景完整度、全身头脚基线对齐、纯白底洁净度（防背景泄漏）、跨面板身份色彩一致度 |
| **5** | `edit_inpaint` | `qa` · `edit / inpaint` | 遮罩外零漂移 `outside_mae <= 8.0` (`> 12` fatal)、遮罩接缝梯度比 `<= 2.2`、遮罩内有效变化 `inside_delta_mae >= 4.0` |
| **6** | `ui_kit` | `qa` · `ui` | 九宫格角块与拉伸轴完整性、4 态（`normal/hover/pressed/disabled`）Alpha 差异 `== 0`、绿/品红去溢色残留、像素 UI 网格锁、WCAG 文字对比度 |
| **7** | `upscale` | `qa` · `upscale` | 目标倍率分辨率、高频锐度增益 `>= 1.15`、Lab 色彩保真 `ΔE <= 6.5`、512px 瓦片接缝比 `<= 1.8`、`>= 4 MP` 强制 Tiled VAE |

> **双层严重度**：存在任意 `fatal_issues` 时，`total_score` 强制封顶 `79.9`、`grade = "C"`、`passed = false`；无 `fatal` 时，`>= 95.0` 为 **S**、`>= 90.0` 为 **A**（`release_gate_passed = true`）、`>= 85.0` 为 **B**（`passed = true`）。

### 7.3 `qa-gate apply-fix` 12 项标准自动修复映射表

`qa_linter.apply_qa_fix()` 为纯函数、幂等操作，桌面端 `QaDrawer` 与 CLI 共享同一套白名单算子（严禁任意脚本执行）：

```bash
# 示例：检查配方 -> 取出首个 fix_action -> 一键自动打补丁
silent-cartographer qa-gate lint --recipe-json recipe.json --json
silent-cartographer qa-gate apply-fix \
  --recipe-json recipe.json \
  --fix-json '{"op":"auto_balance_loras","params":{"family":"krea2","target_total":1.35}}' --json
```

| # | 标准算子 (`op`) | 兼容别名 | 触发的典型缺陷 (`issue_code`) | 自动修改的配方字段与效果 |
| :-: | :--- | :--- | :--- | :--- |
| **1** | `set_cfg` | `recipe.patch` | `krea2_turbo_high_cfg`、`anima_high_cfg`、`anima_turbo_high_cfg` | 将 `cfg` 钳制至安全值（Krea2/Anima Turbo `1.0`，Anima 精雕 `4.5`） |
| **2** | `align_dims_16` | `recipe.patch` | `anima_resolution_unaligned` | 将 `width`、`height` 就近取整至 `>= 64` 的 16 像素整数倍 |
| **3** | `set_grounding_zero` | `recipe.patch` | `sheet_grounding_nonzero` | 强制 `grounding_px = 0`，杜绝源图背景污染白底四视图 |
| **4** | `auto_balance_loras` | `loras.autoBalance` / `loras.removeConflict` | `lora_weight_overbake`、`lora_weight_budget_exceeded`、`mutually_exclusive_edit_loras` | 移除冲突编辑 LoRA，并将同家族非加速 LoRA 等比缩至总和 `<= 1.35`（不反向放大） |
| **5** | `remove_conflicting_blocks` | `prompt.stripConflict` | `visual_block_conflict`、`anima_underscore_tags` | 从 `visual_blocks`/`blocks` 剔除互斥积木，可选将 Anima 下划线标签转空格 |
| **6** | `switch_pipeline` | `pipeline.switch` | `chinese_prompt_on_en_engine`、`cross_family_lora_unrouted` | 切换至目标 `pipeline`（如 `moss+krea2` / `krea2+zimage`）并同步 `full_image_polish` |
| **7** | `vary_seed` | `seed.reroll` | `blank_or_flat_image`、`severe_blur`、`corner_watermark_anomaly`、`pixel_touches_edge` | 递增 `seed`（默认 `+1`）或写入指定新种子以跳出坏随机轨迹 |
| **8** | `lower_lora_strength` | — | `severe_highlight_clipping` / 过曝过饱和 | 将目标非加速 LoRA 强度上限压至 `target_strength`（默认 `0.75` / `0.70`） |
| **9** | `enable_dual_pass` | — | `soft_blur` / 单阶塑料感 | 开启 `full_image_polish = true`，`krea2` 升级为 `krea2+zimage`（`polish_denoise = 0.25`） |
| **10** | `re_quantize_palette` | `pixel.requantize` / `pixel.regrid` | `pixel_semi_alpha`、`pixel_palette_overflow`、`pixel_fake_grid`、`pixel_orphan_noise` | 设置 `re_quantize = true`、`max_colors`、`pixel_grid` 与 `strip_orphans = true` |
| **11** | `toggle_color_match` | `upscale.applyMklMatch` | `color_drift_vs_reference` / 超分色偏 | 开启 `color_match = true` 及 `color_match_strength = 0.70`（MKL 色彩对齐） |
| **12** | `lower_usdu_denoise` | — | 超分重绘偏移 / 瓦片过改 | 将 `denoise` 下压至 `min(cur, 0.25)` 保护原图结构 |

> 另附 3 个领域专用辅助算子：`redo_ui_part`（`ui.redoPart`，单件重画不合格 UI 部件）、`feather_mask`（`inpaint.featherMask`，羽化遮罩消除接缝）、`enable_tiled_vae`（`upscale.enableTiledVae`，强制 `tile_size=512, overlap=64`）。

---

## 8. SlassGear 全家桶跨工具交接与数据目录安全迁移

### 8.1 跨工具目录与元数据交接规范（SG-01 / SG-04 / SG-03）

所有产出均落盘于 `<data_dir>/projects/<project_id>/runs/<run_id>/`，并在 `studio.sqlite`（WAL 模式）完整记录 `parent_artifact_id`、`sha256`、`recipe.json`、`compiled_graph.json` 与 `qa` 评分卡；所有共享模型与 `comfy-runtime-cu130` 均由 `kakunouko` 统一管理（配置位于 `$SLASSGEAR_HOME` / `~/.local/share/slassgear`）。

| 下游 SlassGear 工具 | 交接资产类型 | SG-05 产出路径与标准导出命令 | 交接元数据契约 |
| :--- | :--- | :--- | :--- |
| **SG-01 Rift Frame**<br>（角色资产与像素/模型工作台） | • `2000×1200` 角色四视图 + 4 切分面板<br>• 32/64/128 真像素透明精灵 | `runs/<run_id>/sheet_panels/`（`portrait.png`, `front.png`, `side.png`, `back.png`）<br>`runs/<run_id>/pixel_export/`（1× 原寸精灵 + 4× 预览 + 调色板）<br>命令行：`silent-cartographer character-sheet ... -o <dest>` / `pixel ... -o <dest>` | 共享 `comfy-runtime-cu130` 运行时包；像素交付满足 `semi_transparent_pixels == 0`、`unique_colors <= 32`；附带 `recipe.json` 与 SHA-256 |
| **SG-04 Shot Rail**<br>（分镜与镜头轨道工作台） | • 16:9 / 9:16 电影级关键帧原画<br>• 4K/6K 母带超分静帧与风格锁定系列图 | `runs/<run_id>/raw_*.png` 或 `final_colormatched.png`<br>批量导出：`silent-cartographer batch --prompts-file shots.txt --aspect 16:9` 或 RPC `artifact.export` | 同项目 `style_lock` + 顺序种子确保分镜视觉连贯；`recipe.json` 保留 `style_id`、`preset_id`、`visual_blocks` 与 `seed` 以便任意镜头无损复现 |
| **SG-03 Tape Deck**<br>（音视频与游戏素材合成台） | • 游戏 UI 整屏、九宫格可拉伸套件与像素图标集<br>• 配套海报与定帧插画 | `runs/<run_id>/ui_kit/`（`overview.png`, `ui_kit.json`, 4 态切图 PNG）<br>`runs/<run_id>/ui_icons/`（`overview.png`, `ui_icons.json`, 单图标 PNG）<br>导出：`silent-cartographer ui --make kit --export-dir <dest_dir>`（或 RPC `artifact.exportFolder`） | `ui_kit.json` 记录每部件精确九宫格边距与 `normal/hover/pressed/disabled` 4 态映射；导出防覆盖同名已修改目录（自动递增 `-2` 后缀） |

### 8.2 `data.move` 崩溃安全迁移机制与并发防损坏保护

项目库（`projects/`、`studio.sqlite`、`runtime/`）默认位于 `~/.local/share/silent-cartographer`（支持从旧版 `krea-image-studio` 首次启动自动原子重命名与路径重写）。迁移数据目录**绝不会触碰共享模型目录**。

- **桌面端 / HTTP JSON-RPC 迁移接口**：调用 `data.move`（参数 `{"path": "/new/fast/disk/sg05-data"}`）或 `data.get` 查询当前位置与残余目录状态。
- **后台流并发硬拒绝（防数据损坏）**：`worker.py` 在受理 `data.move` 前强制加锁检查 `_stream_ops` 与 `_stops`——只要存在任何进行中的后台流（`job.run`、`job.vary`、`loras.strengthSweep`、`loras.installFrom*`、`kit.call`），**立即抛出 `DataMoveError` 拒绝迁移**；同时 `service.py` 持有 `data_lock.alone()` 排他锁并停止托管 `ManagedComfyUI`，以及在 HTTP 服务侧拒绝与并发请求重叠执行。
- **禁止静默覆盖环境变量固定目录**：若进程由 `--data-dir` 或 `SILENT_CARTOGRAPHER_DATA_DIR` 固定，`data.move` 会明确报错提示用户修改启动参数。
- **崩溃安全 6 步提交**（`data_move.py`）：
  1. SQLite `PRAGMA wal_checkpoint(TRUNCATE)` 将 WAL 刷入主库；
  2. 复制全部文件至目标 `<target>/silent-cartographer-unfinished-move/` 并逐文件 `fsync` + **双端 SHA-256 逐字节校验**；
  3. 重写 `studio.sqlite` 与非 `runtime/` JSON 中的绝对路径前缀；
  4. 将源目录移至 `silent-cartographer-projects-being-moved/` 并复查增量写入；
  5. 原子写入 `~/.local/share/silent-cartographer/data-folder.json` 完成切换并发布目标文件；
  6. 异常断电/拔盘后下次启动由 `settle()` 自动续传或无损回滚，绝不丢失项目；如原目录期间被外部程序篡改，重命名为永不自动删除的 `silent-cartographer-projects-changed-while-moving`。

### 8.3 `SLASSGEAR_HOME` 测试与沙盒隔离规范

> **硬性红线**：任何自动化测试、CI 回归或破坏性排障演练**严禁读写宿主机真实 `~/.local/share/slassgear`、`~/Models` 或真实项目库**！

- **Python 单测**：必须继承 `tests/support.py` 中的 `IsolatedCase`，自动把 `HOME`、`USERPROFILE` 指向临时目录，设置 `SLASSGEAR_HOME=<tmp>/slassgear`，并清除 `SILENT_CARTOGRAPHER_DATA_DIR`、`SILENT_CARTOGRAPHER_MODELS_DIR`、`SILENT_CARTOGRAPHER_COMFY_URL`、`ASSET_WORKBENCH_HOME`。
- **Electron Playwright E2E**：必须使用 `desktop/tests/app.mjs` 的 `isolated(folder)` / `launchOptions(configDir, env)`，自动隔离 `HOME`、`USERPROFILE`、`SLASSGEAR_HOME`、`XDG_CONFIG_HOME`、`APPDATA`（Windows 额外加 `--user-data-dir`）。
- **手工 CLI 沙盒演练命令**：
  ```bash
  TMP_SANDBOX="$(mktemp -d)"
  HOME="$TMP_SANDBOX" SLASSGEAR_HOME="$TMP_SANDBOX/slassgear" \
    SILENT_CARTOGRAPHER_TEST_BACKEND=fixture \
    silent-cartographer --data-dir "$TMP_SANDBOX/data" doctor --json
  ```

---

## 9. Windows / Linux 发版检查清单（Release Checklist）

> 发版前必须先**同步升级三处版本号**（`pyproject.toml`、`src/silent_cartographer/__init__.py`、`desktop/package.json`），再按顺序逐项签收以下 7 大关卡，任一阻断项未通过即禁止打 `v*` Tag。

### 9.1 自动化构建、单测与 QA 门禁（Zero-GPU CI 必全绿）

- [ ] **准备 `kakunouko` 与锁文件校验**
  ```bash
  python3 desktop/package.py kit
  silent-cartographer kakunouko lock check src/silent_cartographer/data/components.json
  ```
- [ ] **Python 全量单元测试（含三端机械对等 `test_cli_parity.py`、7 域 QA `test_qa_v2.py`、数据迁移崩溃安全测试）**
  ```bash
  PYTHONPATH=src python3 -m unittest discover -s tests -v
  ```
  - 验收标准：`0` 失败、`0` 错误；`worker.py` 方法集 == `main.cjs ALLOWED_OPS` == `cli_parity.py`；`skills/silent-cartographer/SKILL.md <= 120` 行。
- [ ] **四大 QA 门禁（Static / Presets / Reverse / 综合 Report）**
  ```bash
  PYTHONPATH=src python3 -m silent_cartographer --backend fixture qa-gate check-static --json
  PYTHONPATH=src python3 -m silent_cartographer --backend fixture qa-gate check-presets --json
  PYTHONPATH=src python3 -m silent_cartographer --backend fixture qa-gate check-reverse --json
  PYTHONPATH=src python3 -m silent_cartographer --backend fixture qa-gate report --json
  ```
  - 验收标准：全部返回退出码 `0`；`Tier 1 == 100.0`、`Tier 2 >= 90.0`、`Tier 3 == 100.0`、`overall.passed == true` 且 `veto_reasons == []`。
- [ ] **桌面端 TypeScript 严格类型检查与 Vite 生产打包**
  ```bash
  npm --prefix desktop run build
  ```
  - 验收标准：`tsc --noEmit && vite build` 零 Error、零未解析导入。
- [ ] **桌面端 Playwright 28 项全量 E2E 回归（5 个 `.spec.mjs`）**
  ```bash
  SILENT_CARTOGRAPHER_TEST_BACKEND=fixture npm --prefix desktop test
  ```
  - 验收标准：**`28 / 28` PASS**（覆盖 `brand.spec.mjs` 4 项、`calm-ui-v2.spec.mjs` 4 项、`data-folder.spec.mjs` 3 项、`desktop.spec.mjs` 1 项、`workflow.spec.mjs` 16 项，含 5 视口零横向溢出与中文纯净白名单）。

### 9.2 实机 RTX 4070 SUPER（12 GB VRAM）GPU 抽检签收

- [ ] **实时节点 Schema 校验**：`silent-cartographer runtime verify-nodes --json` 返回 `"ok": true`。
- [ ] **Anima 零冗余 VAE 核验**：按 [1.4 节](#14-anima-复用-qwen_image_vaesafetensors-验证-sop零重复下载) 核对 `qwen_image_vae.safetensors`（SHA-256 `a70580f0...`）仅存一份。
- [ ] **四引擎 + 双阶 + 4K 显存峰值抽检**：实机运行 `krea2`、`moss`、`zimage`、`anima`（精雕 & Turbo）、`moss+krea2`、`krea2+zimage --full-image-polish`、`krea2_pixel`、`ui_kit` 与 `sr4x_krea2_4k`，确认峰值 VRAM `<= 11.5 GB`、零 OOM、100% 细节视觉终审无水印/糊图/接缝。
- [ ] **GPU 画风逆向 0 MB 残留复核**：按 [3.3 节](#33-release_reverse_vram-自动回收时机与-nvidia-smi-验真-sop) 执行 `reverse analyze` 后立即检查 `nvidia-smi`，确认逆向子进程退出后显存残留严格为 `0 MiB`，随后直接连续生图无 OOM。
- [ ] **QA 报告归档**：将本轮实机数据与日期更新至 `docs/QA_REPORT.md` 与 `docs/qa_benchmark_summary.json`。

### 9.3 安装包打包、跨平台实测与许可证核对

- [ ] **许可证与第三方合规终核**：
  - 核对 `LICENSE`（`FSL-1.1-MIT`）、`THIRD_PARTY.md`、`src/silent_cartographer/data/models.json`、`src/silent_cartographer/data/components.json` 与 `registry/loras-registry.json`；
  - 确认 Anima 明确标注 **「生成图可商用 · 权重非商用（CircleStone NC v1.2）」**，`krea2-identity-edit` 明确标注个人非商用；
  - 确认全部新增权重均为 `.safetensors / .gguf / .onnx`，无未审计 `.ckpt / .pkl / .pt`。
- [ ] **构建双平台安装包并先跑无 Tag 预发工作流（Windows 常暴露路径/编码问题）**：
  ```bash
  # 本地构建验证
  python3 desktop/package.py desktop
  npm --prefix desktop run pack
  ```
  - Linux 产物：`desktop/release/Silent-Cartographer-<ver>-linux-x64.{AppImage,tar.gz}`
  - Windows 产物：`desktop/release/Silent-Cartographer-<ver>-win-x64.exe`（NSIS 安装器，需验证保留用户数据脚本与 UTF-8 CLI 管道输出）
  - 若更新了 ComfyUI 运行时节点/版本，先运行 `python3 desktop/comfy_pack.py --output <dir>` 更新 `components.json` 大小与 SHA-256 并发布 `runtime-N` prerelease。
- [ ] **正式发布**：推送 `v<ver>` Tag → 核对 GitHub Release 草稿全部产物的 SHA-256 校验和 → 在干净 Windows / Linux 环境安装抽检冷启动 → 正式 Publish。
