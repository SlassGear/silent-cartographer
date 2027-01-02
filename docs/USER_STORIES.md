# SG-05 安静制图机（The Silent Cartographer）V2.1 — 7 大端到端实战用户故事（USER_STORIES）

> **阅读指南**：本文档用 7 个高度还原真实生产现场的端到端故事（**US-1 ~ US-7**），完整串联安静制图机 V2.1 的全部核心能力：48 套精选配方与 `@variant`、397 视觉画风图鉴、Anima 2B 纯正二次元、零痛 LoRA 3 槽效果器踏板与 4 格强度试纸、GPU 画风逆向、真像素精灵与游戏 UI 九宫格套件、角色四视图/动作迁移资产管线，以及遮罩零漂移局部重绘与 7 域 QA 自动质检闭环。
>
> 每则故事均提供**桌面端逐步点击路径**与**100% 校验等价的 CLI 命令**（对齐 [cli.py](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/src/silent_cartographer/cli.py)），同时揭秘底层引擎路由、12 GB 显存安全法则与 7 域 QA 验收门禁（对齐 [QA_SPEC.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/QA_SPEC.md)）。

---

## 全景索引：7 大故事与能力矩阵

| 故事编号 | 典型角色 | 核心场景 | 关键能力与引擎组合 | 对应 QA 验收域 |
| --- | --- | --- | --- | --- |
| **US-1** | 零美术基础独立开发者 | 30 秒盲选出概念图并固化项目配方 | 48 精选配方 `@variant` + 397 视觉画风甲板 + `×2` 多图盲选 + 存为「我的预设」 | `concept_style` + Pre-Render Lint |
| **US-2** | 二次元独立视觉小说作者 | 二次元立绘从极速草稿到 4K 商用交付 | `Anima`（Turbo 10 步 → Base 32 步）+ `@artist` + Danbooru/自然语言混写 + `Krea 2` 4K 超分 | `concept_style` (Anima 16px) + `upscale` |
| **US-3** | 同人画师 / 美术技术爱好者 | 零痛 LoRA 混搭、预算平衡与精细标定 | 3 槽效果器踏板 + 预算条自动平衡 + 自动路由 + 4 格 Strength Strip + Civitai 导入 | Pre-Render Lint (`<= 1.55`) |
| **US-4** | 策划 / 独立游戏制作人 | 看到参考图一键「借画风换主体」 | GPU 画风逆向（Qwen3-VL + WD-EVA02 + Lab 色板）+ Keep 勾选 + 3 大出口 | `reverse` 12 图门禁 + `concept_style` |
| **US-5** | 独立像素/RPG 个人开发者 | 真像素 64×64 精灵 + 中文游戏 UI 整屏与九宫格套件 | `krea2_pixel`（硬二值透明 + `PixelImage`）+ `ui_screen` / `ui_kit` 九宫格拉伸与单件重做 | `pixel_art` + `ui_kit` |
| **US-6** | 游戏美术总监 | 角色概念原画 → 四视图 → 动作迁移全管线 | 项目画风锁定 + 拖拽串联 `sheet` + `pose`（`zimage_pose+krea2`）+ 交接 SG-01 / SG-04 | `character_sheet` + `concept_style` |
| **US-7** | 技术美术（TA）/ AI Agent | 遮罩局部重绘零漂移 + 批处理自动质检修复闭环 | `krea2_inpaint` / `anima_inpaint` + 100% 放大镜双图对比 + `batch` + `qa-gate` & `apply-fix` | `edit_inpaint` + `qa-gate report` |

---

## US-1：零美术基础独立开发者 30 秒出概念图

### 1. 角色画像与痛点
- **人物**：林远，单人独立游戏程序员，正在为 Steam 页面准备一组「浮空海港奇幻世界观」主视觉概念图，配备一台家用 RTX 4070 SUPER（12 GB 显存）。
- **核心痛点**：不懂油画笔触、打光和相机术语；以前用传统开源 WebUI 每次要背一长串英文魔咒、挑十几个陌生参数，出图总是“塑料 3D 网红脸”；更头疼的是，好不容易抽到一张满意的风格，下一次换场景又完全复现不出来。

### 2. 起点与成品目标
- **起点**：只有一句中文脑洞——“暴雨将至的海边悬崖灯塔，一名披着褪色红斗篷的制图学徒站在石桥上望向浮空圣城”。
- **成品目标**：30 秒内产出 2 张候选 16:9 概念图盲选其一，并把这套“中文构图 + 史诗厚涂”参数一键存为「我的预设」，供后续 10 张 Steam 宣传图统一复用。

### 3. 端到端精准操作步骤

#### Desktop UI 操作路径
1. 打开安静制图机，默认停留在 **「创作 → 概念图」** 且右上角为 **「简洁」** 视图（不暴露复杂底层参数）。
2. 点击左侧配方区 **「画风预设」** 栏打开 **「画风图鉴与精雕配方库」** 弹窗：
   - 切到 **「48 精雕配方」** 页签，点击分类筛选或情绪色块（如「史诗电影」）；
   - 找到 **`史诗奇幻概念原画`（`concept-epic-keyframe`）**，点击卡片内的极速变体胶囊（`@fast-krea2`）并点 **「套用此配方」**；
   - 如想探索更细分的画风，也可切到 **「397 画风图鉴」** 页签，通过搜索或 12 分类直观选图，点击卡片上的「试示例词」快速体验。
3. 回到主画室，在 **「想要什么画面？」** 输入框粘贴中文描述，并在下方操作栏把出图数量切到 **`×2`**（一次生成两张不同种子的候选图）。
4. 点击 **「生成」**；15–20 秒后右侧 **「作品」** 列表出现 2 张图。
5. 在右侧历史卡片间点击切换盲选，给更喜欢的一张点亮 **★ 收藏**；若想对比两张细节，点击另一张卡片上的 **「对比」** 图标在舞台拖动 A/B 分割线。
6. 选中定稿作品，点击画风预设区旁的 **「存为我的预设」**，命名为「海港浮空城主视觉」。以后随时在「画风与配方库 → 我的预设」中一键呼出。

