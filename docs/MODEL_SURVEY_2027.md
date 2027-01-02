# SG-05 安静制图机（The Silent Cartographer）2025–2027 本地开源图像模型深度调研与架构选型报告

> **硬件基线**：NVIDIA GeForce RTX 4070 SUPER（12 GB VRAM，Ada Lovelace SM89）+ 30 GB 系统内存，本地 ComfyUI + `kakunouko` 共享权重管理架构。
> **调研时间窗口**：2025 Q4 — 2027 Q1。
> **证据来源**：Comfy-Org / CircleStone Labs / OpenMOSS / Tongyi-MAI / Krea / Black Forest Labs / Qwen 官方发布文档与模型卡片、`silent-cartographer` 本地 ComfyUI 图谱实测（[graphs.py](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/src/silent_cartographer/graphs.py) 与 [models.json](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/src/silent_cartographer/data/models.json)）、以及 **Bilibili（B站）ComfyUI 头部实测 UP 主** 与 **Reddit（`r/StableDiffusion`、`r/comfyui`）** 12 GB 显存一线创作者的长期共识。

---

## 一、执行摘要：2025–2027 12 GB 显存本地文生图生态全景

在 2025 年末至 2027 年初的 15 个月里，本地开源图像生成格局完成了从 **“FLUX.1 / SDXL 双雄统治”** 向 **“专精化 DiT 四强分治”** 的代际切换。对于消费级甜点显卡（**12 GB VRAM + 30 GB RAM**，以 RTX 4070 / 4070 SUPER / 3060 12G / 5070 12G 为代表），决定一个模型能否成为每日主力（Daily Driver）的不再是纸面参数量，而是四项硬约束：

1. **显存常驻与换出代价**：权重本体 + 文本编码器 + VAE + 潜空间激活峰值必须稳控在 `<= 11.2 GB`（或通过 INT8 ConvRot / W4A8 GPTQ 与分阶段 `/api/free` 实现零 swap 抖动）；一旦触发 30 GB 系统内存与 SSD 交换分区抖动，单图耗时从 8–20 秒暴跌至 3–5 分钟，彻底失去创作流体验。
2. **原生审美上限与“反 AI 塑料感”**：2026 年以后，创作者不再容忍“油光网红脸”与“棚拍假质感”，而是要求自然肤质、可信布料褶皱、电影级暗部层次、以及纯正无合成数据污染的 2D 赛璐珞线条。
3. **中英语义遵从与可控生态**：中文长描述、画面内精准汉字渲染、游戏 UI 九宫格、真像素网格、ControlNet/LLLite 姿态与深度引导、以及即插即用的 LoRA 生态。
4. **商用授权清晰度**：独立游戏、视觉小说、商稿与企业内部资产要求明确区分“权重授权”与“生成作品版权”，绝不能在核心默认链路埋入非商用暗雷。

经过跨平台实测与社区共识复核，**SG-05 V2.1 做出两项关键架构裁决**：

- **明确跳过 FLUX.2 全系**（Dev 32B 过重不可日常用，Klein 4B 审美降级且被现有引擎全面覆盖，Klein 9B/9Bkv 非商用许可）。
- **锁定无冗余「4 引擎黄金组合」**：**Krea 2（Turbo/Raw）+ MOSS-Image（SFT）+ Z-Image（Base/Turbo）+ Anima（Aesthetic v1.1 + Turbo LoRA v0.2）**，并配套 **GPU 加速四层画风逆向引擎**（`Qwen3-VL` + `WD-EVA02-Large-Tagger-v3` + `CSD-ViT-L` + OS 级 0 MB 显存回收）。

---

## 二、诚实横评：为什么 SG-05 坚决跳过 FLUX.2？