#### 等价 CLI 命令
```bash
# 1) 查看 48 精选配方并解析 @fast-krea2 变体参数
silent-cartographer presets list --category game-concept --json
silent-cartographer presets resolve concept-epic-keyframe@fast-krea2 --json

# 2) 用精选配方 + 5 轨导演积木快速生成两张不同种子的候选图（×2 盲选）
silent-cartographer gen \
  --preset concept-epic-keyframe@fast-krea2 \
  --blocks med_oil_impasto,light_volumetric_rays,cam_epic_wide \
  --aspect 16:9 \
  --prompt "A weathered coastal basalt cliff lighthouse before a storm, a lone cartographer apprentice in a faded crimson cloak standing on a narrow stone bridge gazing toward a floating citadel" \
  --prompt-zh "暴雨将至的海边玄武岩悬崖灯塔，一名披褪色红斗篷的制图学徒站在狭窄石桥上望向浮空圣城" \
  --seed 101 -o ./out/concept_take1.png --json

silent-cartographer gen \
  --preset concept-epic-keyframe@fast-krea2 \
  --blocks med_oil_impasto,light_volumetric_rays,cam_epic_wide \
  --aspect 16:9 \
  --prompt "A weathered coastal basalt cliff lighthouse before a storm, a lone cartographer apprentice in a faded crimson cloak standing on a narrow stone bridge gazing toward a floating citadel" \
  --prompt-zh "暴雨将至的海边玄武岩悬崖灯塔，一名披褪色红斗篷的制图学徒站在狭窄石桥上望向浮空圣城" \
  --seed 202 -o ./out/concept_take2.png --json
```

### 4. 幕后引擎与配方机制揭秘
- **为什么 30 秒不翻车**：`concept-epic-keyframe` 默认绑定 `moss` / `moss+krea2` 管线以吃透中文长构图，而内联变体 `@fast-krea2` 将管线无损切到 **Krea 2 Turbo（8 步，`CFG 1.0`，`euler / simple`）**，单张 16:9 在 12 GB 显卡上仅需数秒即可出片，适合盲选构图。
- **纯净画风 DNA 隔离**：V2.1 的 397 画风库已完成 `schema_version = 2` 净化（`0 / 397` 主体泄漏），原本混在风格词里的“银发少女/固定建筑”全部剥离到独立 `example_subject` 字段，保证套用任何画风都不会把不想要的人物强行塞进你的海港场景。
- **显存安全**：`×2` 连续抽卡复用常驻显存的模型权重，不反复卸载；切换不同引擎前自动发 `/api/free` 清空 VRAM，稳守 `< 12 GB`。

### 5. QA 验收指标与避坑提示
- **目标门禁（`concept_style` 域）**：
  - `total_score >= 90.0`（S/A 级）、`0 fatal_issues`；
  - Laplacian 锐度方差 `>= 70.0`（避免失焦发糊）；
  - 25% 缩略图剪影 Otsu 分离度 `>= 0.22`（保证在 Steam 商店小缩略图里依然一眼看清主体）；
  - 角落水印异常比 `<= 3.2×`（零署名/水印污染）。
- **避坑提示**：如果后续切到「工坊」视图叠加 5 轨视觉积木，每条轨道选 1–2 块即可；若同时选了互斥积木（如 `pal_monochrome_ink` 与 `pal_neon_cyber`），系统会亮起冲突守卫条，直接点「自动清理冲突」即可。

### 6. 成品流转与下一步串联
- 点亮右侧定稿卡片的 **图钉（锁定项目画风）**，底部状态栏会显示「项目画风已锁定」，随后新建场景图都能一键参考这张图的配色与笔触；
- 将定稿直接拖到顶部 **「加工 → 放大」** 标签走 `sr4x_krea2_4k` 导出 4K Steam 商店头图，或交付给 **SG-04 Shot Rail** 做分镜动态转场。

---

## US-2：纯正二次元角色立绘从草图到 4K 交付

### 1. 角色画像与痛点
- **人物**：苏浅，独立视觉小说（AVG）主美兼剧本，需要在一周内产出 6 名核心角色的高清赛璐珞立绘与 CG 封面，并将成品用于 Steam 付费发行。
- **核心痛点**：通用写实/泛用大模型画二次元总是带“厚涂 2.5D 油腻感”或歪斜五官，缺少日本新番动画的清爽线条与赛璐珞通透暗部；同时又非常在意**商业发行版权合规**，不敢乱用协议模糊的社区模型。

### 2. 起点与成品目标
- **起点**：角色设定稿文字（“戴黄铜单边眼镜的银灰发女观测员，海军蓝学院短斗篷，手持展开星图，黄昏天文台窗光”）。
- **成品目标**：先用 **Anima Turbo 10 步** 快速抽定姿势与表情 → 同种子切换 **Anima Base 32 步精雕** 锁定锐利赛璐珞线稿 → 一键链入 **Krea 2 4K 无损超分** 输出 3500px+ 印刷级立绘，且全程符合商用发行合规要求。

### 3. 端到端精准操作步骤

#### Desktop UI 操作路径
1. 打开 **「画风与配方库 → 48 精选配方」**，筛选 **Anima 二次元** 分类（内置 8 套专属二次元精选配方）。
2. 选择 **`现代动画赛璐珞`（`anima-modern-cel`）**，先点卡片内的 **`@fast-turbo`** 极速变体胶囊，点击 **「应用配方」**。
   - 左侧引擎自动切为 **「Anima 二次元专精」**，并清晰展示许可徽标：**「生成图可商用 · 权重非商用」**。
3. 切至右上角 **「工坊」** 视图，在 LoRA 效果器区下方的 **`@artist` 画师风格胶囊栏** 输入可选画师或风格标签（支持回车生成多个胶囊，随时点 `×` 剔除）。
4. 在提示词框使用 Anima 推荐的 **Danbooru 标签 + 自然语言混写**（标签全小写、用空格代替下划线，如 `1girl, solo, silver grey hair, monocle` + 英文光影自然句），画幅选 **`2:3`（`832×1248`，满足 16px 对齐）**，选择 **`×2`** 点击 **「生成」**，数秒出 2 张草稿。
5. 选中姿势和表情最完美的一张草稿，点击历史卡片上的 **「回载配方」**（同步锁回该张图的随机种子 `seed`）。
6. 在高级设置中关闭 **「更快出图」**（即从 `anima_fast` 10 步 Turbo 切回 `anima` 32 步 Base 精雕，`er_sde / simple`，`CFG 4.5`），点击 **「生成」** 输出极致洁净的赛璐珞成品。
7. 精雕图满意后，点击舞台下方 **「用这张图继续 → 放大」**（或直接把历史卡片拖到顶部 **「放大」** 标签），选择 **`放大到 4K，补细节`（`sr4x_krea2_4k`）**，目标像素设 `12`（12 MP ≈ 4K），点击 **「生成」** 并 **「导出 PNG」**。

#### 等价 CLI 命令
```bash
# Step 1: Anima Turbo 10 步极速试构图（自动挂载 anima-turbo-lora-v0.2 + euler/simple + CFG 1.0）
silent-cartographer gen \
  --pipeline anima \
  --preset anima-modern-cel@fast-turbo \
  --fast-8step \
  --aspect 2:3 \
  --prompt "masterpiece, best quality, score_9, 1girl, solo, long silver grey hair, brass monocle, dark navy academic short cloak, holding an open star chart, standing beside an arched observatory window at twilight, warm amber lantern light on left cheek, clean anime cel shading, crisp dark-brown lineart" \
  --seed 2027 -o ./out/observer_draft.png --json

# Step 2: 同种子切回 Anima Base 32 步精雕（不传 --fast-8step，自动走 er_sde/simple + CFG 4.5）
silent-cartographer gen \
  --pipeline anima \
  --preset anima-modern-cel \
  --aspect 2:3 \
  --prompt "masterpiece, best quality, score_9, 1girl, solo, long silver grey hair, brass monocle, dark navy academic short cloak, holding an open star chart, standing beside an arched observatory window at twilight, warm amber lantern light on left cheek, clean anime cel shading, crisp dark-brown lineart" \
  --seed 2027 -o ./out/observer_base.png --json

# Step 3: 链入 Krea 2 4K 无损放大（共享 qwen_image_vae，自动开启 Tiled VAE 512/64 + MKL ColorMatch）
silent-cartographer upscale \
  --pipeline sr4x_krea2_4k \
  --source ./out/observer_base.png \
  --target-mp 12 \
  --prompt "clean anime cel shading portrait of silver-haired observatory scholar with brass monocle and star chart, crisp lineart, luminous colors" \
  -o ./out/observer_4k_delivery.png --json
```

### 4. 幕后引擎与配方机制揭秘
- **全精度 BF16 稳驻 12 GB**：Anima（Cosmos-Predict2-2B DiT，`4.18 GB`）+ `qwen_3_06b_base`（`1.19 GB`）+ **直接复用 Krea 2 的 `qwen_image_vae.safetensors`（0 MB 重复下载）**，全精度总显存仅 ~6 GB。
- **内置 5 条硬防呆铁律**：图谱编译器强制锁定 `CLIPLoader(type="stable_diffusion")`、宽高自动吸附至 **16px 整数倍**、Turbo 档硬锁 `euler / simple + CFG 1.0`（防止误用 `er_sde` 产生雪花噪点）、Base 档硬锁 `CFG <= 4.5`（防止烧黑线条），并自动把误写的 `long_hair` 下划线清洗为空格。
- **商用合规透明标注**：Anima 权重遵循 CircleStone Non-Commercial v1.2（**权重本身不可转售或搭建收费托管服务**），但官方明确放弃对输出图像的版权主张——**生成的游戏立绘、CG 与周边插画可 100% 用于商业游戏发行**。UI 与 `THIRD_PARTY.md` 均清晰标注「生成图可商用 · 权重非商用」。

### 5. QA 验收指标与避坑提示
- **Anima 专属 QA 验收（`concept_style` + `upscale`）**：
  - 必须通过 `anima_aligned_16 == true`（未 16px 对齐触发 `-15.0 fatal`）；
  - 4K 放大后必须满足 `sharpness_gain >= 1.15`、MKL Lab 色偏 `ΔE <= 6.5`、分块接缝比 `tile_seam_ratio <= 1.8`，且 `>= 4 MP` 自动开启 `Tiled VAE (512/64)`。
- **避坑提示**：切忌在 Anima 原生阶段硬拉 `2048×3072` 分辨率（超过 1.8 MP 易产生双头/多人重影），正确做法永远是「Anima `1.0–1.5 MP` 定稿 → Krea 2 `sr4x_krea2_4k` 放大」。

### 6. 成品流转与下一步串联
- 立绘定稿后可直接拖到 **「加工 → 局部修改」**（选 `anima_inpaint`）微调手部或替换差分表情（开心/惊讶/严肃，用于 AVG 对话立绘差分），或导出透明背景进入 Godot / Ren'Py / Unity。

---

## US-3：零痛 LoRA 混搭与精细标定

### 1. 角色画像与痛点
- **人物**：周凯，资深技术美术与风格探索者，经常需要把刚从 Civitai 或 HuggingFace 淘到的「复古绘本笔触 LoRA」与「胶片柔光 LoRA」混搭进 Krea 2 或 MOSS 管线。
- **核心痛点**：以前下载 `.safetensors` 要手动辨认属于哪个底座、自己记触发词、每次试权重 0.4 / 0.7 / 1.0 都要手动改三次数字跑三次图；多挂两个 LoRA 就因为权重总和超标导致画面出现彩条和过曝；而且担心下到夹带 pickle 恶意代码的 `.ckpt / .pt` 文件。

### 2. 起点与成品目标
- **起点**：一个 Civitai LoRA 链接（需要私有 API Token 授权下载）+ 商店里的两枚不同用途 LoRA。
- **成品目标**：安全导入并审计权重 → 放进 **3 槽效果器踏板**（主画风 + 主体格式 + 光影微调）→ 用 **预算条一键自动平衡** 压回安全红线 → 用 **4 格 Strength Strip 试纸** 一次看清 `0.0 / 0.5 / 0.8 / 1.1` 效果并一键点选最佳甜点值。

### 3. 端到端精准操作步骤

#### Desktop UI 操作路径
1. 点击顶部右侧 **「LoRA 与模型」** 标签，进入 **「LoRA 商店」** 子页：
   - 点右上角 **「Civitai Token」** 抽屉按钮，填入个人 Civitai API Key 并保存（落盘权限 `0600`，界面永不回显明文）；
   - 切到 **「URL 导入」** 子页，粘贴 Civitai / HuggingFace / ModelScope 链接 → 点 **「解析链接」** 预览文件大小、后缀安全审计与自动识别的引擎家族 → 点 **「下载并安装」**（仅放行 `.safetensors`，遇到 `.ckpt/.pkl/.pt` 直接拒绝）。
2. 在 **「本地库」** 中，也可以直接把本地 `.safetensors` 文件拖入页面高亮区完成导入。点击两枚目标 LoRA 卡片上的 **「使用」** 按钮，它们会自动挂载回主画室。
3. 回到主画室，切换右上角为 **「工坊」** 视图，左侧展开 **3 槽 LoRA 效果器踏板**：
   - **槽位 1 · 主画风（Look）**：复古水粉画风 LoRA（初始 `0.85`）；
   - **槽位 2 · 主体格式（Format）**：角色构图/像素格式 LoRA（初始 `0.80`）；
   - **槽位 3 · 光影微调（Modifier）**：柔和胶片辉光 LoRA（初始 `0.45`）。
4. 此时顶部 **预算条（Budget Meter）** 亮起琥珀/红灯警示（同家族总和 `2.10 > 1.55` 过烤风险），点击旁边的 **「自动平衡」** 按钮，系统按阻尼公式自动将三槽平滑缩放至安全甜点区（总和 `<= 1.35`）。
5. 打开踏板顶部的 **「自动匹配引擎（Auto-Route）」** 开关：即使当前配方原本选的是 `MOSS`，系统也会在下栏显示提示条并自动路由/双阶桥接到与所选 LoRA 匹配的引擎，彻底杜绝“挂了 LoRA 却根本没生效”。
6. 对主画风 LoRA 不确定最优强度时，点击该槽位的 **「强度四连对比」** 按钮：舞台区立即展开 **4 格 Strength Strip（`0.00 / 0.50 / 0.80 / 1.10`）** 同种子四连对比图。直接点击最顺眼的那一格（例如「锁定强度 0.80」），滑块自动回填并关闭试纸，点击 **「生成」** 出成品。