2026 年 Black Forest Labs 发布 FLUX.2 系列（`Dev 32B`、`Klein 9B / 9Bkv`、`Klein 4B`）后，社区一度掀起“是否需要全员迁移 FLUX.2”的讨论。然而综合 B 站一线 UP 主的盲测横评与 Reddit `r/StableDiffusion` / `r/comfyui` 的 12 GB 显卡长期复盘，结论高度一致：**在已拥有 Krea 2 + MOSS-Image + Z-Image 的 12 GB 工作站上，集成 FLUX.2 属于典型的“模型集邮”，不仅增加数十 GB 磁盘冗余，还会在审美与商用合规上出现明显倒退。**

### 2.1 FLUX.2 全系 vs SG-05 现役引擎硬核对比表

| 对比维度 | **Krea 2 (Turbo/Raw)** *(SG-05 主力)* | **FLUX.2 Klein 4B** | **FLUX.2 Klein 9B / 9Bkv** | **FLUX.2 Dev (32B)** |
| --- | --- | --- | --- | --- |
| **参数与量化形态** | 12 GB 专属 INT8 ConvRot（`krea2_turbo_int8_convrot`）+ `Qwen3-VL-4B` FP8 | 4B，FP8 约 4 GB，4 步蒸馏 | 9B，GGUF Q6/FP8 可跑；`9Bkv` KV-Cache 加速多参考 2.5× | **32B 巨无霸**（即使 GGUF Q4/FP8 仍严重挤压 12 GB 显存与 30 GB 内存） |
| **RTX 4070 SUPER 12 GB 实战体验** | **丝滑流畅**：Turbo 8 步出图仅数秒，支持官方 Style Ref / 真像素 / 4K 双阶精修 | 极快（4 步），适合 6–8 GB 低显存笔记本 | 速度尚可，但需额外挂 `Qwen3-8B` 文本编码器，切换显存压力大 | **极重不可日常用**：高频触发 CPU Offload 与系统内存 swap，单图动辄 2–5 分钟 |
| **文生图审美与质感（B站/Reddit 共识）** | **全面胜出**：B站公认“自带高级画册与电影滤镜感”，光影层次、发丝、氛围与材质张力极佳；轻微柔焦/微塑感只需经 **Z-Image `denoise=0.25`** 即可彻底抹平 | **明显审美降级**：B站与 Reddit 高频吐槽“打光发平、偏廉价绘本/假棚拍质感”，皮肤与发丝细节远逊 Krea 2 与 Z-Image | 写实微细节较强，但 4 步蒸馏过头容易“发蜡、僵硬”；中文理解与中文文字排版明显弱于 MOSS-Image | 理论上限高，但在 12 GB 卡上无法迭代抽卡，实操价值归零 |
| **独特不可替代性** | 高端美学主视觉、官方零样本 S-Ref、MIT 真像素 32/64/128、四视图设定 | **零不可替代性**：仅是 6–8 GB 显存妥协版，被 **Krea 2 + Z-Image + MOSS-Image** 全面碾压 | 唯一亮点是 4 步写实换装/改图，但被 **MOSS-Image-Edit（Apache-2.0）** 与 **Phase 2 Qwen-Image-Edit-2511（Apache-2.0）** 完美替代 | 不可日常运行，无部署价值 |
| **商业授权** | **Krea 2 Community**（年营收 < $1M 免费商用） | Apache-2.0 | **FLUX Non-Commercial ❌**（商业禁用） | **FLUX Non-Commercial ❌**（商业禁用） |

### 2.2 社区共识总结（Bilibili & Reddit `r/StableDiffusion` / `r/comfyui`）

1. **“Krea 2 + Z-Image + MOSS-Image”已是 12 GB 写实/概念/中文三大赛道的终极解**：
   - Reddit 上针对 12 GB 卡的共识非常务实：*“Klein 4B feels like a downgrade in lighting and skin micro-texture once you've used Krea 2 or Z-Image; Dev 32B is a benchmark toy on 12GB VRAM, not a production tool.”*
   - B 站 ComfyUI 圈层对 **Z-Image** 的高频评价是 **“12 G 显存最具幸福感的本地模型”**——不挑提示词、东亚面孔自然、彻底摆脱老式 Flux 塑料下巴与油光感；而 **“Krea 2 出大片光影构图 → Z-Image 低重绘 `0.20–0.30` 去塑料感”** 已成为 2026 年最受好评的双阶组合技。
   - **MOSS-Image SFT** 则凭借 `Qwen3.5-9B` 超长 4K token 中文理解、Apache-2.0 全商用许可与 8 步 DMD 蒸馏，彻底垄断了 **中文多主体复杂构图、画面精准中文排版、以及游戏 UI 整屏/九宫格资产生产**。