#### 等价 CLI 命令
```bash
# 1) 配置 Civitai API Token（0600 落盘，状态查询绝不回显明文）
silent-cartographer loras token --set "YOUR_CIVITAI_TOKEN" --json
silent-cartographer loras token --json

# 2) 解析并安全下载远程 LoRA，或从官方注册表一键安装
silent-cartographer loras resolve-url "https://huggingface.co/example/retro-gouache-krea2/resolve/main/retro_gouache.safetensors" --json
silent-cartographer loras install-url "https://huggingface.co/example/retro-gouache-krea2/resolve/main/retro_gouache.safetensors" --family krea2 --strength 0.80 --trigger "rgouache" --json
silent-cartographer loras install-registry civ_3071944_krea2_sworcery --json

# 3) 检查同家族多 LoRA 权重预算与自动阻尼平衡建议
silent-cartographer loras budget \
  --lora "retro_gouache.safetensors:0.85:rgouache:krea2" \
  --lora "civ_3071944_krea2_3499462.safetensors:0.80:SwSwrcStl:krea2" \
  --lora "warm_film_glow.safetensors:0.45::krea2" --json

# 4) 跑 4 格同种子强度试纸（0.0 / 0.5 / 0.8 / 1.1）标定甜点值
silent-cartographer loras strength-sweep <LORA_ID> \
  --prompt "an autumn hillside windmill beside a stone creek at dusk" \
  --strengths 0.0,0.5,0.8,1.1 --seed 4242 --json

# 5) 启用 --auto-route 用平衡后的权重组合正式生成
silent-cartographer gen \
  --auto-route \
  --lora "retro_gouache.safetensors:0.65:rgouache:krea2" \
  --lora "civ_3071944_krea2_3499462.safetensors:0.45:SwSwrcStl:krea2" \
  --lora "warm_film_glow.safetensors:0.25::krea2" \
  --prompt "an autumn hillside windmill beside a stone creek at dusk, quiet painterly light" \
  --seed 4242 -o ./out/lora_mix_final.png --json
```

### 4. 幕后引擎与配方机制揭秘
- **触发词自动挂载与自动剥离**：每枚 LoRA 的触发词由 `LoraPedalboard` 与编译器按槽位单独注入（而非直接污染用户手写框），卸掉 LoRA 后触发词立即清零，杜绝残留词污染下一轮创作。
- **架构头部自动审计**：`lora_lab.py` 读取 `.safetensors` 文件头张量键名自动判别目标家族（`krea2 / moss / zimage / anima`），在双阶管线中严格按阶段隔离注入；蒸馏加速 LoRA（如 `8steps_dmd` / `anima-turbo-lora-v0.2`）单独记账，不挤占 `<= 1.55` 风格总预算。
- **商用/水印红线过滤**：注册表 87 条 LoRA 均标注 `commercial_ok` 与 `watermark_risk`，无商用出图许可或高水印风险条目绝不会混入默认 48 套精选配方。

### 5. QA 验收指标与避坑提示
- **生成前 Linter 硬门禁（`qa-gate lint`）**：
  - 同家族非蒸馏 LoRA 权重和 `> 1.55` 触发 `lora_weight_budget_exceeded`（`-10` 分），`> 1.65` 扣 `-20` 分，附一键修复 `loras.autoBalance`；
  - 跨家族 LoRA 未开 `--auto-route` 触发 `cross_family_lora_unrouted`（`-10` 分），附 `pipeline.switch`；
  - 同时加载互斥编辑 LoRA（`identity_edit_v2` + `general_edit_v2`）直接 `fatal (-40)` 阻断。
- **避坑提示**：切忌在同一个引擎阶段叠加两枚互相冲突的主画风 LoRA（例如强赛博 3D + 写意水墨），应遵循「1 枚主画风 + 1 枚主体/格式 + 1 枚低权重光影微调（`0.25–0.45`）」。

### 6. 成品流转与下一步串联
- 标定好完美 LoRA 组合与强度后，点击 **「存为我的预设」** 将整组踏板配置连同权重固化为团队可复用配方，下次一键加载。

---

## US-4：GPU 画风逆向「借画风换主体」

### 1. 角色画像与痛点
- **人物**：陈默，独立游戏世界观策划。他在美术调研中收集到一张 90 年代手绘水粉动画风的黄昏车站截图，非常迷恋它的赭金配冷灰绿色彩与干笔纸纹，想用**完全相同的画风**画自己项目的主角——“站在海港电线杆上的黄铜发条猫头鹰”。
- **核心痛点**：用传统反推工具（Interrogator）反推出来的提示词把原图里的“穿红裙的少女、电车、车站站牌”和画风搅在一起，直接拿去生图还是画出原图少女；手动删词又常常误删真正决定画风的媒介与光影词。

### 2. 起点与成品目标
- **起点**：任意一张参考图（本地 PNG/JPG/WebP，或项目历史作品）。
- **成品目标**：6 秒内完成 4 层 GPU 视觉逆向 → 剔除多余杂色、取消勾选「保留原主体」→ 注入新主体并从 **3 大出口** 灵活出图（进画室微调 / 立即生成 ×2 / 走 Krea 2 Style Ref 零样本风格迁移）。

### 3. 端到端精准操作步骤

#### Desktop UI 操作路径
1. 把本地参考图直接拖到顶部导航栏右侧的 **「画风逆向」** 标签（或点击进入「画风逆向」后点「选择参考图」/ 从下方近期作品条点选）。
2. 在顶部选择分析引擎档位（默认 **`Qwen3-VL-4B 极速`**，显存更紧张或无 GPU 时可选 **`仅 CPU 快速模式`**），等待 4–6 秒完成四层解析：
   - **主色板色块**：展示 CIE Lab 提取的 6 个主色块与 Hex 占比，点击任意不想要的杂色色块即可将其**划除剔除**；
   - **画风 DNA 胶囊**：清晰拆分为媒介、光影明暗、和谐色系、WD-EVA02 规范标签，以及 CSD-ViT-L 匹配出的 **397 画风 Top-5** 与 **匹配 LoRA Top-5**。
3. 在右侧 **「保留基因（Keep）」** 勾选区：
   - 保持勾选：`保留配色`、`保留媒介画风`、`保留光影明暗`、`保留镜头构图`、`保留画幅比例`；
   - **取消勾选：`保留原主体`**。