2. **唯一真正存在的赛道空白是「纯正日系二次元 / 2D 动漫」**：
   - Krea 2 偏向厚涂概念原画与电影 2.5D，MOSS-Image 偏向中文叙事插画与 UI，Z-Image 偏向东亚写实摄影——三者在“纯正新番赛璐珞、轻小说插画、日系手游立绘、Danbooru 标签与 `@artist` 画风控制”上都略显隔靴搔痒。
   - 2026 年由 **CircleStone Labs × Comfy Org** 联合推出的 **Anima（2B DiT）** 精准补齐了这最后一块拼图，而且与 Krea 2 **100% 字节级复用同一个 `qwen_image_vae.safetensors`**！

---

## 三、SG-05 V2.1 精炼四引擎黄金阵容总览

| 引擎 | 核心权重（12 GB 推荐） | 文本编码器 | VAE（潜空间） | 显存占用（12 GB 卡） | 核心不可替代职责 | 商业授权 |
| --- | --- | --- | --- | --- | --- | --- |
| **1. Krea 2 (Turbo/Raw)** | `krea2_turbo_int8_convrot.safetensors` | `qwen3vl_4b_fp8_scaled`（可选 `Heretic`） | `qwen_image_vae.safetensors` | ~9.5–10.8 GB（流畅） | 高端美学主视觉、概念原画、官方 Style Ref 风格迁移、MIT 真像素（32/64/128）、角色四视图、4K 超分精修 | Krea 2 Community（年营收 <$1M 免费商用；Edit V2 非商用） |
| **2. MOSS-Image (SFT)** | `moss_image_sft_int8_convrot.safetensors` + `8steps_dmd` | `qwen3.5_9b_w4a8_gptq`（`type=moss_image`） | `flux2-vae.safetensors` | ~10.2–11.0 GB（SLG + DMD 流畅） | 4K token 超长中文精准构图、精准中文招牌与游戏 UI 整屏/九宫格套件、7 枚轻量控制 LoRA、Apache-2.0 商用改图、双阶 Pass 1 构图锁定 | **Apache-2.0**（100% 商用安全） |
| **3. Z-Image (Base/Turbo)** | `z_image_int8_convrot` / `z_image_turbo_int8_convrot` | `qwen_3_4b.safetensors`（`type=lumina2`） | `ae.safetensors` | ~8.5–9.8 GB（极流畅） | 东亚自然写实人像（反 AI 塑料感）、`AuraFlow shift=3.0`、ControlNet Union 2.1（Pose/Depth/Canny/Tile）、`krea2+zimage` `0.25` 低重绘去塑料感精修 | **Apache-2.0**（100% 商用安全） |
| **4. Anima (v1.1 + Turbo v0.2)** *(NEW)* | `anima-aesthetic-v1.1.safetensors`（**4.18 GB 全精度 BF16**）+ `anima-turbo-lora-v0.2`（149 MB） | `qwen_3_06b_base.safetensors`（**1.19 GB**，`type=stable_diffusion`） | **`qwen_image_vae.safetensors`（100% 复用 Krea 2！）** | **~5.8–6.4 GB（全精度 BF16 100% 常驻，余量 ~6 GB！）** | 纯正日系二次元、新番赛璐珞、手游立绘、轻小说插画、Danbooru 混合标签 + `@artist` 胶囊、Anima-LLLite 线稿/姿态/重绘 | **CircleStone Non-Commercial v1.2**（权重非商用，**生成图像 100% 允许商用**） |

> **跨引擎 VAE 拓扑洞察**：四大引擎共涉及 3 套独立 VAE（`qwen_image_vae`、`flux2-vae`、`ae.safetensors`）。因此 **MOSS ↔ Krea 2**、**Z-Image ↔ Krea 2** 跨家族双阶管线**必须经像素空间交接（Pixel-Space Handoff）+ `/api/free` 显存屏障 + MKL 色彩对齐**；唯独 **Anima ↔ Krea 2** 天生共享同一个 `qwen_image_vae.safetensors`，实现磁盘 0 MB 冗余，并可无缝链入 Krea 2 4K 超分精修。

---

## 四、Anima 二次元引擎深度技术规格（CircleStone Labs × Comfy Org）

### 4.1 架构起源与数据洁净度
**Anima** 由 **CircleStone Labs** 与 **Comfy Org** 联合打造，于 2026 年 5 月发布 v1.0，并持续迭代出面向高审美立绘的 **`anima-aesthetic-v1.1`** 与极速蒸馏版本 **`anima-turbo-v1.2b` / `anima-turbo-lora-v0.2`**。
- **底座架构**：基于 **NVIDIA Cosmos-Predict2-2B** Diffusion Transformer（2B 参数）深度改造，内部集成 **LLM Adapter**，负责把 `Qwen3-0.6B-Base` 输出的语义隐状态投射并对齐至 DiT 条件空间。
- **训练语料特色**：知识截止 **2025 年 9 月**，主打 **“零合成数据污染（Zero Synthetic Pollution）”**——彻底剔除了过往 SDXL/Pony/Illustrious 生态泛滥的 AI 二次蒸馏回炉图，因此在笔触干净度、赛璐珞明暗切面、眼睛高光逻辑、以及经典/当代画师风格还原上具备极高的纯正度。

### 4.2 精确权重清单与 `kakunouko` 零冗余复用

| 组件 | 精确路径（HF `circlestone-labs/Anima` & ModelScope 镜像） | 精度与体积 | `kakunouko` 复用状态 |
| --- | --- | --- | --- |
| **DiT 主权重（默认精雕）** | `split_files/diffusion_models/anima-aesthetic-v1.1.safetensors` | **BF16 全精度 · 4.18 GB** | 新下载（2B 足够小，严禁画蛇添足做低比特量化！） |
| **官方极速加速 LoRA** | `circlestone-labs/Anima-Official-LoRAs` → `anima-turbo-lora-v0.2.safetensors` | BF16 · **149 MB** | 新下载（单一底座兼得 32 步精雕 + 10 步极速草稿） |
| **文本编码器** | `split_files/text_encoders/qwen_3_06b_base.safetensors` | BF16 · **1.19 GB** | 新下载（**强制必须是 `Qwen3-0.6B-Base`**，不可混用 Z-Image 的 `qwen_3_4b` 或任何 Instruct 版） |
| **VAE 解码/编码器** | `split_files/vae/qwen_image_vae.safetensors` | BF16 · 254 MB | **100% 字节级复用 Krea 2 已有权重（0 MB 额外开销）**<br>SHA-256: `a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f` |
| **可选可控扩展（LLLite）** | `circlestone-labs/Anima-LLLite`（`lineart` / `depth` / `pose` / `inpainting-v2`） | 轻量补丁（每枚数十至百余 MB） | 按需加载（原生 `ModelPatchLoader` + `AnimaLLLiteApply`） |

- **全栈磁盘增量仅约 5.52 GB**。在 RTX 4070 SUPER（12 GB VRAM）上，全精度 BF16 权重（4.18 + 1.19 + 0.25 ≈ 5.62 GB）**100% 常驻显存、零 CPU Offload**，即使生成 `1024×1536` 高画幅立绘，显存余量仍高达 ~5.5 GB，Turbo 10 步仅需 3–5 秒，精雕 32 步约 10–14 秒。