4. 在策略卡片选择 **`借画风换主体（★ 推荐）`**，目标引擎保持 **`自动推荐`**（或指定 `Krea 2` / `Anima`），在新主体输入框填入：“站在雨后海港灯塔电线杆上的黄铜发条猫头鹰，暖色钨丝提灯微光”。
5. 根据工作习惯点击底部 **3 大出口按钮** 之一：
   - **出口 1 · 「送入工坊精修」**：把编译好的双语提示词、推荐画风与引擎带回主画室，便于再叠导演积木或 LoRA；
   - **出口 2 · 「立即生成 ×2」**：一步直达画室并立刻跑 2 张候选图盲选；
   - **出口 3 · 「用 Krea 2 Style Ref 风格迁移」**：把原图作为视觉 Style Reference 自动切入 **「风格参考（`krea2_style_ref`）」** 模式，直接从像素级笔触做零样本迁移。

#### 等价 CLI 命令
```bash
# Step 1: GPU 四层画风逆向分析（Qwen3-VL-4B + WD-EVA02 + Lab 色板 + 397/LoRA 匹配）
silent-cartographer reverse analyze ./refs/90s_gouache_station.png \
  --vlm-profile qwen3_vl_4b --json

# Step 2: 勾选 Keep 基因并剔除原主体（--drop subject），编译「借画风换主体」配方
silent-cartographer reverse compile ./refs/90s_gouache_station.png \
  --strategy fresh_twist \
  --drop subject \
  --subject "a brass-and-wood clockwork owl perched on a rain-damp coastal lighthouse telegraph post, warm tungsten lantern glow" \
  --subject-zh "站在雨后海港灯塔电线杆上的黄铜发条猫头鹰，暖色钨丝提灯微光" \
  --engine krea2 --json

# Step 3（出口 3 等价）: 直接走 Krea 2 Style Reference 零样本风格迁移
silent-cartographer style-transfer \
  --pipeline krea2_style_ref \
  --source ./refs/90s_gouache_station.png \
  --ref-boost 0.85 \
  --prompt "a brass-and-wood clockwork owl perched on a rain-damp coastal lighthouse telegraph post, warm tungsten lantern glow" \
  --seed 77 -o ./out/owl_style_ref.png --json
```

### 4. 幕后引擎与配方机制揭秘
- **四层协同拆解**：L1（CIE Lab 聚类 + 像素边缘密度检测）→ L2（`Qwen3-VL` 严格以 JSON Schema 将「原图主体」与「纯画风 DNA」物理分栏输出）→ L3（`WD-EVA02-Large-Tagger-v3` 产出空格规范二次元标签）→ L4（`CSD-ViT-L` 内容无关画风向量检索 397 画风与 87 LoRA）。
- **OS 级 0 MB 显存残留铁律**：进入逆向前先向 ComfyUI 发 `/api/free` 卸空模型；`Qwen3-VL` 运行在独立受控 `llama.cpp` 子进程内，解析完毕或触发任何生图前**同步销毁子进程**，操作系统内核 100% 回收全部显存，绝不与 PyTorch CUDA Allocator 争抢 12 GB 空间。

### 5. QA 验收指标与避坑提示
- **逆向质量门禁（`qa-gate check-reverse`）**：12 图多画风基准 GPU 均分 `>= 90.0`（Zero-GPU CPU 兜底 `>= 82.0`），确保色板精确度、引擎自动路由、Top-5 画风召回与主体剥离纯净度全部达标；出口 3 风格迁移在 `concept_style` 域下校验 Lab 色域响应 `delta_pct >= 6%` 且无色崩。
- **避坑提示**：如果发现生成图仍然隐约带着原图背景轮廓，说明原图构图锁定太强——可取消勾选「保留镜头构图」，或把 `style-transfer` 的 `--ref-boost` 从 `0.85` 回调到 `0.65`。

### 6. 成品流转与下一步串联
- 借画风生成出满意的主角图后，若需要多张同画风角色/道具，直接在历史卡片点 **「锁定项目画风」** 或将逆向生成的画室配方存为 **「我的预设」**，即可让整个团队统一产出同画风素材。

---

## US-5：游戏精品资产双绝——64×64 真像素精灵 + 中文游戏 UI 整屏与九宫格套件

### 1. 角色画像与痛点
- **人物**：阿哲，正在用 Godot 4 制作一款暗黑奇幻像素风 RPG 的独立开发者。他同时需要两类硬核游戏资产：**可直接导入引擎的 64×64 透明底像素角色精灵**，以及**带清晰中文标题的主界面与可无损拉伸的九宫格 UI 切件套件**。
- **核心痛点**：普通 AI 画出的所谓“像素图”本质是模糊伪像素（mixel）、边缘全是半透明毛边、色数高达上千色，放进引擎放大立刻发糊；而画游戏 UI 时，汉字不是鬼画符就是按钮切出来无法九宫格拉伸，悬停/按下四态还对不齐会抖动 1 像素。

### 2. 起点与成品目标
- **起点**：角色设定（“二头身暗黑魔导小魔王，绯红弯角与破损黑披风”）与 UI 风格描述（“暗黑东方玄幻青铜仓库界面，做旧青铜铆钉边框，深蓝宝石底色”）。
- **成品目标**：
  1. 产出 `64×64` 原生真像素 PNG（硬二值 Alpha、色数 `<= 24`、无半透明毛边）；
  2. 先用 `ui_screen` 定调带清晰中文“仓库”“强化”“返回”的整屏视觉 → 一键链入 `ui_kit` 产出 7 件可无损拉伸九宫格切件（按钮带 4 态零漂移）+ 透明底道具像素图标集，导出完整文件夹直进 Godot。

### 3. 端到端精准操作步骤

#### Desktop UI 操作路径
**A. 64×64 真像素精灵锻造**
1. 点击顶部 **「创作 → 像素图」**，在 **「画风预设」** 选 **`64px 真像素 Q 版精灵`（`pixel-64-chibi-sprite`）**。
2. 确认参数：像素格数 **`64`**、最多用几种颜色 **`24`**、勾选 **`去掉背景`**（硬二值透明抠图）。
3. 输入描述：“二头身暗黑魔导小魔王，绯红弯角、破损高领黑披风、手持星芒法杖，1px 纯黑清晰外轮廓，零抗锯齿”，点击 **「生成」**。
4. 舞台自动使用 **`PixelImage` 整数倍最近邻缩放** 渲染（无模糊插值），可点击 **`100% / 200%`** 放大镜检查每颗像素，点击 **「导出 PNG」** 拿到原生 `64×64` 透明精灵。

**B. 中文游戏 UI 整屏 → 九宫格切件套件 → 像素道具图标**
1. 点击顶部 **「创作 → UI 设计」**，在 **「要做什么」** 选 **`整张界面`（`ui_screen`）**，画风选 **`手绘`**（或 **`像素`**）。
2. 描述框写明界面分区并用引号精确括出需要出现的汉字：“暗黑东方奇幻仓库界面，做旧青铜铆钉边框，深蓝宝石底色，顶部标题“仓库”，左侧道具格，右侧鎏金按钮写着“强化”“拆解”“返回””，点击 **「生成」** 定好整体美术与配色。
3. 点击舞台下方 **「沿用这张图的风格，做一套切件」**（自动切换至 **`切件套装`（`ui_kit`）** 并挂上刚才的整屏图作为风格参考），勾选所需 7 件套（`面板 / 标题牌 / 按钮 / 页签 / 物品格 / 关闭按钮 / 进度条框`），点击 **「生成」**。
4. 舞台自动切入 **`切件（KitView）`** 实时交互验收台：
   - 拖动 **「拉宽」「拉高」** 滑块实时验证每个部件的 CSS `border-image-slice` 九宫格无损拉伸（四角锁定、中间平直延展）；
   - 点击按钮的 **「普通 / 悬停 / 按下 / 禁用」** 4 态标签确认外轮廓零抖动；
   - 若某一件（例如「按钮」）不满意，直接点该部件右上角的 **「重做」** 仅重画单件而不动其余 6 件。
5. 点击 **「导出文件夹」** 一次性导出全部 PNG 切片、4 态图与 `ui_kit.json` 九宫格边距清单；如需配套物品图标，将「要做什么」切至 **`像素图标`（`ui_icons`）**，每行写一个中文物品名即可批量出透明图标。

#### 等价 CLI 命令
```bash
# 1) 64x64 真像素透明精灵（自动挂载 k2-pixel64 + 网格吸附 + 限色量化 + ToonOut 硬边抠图）
silent-cartographer pixel \
  --pipeline krea2_pixel \
  --preset pixel-64-chibi-sprite \
  --pixel-grid 64 \
  --max-colors 24 \
  --prompt "k2-pixel64, game-ready pixel art sprite of a chibi dark-fantasy demon mage, curved crimson horns, tattered high-collared black cloak, crisp 1px black outline, zero anti-aliasing, centered" \
  --seed 64 -o ./exports/demon_mage_64.png --json

# 2) 中文游戏 UI 整屏定调（自动走 Apache-2.0 MOSS-Image 清晰渲染中文）
silent-cartographer ui \
  --make screen --look painted --aspect 16:9 \
  --prompt-zh "暗黑东方奇幻仓库界面，做旧青铜铆钉边框，深蓝宝石底色，顶部标题“仓库”，右侧鎏金按钮写着“强化”“拆解”“返回”" \
  -o ./exports/ui_screen_bronze.png --json

# 3) 链入整屏配色生成 7 件九宫格切件套装并导出含 ui_kit.json 的完整文件夹
silent-cartographer ui \
  --make kit --look painted \
  --source ./exports/ui_screen_bronze.png \
  --parts panel,title,button,tab,slot,close,bar \
  --prompt-zh "做旧青铜铆钉与深蓝宝石质感，四角鎏金卷草装饰，四边笔直可拉伸纯段" \
  --export-dir ./exports/bronze_ui_kit --json

# 4) 仅重做套件中的 button 单件（其余 6 件原封不动）
silent-cartographer ui \
  --from-kit ./exports/bronze_ui_kit \
  --parts button \
  --prompt-zh "更立体的青铜倒角矩形按钮，深蓝底面" \
  --export-dir ./exports/bronze_ui_kit --json

# 5) 批量生成中文像素道具图标（含中文时自动路由至 MOSS + MOSS Pixel Art）
silent-cartographer ui \
  --make icons \
  --items "破晓铁剑" --items "猩红生命药水" --items "古铜地牢钥匙" \
  --prompt-zh "暗黑奇幻青铜与红宝石配色" \
  --export-dir ./exports/rpg_icons --json
```

### 4. 幕后引擎与配方机制揭秘
- **真像素确定性网格锁**：`krea2_pixel` 自动加载 MIT 商用许可的 `k2-pixel32/64/128` 权重，后处理执行单点网格吸附 → 限色调色板量化 → **ToonOut 硬二值透明抠图**，彻底消除伪像素与半透明灰边。
- **UI 套件工程级保障**：全链路采用 **Apache-2.0 可商用 MOSS-Image**；单部件在纯绿/洋红平底上独立绘制、左右镜像对称并程序化计算 `9-slice` 裁切边距；按钮 `normal / hover / pressed / disabled` 4 态由同一张定稿纯程序化明度/色彩派生，**Alpha 轮廓 100.0% 重合零抖动**；`ui_icons` 检测到中文词条时自动路由 MOSS-Image 防止 Krea 2 产生乱码。

### 5. QA 验收指标与避坑提示
- **`pixel_art` 域硬门禁**：`edge_ratio >= 2.0`、`dirty_pct <= 12.0%`、`nn_mae <= 6.5`、`semi_transparent_pixels == 0`、`unique_colors <= max_colors`、贴边裁切 `<= 1.0%`、孤立 1px 噪点 `<= 0.5%`（超标时 QA 抽屉提供一键 `pixel.regrid` / `pixel.requantize` 无重渲染即时修复）。
- **`ui_kit` 域硬门禁**：`ui_report.issues == []`、4 态 Alpha 差异像素 `== 0`、绿/品红溢色残留 `<= 1.5%`、`ui_screen` 中文局部 WCAG 对比度 `>= 3.5:1`。
- **避坑提示**：画像素精灵不要在提示词里写 `glowing bloom / soft gradient / shallow depth of field`（会破坏硬边）；画 UI 九宫格时若某部件提示“固定大小”，点单件「重做」并在描述中补充“四边保留笔直均匀直边”。

### 6. 成品流转与下一步串联
- 导出的 `ui_kit.json` 内含各切片精确的 `left / right / top / bottom` 九宫格边距，可直接映射为 Godot `NinePatchRect` 或 Unity `Sprite Border`；像素精灵可直接拖入引擎图集或交由 **SG-01 Rift Frame** 进行像素帧动画拆解。

---

## US-6：游戏美术总监角色概念到四视图与动作资产管线

### 1. 角色画像与痛点
- **人物**：林岚，一款动作 RPG 团队的美术总监。她需要先敲定主角「灰烬猎手」的概念原画，再产出给 3D 建模师用的标准四视图（头像 + 正/侧/背），同时还要给市场与动画组输出 3 张指定战斗姿势的宣传图。
- **核心痛点**：概念图交给外包或 AI 转三视图时，正面和背面服装完全对不上（背面变成一团黑）；而且换成战斗大动作后，画风和角色配色立刻漂移，导致项目美术风格分裂。

### 2. 起点与成品目标
- **起点**：角色设定简报 + 1 张武术动作参考照片。
- **成品目标**：在同一个项目内零跳转完成「概念原画定稿 → 项目画风锁定 → 拖拽生成 `2000×1200` 自动切分四视图 → 拖拽复用动作骨架生成同画风战斗姿态图」，并打包交接给 **SG-01 Rift Frame** 与 **SG-04 Shot Rail**。