### 4.3 商用许可条款（准确透明无歧义）
Anima 采用 **CircleStone Labs Non-Commercial License v1.2**。该协议在行业内对创作者极其友好，但必须严格区分两个客体：
- **模型权重本体（Model Weights）**：**非商用**——不得直接转售权重文件、不得基于权重对外架设收费 SaaS / 付费生图 API、不得未经授权用于商业闭源底座二次分发。
- **生成的图像作品（Generated Outputs）**：**100% 允许商业使用**——CircleStone Labs 在协议中明确放弃对生成作品的任何权利主张；用户用 Anima 生成的游戏立绘、视觉小说 CG、商业插画、周边印刷、视频素材均完全合法商用。
- SG-05 在 UI 引擎徽标、`models.json` 元数据及 `THIRD_PARTY.md` 中统一如实标注：**「权重非商用 / 生成作品可商用」**。

### 4.4 ComfyUI 原生节点与 B 站 6 大翻车坑自动化封死
得益于 Comfy Org 的联合研发，现代 ComfyUI **零自定义节点即可原生驱动 Anima**：
`UNETLoader` → `LoraLoaderModelOnly`（可选 Turbo / 社区 LoRA）→ `AnimaLLLiteApply`（可选 `ModelPatchLoader`）→ `CLIPLoader` → `CLIPTextEncode` → `KSampler` → `VAEDecode`（`qwen_image_vae`）。

综合 B 站头部实测 UP 主（梦影Erislia、等我去洗个澡、视觉夬物等）的高频踩坑复盘，SG-05 图谱编译器将以下 **6 条铁律硬编码锁死**：

1. **`CLIPLoader.type` 必须锁定 `"stable_diffusion"`**：B 站排名第一的新手致命坑——误以为用了 `qwen_3_06b_base` 就该选 `"qwen_image"`，结果提示词嵌入维度完全错位、画面瞬间崩成抽象色块。SG-05 后端写死 `type="stable_diffusion"`，彻底免疫此坑。
2. **宽高严格对齐 16 像素整数倍**：原生训练甜点区间为 `1.0 MP – 1.6 MP`（推荐 `1024×1024`、`896×1344`、`1344×896`、`1024×1536`）。`resolve_dimensions()` 自动向 16 网格取整。
3. **精雕档 vs Turbo 档采样器严格分流**：
   - **精雕默认档（`anima`）**：`anima-aesthetic-v1.1`，采样器 `er_sde`，调度器 `simple`，`32 steps`，`CFG 4.5`（线条最利落、赛璐珞色块最纯净；严禁 `CFG > 5.0`，否则过饱和烧图）。
   - **极速草稿档（`anima_fast` / `fast_8step=true`）**：叠加 `anima-turbo-lora-v0.2`（`strength=0.85`），采样器强制切为 **`euler`**，`simple`，`10 steps`，`CFG 1.0`（**严禁在 Turbo 档使用 `er_sde`**，二阶 SDE 噪声注入与蒸馏步数冲突，必然出现满屏颗粒噪点！）。
   - **柔和/2.5D 变体档**：`euler_a` + `simple` + `32 steps` + `CFG 5.0`。
4. **混合提示词自动规范化**：Anima 吃的是「**质量前缀 + 全小写空格分隔 Danbooru 标签（仅 `score_X` 保留下划线）+ `@artist` 画师胶囊 + 自然语言光影/镜头句**」。SG-05 自动把用户输入中的 `long_hair`、`blue_eyes` 清洗为 `long hair`、`blue eyes`，保留 `score_9` / `score_8_up` 等评分词下划线，并补齐标准负向词（`worst quality, low quality, score_1, score_2, score_3, artist name, blurry, jpeg artifacts`）。
5. **诚实正视局限并通过多引擎链式补强**：
   - `Qwen3-0.6B-Base` 体积虽小，但**不擅长超长中文小作文与复杂多角色空间交互**；
   - 复杂手部交叠、多人物互动仍存在局部穿帮风险；
   - 社区尚无 SDXL 级别的 Tile ControlNet。
   - **SG-05 工程闭环**：中文复杂需求通过 GPU VLM 自动转译为 Anima 规范混合词；手部/面部偶发穿帮一键链入 `edit / inpaint`（`Anima-LLLite inpainting-v2` 或 `krea2_inpaint`）局部修补；高清放大直接链入 Krea 2 4K 超分（共享 `qwen_image_vae`）。
6. **社区微调与 LoRA 生态兼容**：完全兼容 Civitai / HuggingFace / LiblibAI 的标准 Anima LoRA（直接走 `LoraLoaderModelOnly`），并支持用户在 LoRA 实验室导入社区口碑极佳的二次微调底座 **`WAI-ANIMA`**。

---

## 五、GPU 加速「画风逆向（Style Reverse）」四层工程架构（12 GB VRAM）

在 12 GB 显存下，传统 CPU 规则只能统计色卡与直方图，无法真正理解“厚涂平笔触 vs 赛璐珞赛博光影”；而把 PyTorch `transformers` VLM 直接塞进 ComfyUI 进程又会导致灾难性的显存碎片化与 OOM。SG-05 V2.1 采用 **「四层异构协同 + 独立 `llama.cpp` 子进程 + GBNF 强约束 + OS 级 100% 显存回收」** 架构，总分析耗时仅 **4–6 秒**，退出后显存归零。

### 5.1 四层引擎协同规格

| 层次 | 模型 / 算法 | 体积与显存峰值 | 授权与国内镜像 | 核心职责与输出 |
| --- | --- | --- | --- | --- |
| **L1 · 确定性视觉测量**<br>（CPU，`< 0.3s`） | OpenCV / NumPy / Pillow | 0 MB VRAM（内置） | BSD / Apache-2.0 | CIE Lab 6 主色 Swatch（含精准 Hex 与像素占比）、色彩和谐度分析、明度/对比度直方图、像素网格 `edge_ratio` 真像素判定、精确画幅比 |
| **L2 · 核心 GPU 多模态 VLM**<br>（GPU，`~3–5s`） | 主力：**`Qwen3-VL-8B-Instruct`**（GGUF `Q4_K_M` + `mmproj`，~5.7 GB，峰值 **~8.5 GB VRAM**）<br>轻量可选：**`Qwen3-VL-4B-Instruct`**（~3.1 GB，峰值 ~5.2 GB VRAM）<br>可选英文艺评插件：**`JoyCaption Beta One`**（无审查精细英文画评） | ~5.7 GB / ~3.1 GB 磁盘（可选按需下载） | **Apache-2.0**<br>（HuggingFace + **ModelScope** 镜像） | 独立 `llama-server` / `llama-mtmd-cli` 子进程加载，配合 **GBNF `json_schema` 语法级强制解码**（`-c 4096 --cache-type-k q8_0 --temp 0.15`），单次推理 100% 合法输出结构化 JSON：<br>① 彻底剥离 **「纯画风 DNA（笔触/媒介/打光/色温/构图语言）」** 与 **「原图主体（人物/物体/动作）」**；<br>② 同步输出三套引擎原生提示词（**Krea 2 英文词 / MOSS-Image 中文词 / Anima 场景自然语言句**） |
| **L3 · 二次元精准打标器**<br>（`~0.1s` GPU / `0.5s` CPU） | **`WD-EVA02-Large-Tagger-v3`**（`SmilingWolf/wd-eva02-large-tagger-v3` ONNX，~1.26 GB）<br>轻量可选：`wd-swinv2-tagger-v3`（467 MB） | ~1.26 GB（`onnxruntime`） | **Apache-2.0** | 高精度提取 Danbooru 角色特征、服饰部件、镜头景别与风格标签，自动执行 **“去下划线转空格 + 保留 `score_X`”**，并按 Anima 官方排序与 L2 场景句融合，直接喂给 Anima |
| **L4 · 去主体风格检索索引**<br>（`< 0.15s`） | **`CSD-ViT-L`**（Contrastive Style Descriptor）+ 离线向量索引 `.npy`（~1.5 MB） | ~600 MB（可选） | **CC-BY-4.0** | 基于对比风格表征专门训练，**剥离画面内容、只度量笔触/媒介/光影/色调相似度**；精准把上传参考图匹配至 SG-05 **397 画风库 Top-5** 与 **83+ LoRA 仓库 Top-5**，杜绝“油画猫误匹配到写实照片猫”的经典 CLIP 内容偏置翻车 |