### 3. 端到端精准操作步骤

#### Desktop UI 操作路径
1. 在顶部新建项目「灰烬猎手角色管线」，进入 **「创作 → 概念图」**，选用 **`灰烬挽歌哥特美学`（`concept-gothic-ashen`）**，写出包含**材质粗糙度分级**与**背面三锚点**（脊柱银扣、不对称分叉下摆、长靴后绑带）的主角描述，点击 **「生成」** 定稿角色概念图。
2. 在右侧 **「作品」** 栏点击概念定稿卡片上的 **图钉图标（锁定项目画风）**，底部状态栏亮起「画风已锁定」，作为整个项目的一致性基准。
3. **拖拽串联四视图**：直接按住概念定稿卡片，拖到顶部 **「加工 → 角色设定图」** 标签松手（自动设为参考角色图）。
   - 若为**商业交付项目**，方式选 **`四视图专用模型`（`krea2_quadview`）**；若仅为个人非商用设定探索，可选 `krea2_identity_sheet`（UI 会明确标示许可提示）。
   - 确认高级设置里 **`理解原图的精细度（grounding_px）= 0`**（防止把概念图的复杂背景带入纯白四视图），补充说明写明“平光无阴影、纯白背景、保留背面菱形银扣与分叉斗篷”，点击 **「生成」**。
   - 舞台切到 **「四个角度」** 视图，自动展示切分好的 `头像 / 正面 / 侧面 / 背面` 4 张独立高清单图，可直接导出给 3D 建模师。
4. **拖拽串联动作迁移**：将动作参考照片拖入 **「加工 → 姿势」** 标签的参考图框，方式选 **`跟随动作，再上画风`（`zimage_pose+krea2`）**，跟随姿势强度设为 **`0.85`**，复用概念图的核心身份词与已锁定的画风预设，点击 **「生成」**。

#### 等价 CLI 命令
```bash
# Step 1: 生成主角概念原画定稿
silent-cartographer gen \
  --project ashen-hunter \
  --preset concept-gothic-ashen \
  --aspect 2:3 \
  --prompt "Full-body character concept of an ashen hunter, silver braided hair, matte charcoal wool coat with brushed silver shoulder clasp, asymmetric split cloak tails, laced dark leather boots, soft overcast studio light" \
  --seed 512 -o ./pipeline/01_concept.png --json

# Step 2: 从概念图生成 2000x1200 四视图设定表并自动切分 portrait/front/side/back
silent-cartographer character-sheet \
  --project ashen-hunter \
  --pipeline krea2_quadview \
  --source ./pipeline/01_concept.png \
  --grounding-px 0 \
  --sheet-notes "pure flat light background, even inspection lighting, back view clearly showing spine silver clasp, asymmetric split cloak tails and laced boot backs" \
  --seed 512 -o ./pipeline/02_turnaround_sheet.png --json

# Step 3: 用 Z-Image Union 2.1 锁动作骨架 + Krea 2 施加同套概念画风（zimage_pose+krea2）
silent-cartographer pose \
  --project ashen-hunter \
  --pipeline zimage_pose+krea2 \
  --source ./refs/combat_lunge_pose.png \
  --control-strength 0.85 \
  --preset concept-gothic-ashen \
  --prompt "Dynamic combat lunge of the silver-haired ashen hunter in matte charcoal wool coat with brushed silver clasp and asymmetric split cloak tails, windswept ash embers" \
  --seed 512 -o ./pipeline/03_combat_pose.png --json
```

### 4. 幕后引擎与配方机制揭秘
- **四视图 `grounding_px = 0` 与自动切图**：将 `grounding_px` 设为 `0` 可阻断视觉语义把原图背景带进四视图，保证纯白/浅灰底洁净；后端自动检测 4 等分区并切出独立 `portrait / front / side / back` PNG。
- **跨引擎动作风格化（`zimage_pose+krea2`）**：Pass 1 由 **Apache-2.0 Z-Image Union ControlNet 2.1**（`ModelPatchLoader` + `AuraFlow shift=3.0`）精准锁死复杂人体骨骼与透视 → 像素空间无损落盘并执行 `/api/free` 清空显存 → Pass 2 交由 **Krea 2** 施加史诗概念原画笔触与光影，兼得精准解剖结构与统一画风。
- **商业合规提醒**：涉及商业发行项目时，四视图优先选 `krea2_quadview`，改图选 Apache-2.0 的 `moss_edit`，避开个人非商用的 `krea2_identity_sheet` / `krea2_edit_v2`。

### 5. QA 验收指标与避坑提示
- **`character_sheet` 域硬门禁**：
  - 画幅比 `w / h >= 1.30`（默认 `2000×1200`）；
  - 必须检出完整 4 面板（缺 1 面板即 `-10.0 fatal`）；
  - 正/侧/背全身 3 面板头顶-脚底基线偏差 `<= 4.5%`；
  - 纯白/纯浅灰背景洁净度 `>= 92%`；
  - 4 面板前景主色直方图 Bhattacharyya 相似度 `>= 0.78`（防止换角度就变色）。
- **避坑提示**：概念图与四视图之间严禁做同义词替换（例如把 `silver hair` 改成 `white hair` 或把 `charcoal coat` 改成 `black jacket`），保持 Layer 2 身份词逐字一致。

### 6. 成品流转与下一步串联
- 导出的四视图单张切片（`portrait / front / side / back`）直接送入 **SG-01 Rift Frame** 进行角色参考绑定与绑定贴图预览；
- 定稿的动作姿态关键帧直接导入 **SG-04 Shot Rail** 作为视频分镜首尾帧，确保从概念原画到动态宣传片的美术语言 100% 统一。

---

## US-7：技术美术 / AI Agent 局部重绘零漂移与批处理自动质检闭环

### 1. 角色画像与痛点
- **人物**：韩旭，项目组技术美术（TA），同时正在把安静制图机接入团队的 CI/Agent 自动化管线。日常工作包含两类高频硬任务：① 对已经定稿的商业立绘/场景做**极精细的局部修手/换装**（要求蒙版外像素绝对不漂移、接缝看不出拼贴痕）；② 用 CLI 批量跑 20 条资产提示词，并由脚本自动跑 **7 域 QA 门禁** 与 **自动修复重跑**。
- **核心痛点**：很多重绘工具一修手就把整张脸和背景重新编解码糊一遍；批处理出完几十张图后，人工逐张放大检查像素毛边、水印和过曝极其耗时。

### 2. 起点与成品目标
- **起点**：1 张手部略有穿帮的定稿图（支持写实/原画 `krea2_inpaint` 或二次元 `anima_inpaint`），以及一份包含 20 行资产描述的 `prompts.txt`。
- **成品目标**：完成零漂移局部重绘并通过舞台 **100% 像素放大镜 + A/B 对比滑块** 逐像素验伤；同时建立一条无人值守的 `lint → batch → qa → apply-fix` 自动化质检闭环。

### 3. 端到端精准操作步骤

#### Desktop UI 操作路径（交互式局部重绘 + QA 一键修复）
1. 将待修复图片拖入顶部 **「加工 → 局部修改」** 标签，舞台自动切到 **「涂抹（MaskCanvas）」** 视图。
2. 在蒙版工具栏：
   - 点击 **`2×`** 放大镜靠近待修手部，微调 **笔刷大小** 与 **羽化（Feather，建议 12–20）**，精确涂抹出右手区域（支持 **`Ctrl+Z`** 撤销、`反转` 遮罩、`擦除` 修边）；
   - 方式按画风选择 **`只重画涂抹的地方`（`krea2_inpaint`）** 或二次元专属 **`Anima 二次元局部重绘`（`anima_inpaint`）**（商业整图换装则选 `moss_edit`）。
3. 在「要改成什么样？」中先声明不变区再描写修改区：“Keep face, lighting and background unchanged; refine only the right hand holding the brass lantern with five natural anatomically proportioned fingers and realistic shadow contact”，点击 **「生成」**。
4. 结果出来后：
   - 切到舞台 **「前后对比」** 拖动 A/B 分割线确认蒙版外丝毫未变；
   - 切回 **「结果」** 并点击工具栏 **「缩放 → 100% / 200%」**（支持按住拖拽平移）检查蒙版接缝与手指细节；
   - 点击工具栏上的 **`QA 分数徽标`** 打开 **7 域 QA 质检抽屉**：查看总分等级（S/A/B/C）、4 维柱状分、`outside_mae` 与 `seam_gradient_ratio` 指标；如果出现任何告警（如接缝梯度偏高或配方 LoRA 过载），直接点击建议卡旁的 **「一键应用修复」**，配方自动修补完毕，立刻重生成。

#### 等价 CLI 命令（含 AI Agent 自动化质检闭环）
```bash
# 1) 0-GPU 生成前 Linter 静态拦截（检查 16px 对齐、CFG 红线、LoRA 预算、冲突积木）
silent-cartographer qa-gate lint --recipe-json ./recipes/inpaint_job.json --json

# 2) 若 Linter 或 QA 返回 fix_action，直接机器自动修补配方
silent-cartographer qa-gate apply-fix \
  --recipe-json ./recipes/inpaint_job.json \
  --fix-json '{"op":"inpaint.featherMask","params":{"feather_px":16}}' --json

# 3) 精准遮罩局部重绘（原画/写实用 krea2_inpaint；二次元用 anima_inpaint）
silent-cartographer inpaint \
  --pipeline krea2_inpaint \
  --source ./out/hero_src.png \
  --mask ./out/hand_mask.png \
  --prompt "Keep face, clothing and background unchanged; refine only the right hand holding a brass lantern with five anatomically proportioned fingers" \
  --seed 88 -o ./out/hero_fixed.png --json

# 二次元局部修手等价命令：
silent-cartographer inpaint \
  --pipeline anima_inpaint \
  --source ./out/observer_base.png \
  --mask ./out/anime_hand_mask.png \
  --prompt "masterpiece, score_9, clean anime cel shading, slender hand holding open star chart with five clean fingers, crisp dark-brown lineart" \
  --seed 88 -o ./out/observer_hand_fixed.png --json

# 4) 针对局部重绘结果执行 edit_inpaint 域 100 分制客观质检（未过线自动退出码 1）
silent-cartographer qa ./out/hero_fixed.png \
  --mode edit --pipeline krea2_inpaint \
  --reference ./out/hero_src.png --mask ./out/hand_mask.png --json

# 5) 批量生成 20 条资产提示词 + 全库发版总分门禁巡检
silent-cartographer batch \
  --prompts-file ./batches/props_20.txt \
  --mode concept --preset concept-epic-keyframe@fast-krea2 --json

silent-cartographer qa-gate report --json
```

### 4. 幕后引擎与配方机制揭秘
- **未遮罩区像素零漂移原理**：`krea2_inpaint` 与 `anima_inpaint`（挂载原生 `anima-lllite-inpainting-v2.safetensors`）在蒙版外保持原始像素融合回贴，辅以可调羽化过渡，从根源消除多次 VAE 重编码造成的整体发糊和色偏。
- **三端机械对等与机器可执行修复**：桌面端 `QaDrawer` 的每一条「一键修复」按钮、CLI 的 `qa-gate apply-fix`、以及 Agent 调用的 JSON-RPC `qa.applyFix` 共享同一套机器可执行 `fix_action` 契约（如 `recipe.patch`、`loras.autoBalance`、`pixel.regrid`、`inpaint.featherMask`、`ui.redoPart`），零人工翻译误差。

### 5. QA 验收指标与避坑提示
- **`edit_inpaint` 域硬门禁**：
  - 未遮罩区偏移 **`outside_mae <= 8.0`**（标杆 `<= 2.0`；超过 `12.0` 直接触发 `inpaint_outside_drift` `fatal -20`）；
  - 遮罩边界接缝梯度比 **`seam_gradient_ratio <= 2.2`**（超过 `3.2` 触发 `fatal`，附 `inpaint.featherMask` 一键修复）；
  - 遮罩内有效变化 **`inside_delta_mae >= 4.0`**（低于 `4.0` 告警 `inpaint_no_effect`，提示遮罩过小或提示词未生效）。
- **避坑提示**：涂抹修手时，蒙版范围应略大于手部外沿 10–15% 并开启 `12–20px` 羽化，给手指重新生长留足空间；若只涂死在旧畸形手指内部，模型无法纠正手指朝向。

### 6. 成品流转与下一步串联
- 通过 `qa --json`（退出码 `0` 且 `release_gate_passed == true`）的批量成品可直接由 CI 归档入库或推送至美术审片队列；不达标的条目根据 `fix_actions` 自动打补丁重跑一次，真正实现从单兵手绘到团队工业化资产生产的闭环。

---

## 延伸阅读

- **日常图文使用说明书**：[USER_MANUAL.md](./USER_MANUAL.md)（含 6 张真实 V2.1 中文界面配图、快捷键速查表与模块导航）
- **深度学习与提示词/LoRA 实战宝典**：[CARTOGRAPHER_HANDBOOK.md](./CARTOGRAPHER_HANDBOOK.md)（四大引擎参数铁律、15 组 Bad vs Good 提示词与 12 条翻车排错表）
- **7 域机器强制质检规范**：[QA_SPEC.md](./QA_SPEC.md) 与 [QA_REPORT.md](./QA_REPORT.md)