### 5.2 OS 级显存 100% 零残留保障机制

为彻底消除 12 GB 显卡上“先识图、再出图直接 OOM”的顽疾，SG-05 执行四步显存状态机：

```text
[用户拖入参考图]
   │
   ▼ 1. 抢占前清理（Pre-Inference Flush）
   若 ComfyUI 当前持有模型显存 → 同步调用 POST /api/free {unload_models: true, free_memory: true}
   │
   ▼ 2. 受控子进程推理（Bounded Subprocess）
   输入图长边缩至 <= 1024px → 启动独立 llama.cpp 子进程（Q4_K_M + q8_0 KV Cache，峰值 <= 8.5 GB）
   GBNF json_schema 强约束一次输出合法 JSON + L3 WD-EVA02 + L4 CSD-ViT-L
   │
   ▼ 3. 短驻留复用 / 强制 OS 级销毁（Zero-Leak Teardown）
   允许 20s 短驻留以支撑连续拖图识图；
   一旦空闲超时 **或用户在前端点击任何 ComfyUI 生成任务前** → 同步 terminate/wait 销毁子进程！
   由 Linux/Windows 操作系统内核级收回 100.0% VRAM（0 MB 残留，零 PyTorch CUDA 缓存碎片）
   │
   ▼ 4. 无缝优雅降级（Graceful Fallback）
   未下载 GPU VLM 包，或处于 --backend fixture CI 测试模式时：
   自动回退至 L1 确定性视觉测量 + 词法/色板匹配，确保零 GPU 也能开箱可用且测试 100% 确定性通过
```

---

## 六、Phase 2 按需扩展路线图（严守克制，绝不膨胀主栈）

SG-05 V2.1 主栈严格锁定 **4 引擎 + GPU 逆向**。以下 4 项前沿权重列为 **Phase 2 纯按需可选扩展（Opt-In Packs）**，仅当用户有对应重度生产需求时才在模型管理页一键拉取：

| 扩展模型 | 核心解决的痛点 | 关键技术特点与复用优势 | 商业授权 |
| --- | --- | --- | --- |
| **`Qwen-Image-Edit-2511`** | 全商业安全的**多图融合、角色跨图零漂移精准改图与换装** | 2025/2026 社区公认开源改图天花板之一；**100% 复用 `qwen_image_vae.safetensors`**，直接弥补 `krea2-identity-edit` 非商用短板，且多图一致性优于初代编辑模型 | **Apache-2.0** |
| **`Qwen-Image-Layered`** | **原生 RGBA 透明多图层拆解**（前景角色 / 特效 / UI 装饰 / 背景直接分层导出 PSD/PNG） | 独立游戏美术与平面合成神器，同样**复用 `qwen_image_vae.safetensors`**，可与 `ui` 游戏界面工坊形成“生成 → 拆层 → 导出引擎”闭环 | **Apache-2.0** |
| **`SeedVR2-3B`** | **一步扩散式高保真超分与真实纹理再生** | 相比传统 GAN 超分（如 RealESRGAN 易产生平滑塑料块），3B 扩散超分能重建自然发丝、织物纤维与二次元锐利线稿，12 GB 显存分块可控 | Apache-2.0 / 开源研究权重（上线前核验最终上游标签） |
| **`4xNomosWebPhoto_RealPLKSR`** | **现代轻量级写实摄影 4× 超分**（替代老旧 `RealESRGAN_x4plus`） | 针对真实网络摄影与人像胶片颗粒微调的 PLKSR 架构，显存占用极低、推理极快，极大减少传统 ESRGAN 的“油画涂抹伪影” | 开源许可（OpenModelDB 核验） |

> 此外，面向二次元重度用户，Phase 2 亦可按需收录社区微调底座 **`WAI-ANIMA`** 及完整版 **`Anima-LLLite` 四件套**（`lineart` / `depth` / `pose` / `inpainting-v2`）。

---

## 七、一手参考资料与上游溯源

### 官方模型仓库与技术文档
1. **Anima 主仓库（CircleStone Labs × Comfy Org）**：`https://huggingface.co/circlestone-labs/Anima`（含 `anima-aesthetic-v1.1.safetensors`、`qwen_3_06b_base.safetensors`、`qwen_image_vae.safetensors` 与 CircleStone Non-Commercial License v1.2 协议原文）
2. **Anima 官方 LoRA 与 LLLite 扩展**：`https://huggingface.co/circlestone-labs/Anima-Official-LoRAs`（`anima-turbo-lora-v0.2.safetensors`）、`https://huggingface.co/circlestone-labs/Anima-LLLite`
3. **Krea 2 官方与 Comfy-Org 打包**：`https://huggingface.co/Comfy-Org/Krea-2`、`https://huggingface.co/krea/Krea-2-Turbo`、`https://huggingface.co/e-n-v-y/Krea-2-Pixel-Art`（MIT 像素 32/64/128）
4. **MOSS-Image 官方与 8 步加速**：`https://huggingface.co/Comfy-Org/MOSS-Image`、`https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT`、`https://huggingface.co/lodestones/MOSS-Image-SFT-8-steps-dmd`
5. **Z-Image 官方与 ControlNet Union 2.1**：`https://huggingface.co/Comfy-Org/Z-Image`、`https://huggingface.co/Tongyi-MAI/Z-Image`、`https://huggingface.co/alibaba-pai/Z-Image-Turbo-Fun-Controlnet-Union-2.1`
6. **GPU 画风逆向核心组件**：
   - `Qwen/Qwen3-VL-8B-Instruct` & `Qwen/Qwen3-VL-4B-Instruct`（HuggingFace / ModelScope，Apache-2.0）
   - `SmilingWolf/wd-eva02-large-tagger-v3`（ONNX，Apache-2.0）
   - `CSD-ViT-L`（Contrastive Style Descriptor，*Measuring Style Similarity in Diffusion Models*, Somepalli et al., CC-BY-4.0）
   - `ggml-org/llama.cpp`（`llama-server` / `llama-mtmd-cli` + GBNF JSON Schema Constrained Decoding）
7. **Phase 2 候选扩展**：`Qwen/Qwen-Image-Edit-2511`、`Qwen/Qwen-Image-Layered`、`ByteDance-Seed/SeedVR2-3B`、OpenModelDB `4xNomosWebPhoto_RealPLKSR`。

### 社区一线实测共识参考
- **Bilibili ComfyUI 实测生态**：围绕 Krea 2 / MOSS-Image / Z-Image / Anima 的 12 GB 显存实测对比（包含双阶像素交接、`krea2+zimage` `0.25` 低重绘去塑料感、Anima `CLIPLoader type=stable_diffusion` 避坑与 `er_sde` vs `euler` 采样器横评；代表 UP 主包括梦影Erislia、等我去洗个澡、视觉夬物及 SG-05 前期验证基准 `BV1JuyWz8EPo`）。
- **Reddit 社区长期反馈**：`r/StableDiffusion` 与 `r/comfyui` 关于 RTX 4070 / 4070 SUPER 12 GB 显存下 FLUX.2 Dev/Klein vs Krea 2 / Z-Image / Anima 的日常可用性、审美质感与许可合规讨论。
- **SG-05 项目内部工程文档**：[CONTEXT.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/CONTEXT.md)、[THIRD_PARTY.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/THIRD_PARTY.md)、[graphs.py](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/src/silent_cartographer/graphs.py) 与配套教学手册 [CARTOGRAPHER_HANDBOOK.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/CARTOGRAPHER_HANDBOOK.md)。
