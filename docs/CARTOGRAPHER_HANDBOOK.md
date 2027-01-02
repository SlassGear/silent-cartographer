# 安静制图机（The Silent Cartographer）V2.1 完整学习与实战手册

> **写给谁看？**
> - **零美术基础的新手**：直接从 **卷一** 读起，30 分钟内就能选对引擎、看懂 LoRA、用 397 视觉画风图鉴 + 48 套精雕配方 + 5 轨大白话积木稳定出好图，并用「GPU 画风逆向」一键借别人的画风画自己的角色。
> - **独立游戏美术 / 概念设计师 / ComfyUI 工程师**：重点精读 **卷二、卷三、卷四**，吃透四大引擎底层采样与 12 GB 显存安全铁律、「去形容词物理描写法」、15 组正反对照提示词、以及多 LoRA 叠加阻尼与商稿合规排雷。
> - **想了解为什么选这 4 个引擎、为何跳过 FLUX.2？** 请参阅配套调研报告：[MODEL_SURVEY_2027.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/MODEL_SURVEY_2027.md)。

---

# 卷一 · 零美术基础 30 分钟上手指南

如果你从来没学过素描、色彩构成或摄影打光，也不用背任何英文专业术语。安静制图机（SG-05）把所有复杂的 AI 参数都翻译成了“看图就能选”的直观工具。按下面 4 步走，半小时就能脱离“瞎抽卡”。

## 1.1 四大引擎一张决策树：一句话选对引擎

安静制图机内置 **4 大专精引擎**（以及它们组合而成的双阶联合作战模式），每一台都是 12 GB 显存下的赛道冠军。遇到想画的画面，顺着下面这张决策树往下走 3 秒钟即可拍板：

```text
你想画什么画面？
 ├── 纯正日系二次元 / 新番赛璐珞 / 手游立绘 / 轻小说插画
 │     └── 选 【Anima】
 │           ├─ 快速试构图/抽姿势 → Anima 极速档（10步，数秒出图）
 │           └─ 正式精雕成品     → Anima 精雕档（32步，线条最干净）
 │
 ├── 东亚自然写实人像 / 日常胶片摄影 / 彻底不要 AI 塑料脸
 │     └── 选 【Z-Image】
 │           └─ 需要按参考图固定人体动作 → 切到「姿态控制 (pose)」走 Z-Image Union 2.1
 │
 ├── 画面里要有清晰中文大字 / 复杂多主体中文长描述 / 游戏 UI 整屏与九宫格按钮
 │     └── 选 【MOSS-Image】
 │           ├─ 想既要中文超精准构图、又要大片光影质感 → 选双阶 【MOSS + Krea 2】
 │           └─ 做游戏界面/按钮/中文图标 → 切到「游戏 UI (ui)」模式
 │
 └── 高端概念原画 / 电影质感厚涂 / 拖图学画风 / 真像素精灵 / 角色四视图 / 4K 超分
       └── 选 【Krea 2】
             ├─ 觉得画面略带柔焦或轻微“塑料光泽” → 选双阶 【Krea 2 + Z-Image】（0.25 低重绘去塑料感）
             ├─ 要把参考图的画风直接套到新画面 → 切到「风格参考 (style)」
             └─ 要做游戏像素小人/道具 → 切到「像素锻造 (pixel)」
```

### 一句话速记卡片

| 引擎 | 一句话定位 | 中文直接写行不行？ | 新手最容易惊艳的场景 |
| --- | --- | --- | --- |
| **Krea 2** | **大片质感与多面手** | 写中文会自动走双语编译，英文最准 | 奇幻场景原画、暗黑哥特/科幻概念图、真像素 32/64/128、四视图 |
| **MOSS-Image** | **中文构图与游戏 UI 之王** | **原生中文最强**（支持 4,000 字级长描述） | 中文招牌街景、复杂多人构图、游戏主界面与九宫格套件、商稿改图 |
| **Z-Image** | **自然东亚人像与真实肌理** | **原生中文极好** | 毫无 AI 塑料感的自然写真、胶片街拍、给 Krea 2 做去塑料感精修 |
| **Anima** | **纯正 2D 日系二次元之王** | 写中文会自动转译为混合标签（也支持直接点选标签胶囊） | 新番动画截图、赛璐珞立绘、轻小说封面、同人/独立游戏二次元立绘 |

---

## 1.2 LoRA 是什么？3 分钟彻底搞懂（零数学版）

很多新手一看到“LoRA、权重 0.85、触发词”就头大。其实用生活中的东西类比，一秒就懂：

- **底座引擎（Krea 2 / MOSS / Z-Image / Anima）** ＝ 你的 **相机机身**（或一把电吉他）；
- **LoRA** ＝ 你拧上去的 **专用镜头 / 胶片滤镜**（或吉他脚下的 **效果器单块**）；
- **强度滑块（Strength）** ＝ 效果器上的 **旋钮拧多深**（`0.0` 是完全关闭，`1.0` 是全开）。

### 记住 3 个语义槽位，绝不乱堆

虽然进阶模式允许挂最多 5 枚 LoRA，但 **95% 的好图只需要 1–3 枚**，对应 3 个互不打架的语义槽位：

1. **槽位 1 · 画风与媒介（Style）**：决定“像什么画”——比如水彩插画、古风工笔、复古赛璐珞、像素网格（`k2-pixel64`）。**同一次出图只放 1 枚主导画风 LoRA**。
2. **槽位 2 · 角色与功能结构（Subject / Utility）**：决定“画谁”或“怎么画”——比如某位固定原创角色、四视图设定、或系统自动托管的 8 步加速 LoRA。
3. **槽位 3 · 质感与光影微调（Texture / Detail）**：决定“画面耐不耐看”——比如胶片颗粒、柔焦氛围、细节锐化，通常轻轻拧一点就够。

### 强度三档口诀：轻柔 / 均衡 / 浓郁

| 档位 | 推荐数值 | 听感/观感类比 | 适用场景 |
| --- | --- | --- | --- |
| **轻柔（Subtle）** | `0.35 – 0.50` | 给画面轻轻打一层氛围柔光 | 细节增强、轻微借一点画风笔触但不想改掉原本人脸与构图 |
| **均衡（Balanced）** | `0.65 – 0.85` | **黄金甜点区（默认首选）** | 绝大多数画风 LoRA 与角色 LoRA，风味鲜明且几乎不毁结构 |
| **浓郁（Strong）** | `0.95 – 1.15` | 重度风格滤镜全开 | 强几何/强风格化画风（如纯正像素 `k2-pixel`、厚重版画）；超过 `1.15` 需警惕画面崩坏 |

### 强度四连对比条：`0.0 / 0.5 / 0.8 / 1.1` 视觉变化规律

用同一句提示词、同一个种子（Seed），只拉动一枚画风 LoRA 的强度滑块，你会看到非常稳定的四阶段演变：

```text
强度 0.0（纯底座）       强度 0.5（轻柔染色）     强度 0.8（均衡甜点 ★）    强度 1.1（浓郁边界）
┌───────────────────┐  ┌───────────────────┐  ┌───────────────────┐  ┌───────────────────┐
│ 100% 遵循底座画风  │  │ 构图/五官保持原样  │  │ 笔触/配色/光影全面 │  │ 风格极致强烈，但   │
│ 构图稳定、细节中性  │→ │ 边缘与色调开始染上 │→ │ 切入目标画风，且手 │→ │ 易出现过饱和、线条 │
│ 无任何额外风格烙印  │  │ LoRA 的柔和风味    │  │ 部/透视依然稳健    │  │ 撕裂或主体被带跑偏 │
└───────────────────┘  └───────────────────┘  └───────────────────┘  └───────────────────┘
   [对照基准]             [微调润色用]           [90% 场景最佳停靠点]    [仅少数强风格/像素用]
```

> **新手铁律**：拿不准就先停在 **`0.75–0.80`**；如果画面已经出现“颜色发焦、边缘有重影、手指粘连”，**先往回调低 0.15**，比改十遍提示词都管用！

---

## 1.3 397 视觉画风图鉴 + 48 套精雕配方 + 5 轨大白话积木怎么搭

不懂美术术语没关系，SG-05 把画风选择做成了三层“看图点菜”系统：

### 第一步：逛「397 视觉画风图鉴」与顶部「48 套精雕配方」
SG-05 把 397 种经过实测净化的纯净画风（已剥离原模板中的主体污染，并逐条配齐地道中文与英文描述）整理进 **12 大直观分类**：
- `二次元赛璐珞` · `GPT 细腻 2.5D` · `MJ 概念原画` · `暗黑哥特/尼尔` · `科幻光泽/剑星` · `像素与 HD-2D`
- `东方仙侠/水墨` · `电影胶片写实` · `赛博庞克/机甲` · `油画/水彩/塔罗` · `游戏立绘/卡牌` · `人像光影/写真`

**怎么用最快？**
- 每个分类最顶部都置顶了 **「精选推荐配方」（全库共 48 套精雕配方，含 `@variant` 风格变体）**，卡片上直接标明视觉缩略图、最佳推荐引擎徽标（如 `Anima` / `MOSS+Krea2` / `Krea2` / `Pixel`）以及可选的 LoRA 联动。
- **新人 1 秒用法**：直接点选分类顶部的精选配方，把“示例主体”换成你想画的东西（比如把“银发剑士”换成“穿雨衣的橘猫侦探”），按下生成即可出成品。
- **老手探索用法**：往下滑动浏览同分类其余 30+ 种细分画风，对比笔触与色温微差；右侧历史图还可直接拖到任意模式标签页上链式精修。

### 第二步：用「5 轨大白话美术导演积木」精准微调画面
选完大画风后，如果想微调“镜头拉近一点”“改成黄昏逆光”“加一点雨雾胶片感”，不用绞尽脑汁写英文，直接点选 **5 轨彩色积木**：

| 轨道 | 大白话解决什么问题 | 常见积木示例 |
| --- | --- | --- |
| **轨 1 · 景别与构图** | 人物占多大、机位从哪拍 | 大特写、七分身立绘、低角度仰拍、电影宽银幕留白、对称中心构图 |
| **轨 2 · 光影与时段** | 光从哪边来、几点钟 | 黄金时刻侧逆光、雨夜霓虹反射、阴天柔和棚光、丁达尔窗光、戏剧强轮廓光 |
| **轨 3 · 色彩与氛围** | 整体冷暖与情绪基调 | 低饱和高级灰、暖金琥珀怀旧、冷青赛博夜色、高明度清透日系、暗黑低明度压迫 |
| **轨 4 · 媒介与笔触** | 像手绘、厚涂还是实拍 | 干净赛璐珞平涂、可见平笔油画厚涂、湿画法水彩晕染、35mm 柯达胶片、虚幻引擎 PBR |
| **轨 5 · 细节与材质** | 衣服皮肤和空气的质感 | 哑光吸光织物、细腻布料微纹理、柔和空气尘埃颗粒、自然肤质无油光、锐利 1px 像素描边 |

> **冲突守卫小贴士**：每条轨道尽量只选 **1–2 块彼此兼容的积木**。如果系统亮起冲突提示（例如同时点了「极简赛璐珞平涂」与「85mm 超写实胶片毛孔」），请保留更符合你目标引擎的那一块——互相打架的词只会让模型输出不伦不类的灰糊图。

---

## 1.4 GPU 画风逆向 3 步法：拖一张图，借走画风换掉主体

看到一张极其惊艳的参考图，想用**同样的画风、笔触和配色**，但把画面里的主角换成**你自己的原创角色或场景**？不需要猜它用了什么词，直接走 SG-05 的 **GPU 画风逆向 3 步法**（总耗时仅 4–6 秒）：

1. **第 1 步 · 拖图入池**：把任意参考图（插画、游戏截图、照片或历史作品）拖入「画风逆向」面板。后台会先通过 `/api/free` 清空显存，再启动独立 GPU 视觉引擎完成四层拆解，完成后立即 100% 归还显存。
2. **第 2 步 · 看懂 4 项拆解卡片**：
   - **色彩基因卡（L1）**：提取精确的 CIE Lab 6 主色色卡（带 Hex 色号与面积占比），并自动识别是否为真像素图（`edge_ratio`）；
   - **主体 vs 画风剥离卡（L2）**：`Qwen3-VL` 自动把画面干净拆成两栏——左侧是「原图主体（人/物/姿势）」，右侧是「纯画风 DNA（笔触/媒介/打光/镜头/色温）」；
   - **二次元精准标签卡（L3）**：`WD-EVA02-Large-Tagger-v3` 自动提取规范化的空格分隔 Danbooru 标签，直接适配 Anima；
   - **去主体画风匹配（L4）**：`CSD-ViT-L` 忽略内容、只比画风，为你列出库里最像的 **397 画风 Top-5** 与 **本地/仓库 LoRA Top-5**。
3. **第 3 步 · 勾选 `Keep` 借画风换主体**：
   - 在拆解卡片上，**勾选保留（Keep）**：`笔触媒介`、`光影氛围`、`6 主色基调`、`推荐风格 LoRA`；
   - **取消勾选（Drop）**：`原图人物/物体主体`、`原图特定背景地标`；
   - 在主体输入框填入你的新主角（如“穿藏青斗篷的少年制图师，手持黄铜六分仪”），系统自动按你选的目标引擎（Krea 2 英文 / MOSS 中文 / Anima 混合词）一键合成提示词，直接出图！

---

# 卷二 · 四大引擎底层机制与 12 GB 显存法则（专业向）

本卷面向希望精确掌控潜空间、采样调度、ControlNet 与多阶段管线的专业美术与 ComfyUI 工程师。所有参数均与 `silent-cartographer` 后端图谱编译器（[graphs.py](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/src/silent_cartographer/graphs.py)）逐项对齐。

## 2.1 Krea 2（Turbo / Raw）：高端美学、S-Ref、真像素与去塑料感双阶

### 底层组件与蒸馏采样机制
- **核心管线**：`krea2_turbo_int8_convrot.safetensors` + `CLIPLoader(type="krea2", clip_name="qwen3vl_4b_fp8_scaled.safetensors")`（可选无审查编码器 `qwen3-vl-4b-heretic_fp8_e4m3fn.safetensors`）+ `VAELoader("qwen_image_vae.safetensors")`。
- **Turbo CFG 1.0 铁律**：Krea 2 Turbo 是针对 `CFG = 1.0` 蒸馏的流匹配（Flow Matching）模型，默认配 `euler` + `simple`（8–12 步）以及 `ConditioningZeroOut` 归零负向条件。**切忌把 Turbo 的 CFG 拉高到 `3.0+`**——这会破坏蒸馏轨迹，引发高频伪影与严重过曝。只有切换到未蒸馏的 **Krea 2 Raw** 底座时，才应提高 CFG（`3.5–4.5`）并启用完整负向提示词。
- **层间平衡节点**：需要精细控制语义贴合度与风格自由度时，可启用 `ConditioningKrea2Rebalance`（12 层 RMS 权重重平衡）。

### 三大王牌专项能力
1. **官方零样本风格迁移（Style Reference / S-Ref）**：
   - 加载 `krea2_style_reference.safetensors`（`strength=1.0`）配合 `ModelSamplingFlux(max_shift=1.15, base_shift=0.5)`，无需训练 LoRA 即可直接把参考图的笔触与色温注入全新构图。
2. **真像素艺术锻造（`pixel`：`k2-pixel32 / 64 / 128`，MIT）**：
   - 直接按目标格子密度选用 `k2-pixel32`（复古小图标/32px 精灵）、`k2-pixel64`（中号游戏角色/怪物立绘）、`k2-pixel128`（精致横版场景/大 Boss）；
   - 后处理强制执行 **确定性像素网格吸附（每逻辑像素单点采样；无清晰网格时降级为 Alpha 加权 BOX 下采样）** → **`<= 32` 色调色板量化** → **ToonOut 硬边二值抠图**；
   - 质检门禁实证红线：**`edge_ratio >= 2.0`**（网格边界清晰度）且 **`dirty_pct <= 12%`**（杂色/抗锯齿污染比例）。
3. **B 站口碑绝技：`krea2+zimage` 0.20–0.30 低重绘去塑料感精修**：
   - Krea 2 构图与电影布光极强，但在人像特写上偶有轻微柔焦或“微蜡质塑料肌理”。
   - SG-05 内置 `krea2+zimage` 双阶管线：Pass 1 由 Krea 2 生成主视觉 → 经像素空间交接并 `/api/free` 清空显存 → Pass 2 交由 **Z-Image** 以 **`denoise = 0.22–0.28`**（黄金甜点 **`0.25`**）轻度重绘。该窗口刚好保留 95% 以上原构图、光影和人物神态，同时把皮肤毛孔、眼睑湿润度与织物纤维彻底拉回真实光学质感。

### 编辑与四视图合规红线
- **角色四视图（`sheet`）**：使用 `krea2_identity_edit_v2_r64`（`grounding_px=0`）生成 `2000×1200` 统一设定稿并自动切分为 `portrait / front / side / back` 四张独立资产，直通 SG-01 Rift Frame。
- **商业授权红线**：`conradlocke/krea2-identity-edit` 与 `krea2-general-edit` 属于 **个人/非商用授权**！凡涉及**商业项目改图/换装**，必须切换至 **Apache-2.0 的 `MOSS-Image-Edit`**（或在 Phase 2 选用 `Qwen-Image-Edit-2511`）。

---

## 2.2 MOSS-Image（SFT）：4K Token 中文构图、8 步 DMD、7 枚控制 LoRA 与游戏 UI 秘籍

### 底层架构与 8 步 DMD 加速
- **核心管线**：`moss_image_sft_int8_convrot.safetensors`（Apache-2.0）+ `CLIPLoader(type="moss_image", clip_name="qwen3.5_9b_w4a8_gptq.safetensors")` + `VAELoader("flux2-vae.safetensors")` + `EmptyFlux2LatentImage`。
- **SLG 关键增强**：图谱默认串联 `SkipLayerGuidanceDiTSimple(single_layers="22", start_percent=0.0, end_percent=0.5)`，显著提升复杂构图的解剖结构与画面凝聚力。
- **两档推理参数**：
  - **8 步极速档（默认推荐）**：自动置顶 `moss_image_sft_8steps_dmd_lora.safetensors`（`strength=1.0`，Apache-2.0），采样器 `er_sde`，调度器 `simple`，`8 steps`，`CFG 1.5`。在 12 GB 卡上兼顾极速出图与高画质。
  - **原版精雕档（关闭 8 步加速）**：`er_sde` + `simple`，`24–30 steps`，`CFG 3.5–4.5`，适合需要极致长文本细节雕琢的复杂插画。

### 4K Token 中文长构图与 7 枚轻量控制 LoRA
- **4K Token 中文理解**：凭借 `Qwen3.5-9B` 编码器，MOSS-Image 可以精确解析长达数百至数千字的中文空间方位描述（例如“前景左侧木桌放青瓷茶盏，中景居中红衣侠客背对镜头，右侧窗棂透出斜雨与霓虹灯牌写着‘夜雨茶寮’”），且**画面内的简体/繁体汉字渲染准确率远超 Krea 2 与 Anima**。
- **7 枚轻量控制 LoRA 体系**：OpenMOSS 生态提供覆盖 **深度（Depth）、色彩分布（Color）、边缘线稿（Canny/SoftEdge）、姿态（Pose）、构图布局（Layout）、局部重绘/编辑（Edit）** 等 7 大方向的控制 LoRA，统一通过 `MOSSImageControl(strength=0.80–0.90, start_percent=0.0, end_percent=1.0)` 注入条件。调整 `end_percent` 至 `0.75–0.85` 可在锁定前期骨架后释放后期自然纹理。

### 游戏 UI 整屏与九宫格套件生产秘籍（`ui` 模式）
SG-05 的游戏 UI 工坊是专为独立游戏打造的生产级流水线，核心工程规则如下：
1. **双画风支持（`painted` vs `pixel`）**：
   - `painted`（手绘/厚涂）：由 MOSS-Image 8 步直接绘制柔和材质、金属倒角与玻璃质感；
   - `pixel`（真像素 UI）：挂载 `civ_3024672_moss_pixelart`（8 px 逻辑像素单元格），严格硬边与整套套件统一调色板。
2. **中英文图标自动路由**：`ui_icons` 模式下，检测到图标名含中文时自动路由至 **MOSS-Image + MOSS Pixel Art**（因为 Krea 2 会把汉字画成乱码符号）；纯英文图标则路由至 **Krea 2 + `k2-pixel`** 发挥更锐利的像素造型力。
3. **单部件绿/洋红纯底 + 九宫格（9-Slice）自检**：
   - 每个部件（主面板、弹窗、按钮、血条、角标）在纯绿或洋红平底上**逐一独立绘制、抠图并左右镜像对称**，因此任何一个部件不满意都可以点击 `redoPart` **单部件重画而不动整套套件**；
   - `KitView` 内置实时 CSS `border-image-slice` 双向拉伸测试：四角锁定原尺寸，中间纯色/平直边无限延展；若某轴向缺少平直可拉伸段，后端会自动重画一次并在 QA 报告中标明固定尺寸。
4. **4 种按钮交互态零漂移**：`normal / hover / pressed / disabled` 四态全部由同一张定稿按钮**纯程序化色彩/明度变换派生**，保证像素尺寸与外轮廓 100.0% 重合，彻底杜绝游戏内鼠标悬停“按钮抖动 1 像素”的顽疾。
5. **整屏链入套件**：先在 `ui_screen` 定好整体视觉与配色，一键链入 `ui_kit` 作为风格参考（`reference_colours` + `MOSS-Image-Edit`），全套切图色彩零偏差。

---

## 2.3 Z-Image（Base / Turbo）：东亚自然写实、AuraFlow Shift 3.0 与 Union ControlNet 2.1

### 底层架构与 AuraFlow Shift 3.0
- **核心管线**：`z_image_int8_convrot.safetensors`（或 `z_image_turbo_int8_convrot.safetensors`，均为 Apache-2.0）+ `CLIPLoader(type="lumina2", clip_name="qwen_3_4b.safetensors")` + `VAELoader("ae.safetensors")` + `EmptySD3LatentImage`。
- **关键节点：`ModelSamplingAuraFlow(shift=3.0)`**：
  - 在 1 MP 以上高分辨率流匹配采样中，`shift=3.0` 将更多采样步数分配到**高噪声宏观构图阶段**，从而在不增加总步数的情况下显著提升人物五官比例稳定性、自然肤质过渡与空间纵深感。若忘记挂此节点（或 shift 设为 `1.0`），画面极易发平、色彩发灰且人像失真。
- **两档采样配置**：
  - **Base 精雕档**：`res_multistep` + `simple`，`20–28 steps`，`CFG 3.5–4.5`，反塑料感极强，东亚人像自然度和微光摄影表现堪称 12 GB 卡天花板；
  - **8 步蒸馏 / Turbo 档**：叠加 `Z-Image-Fun-Lora-Distill-8-Steps-2602-ComfyUI.safetensors`（`strength=0.85`）或直用 Turbo 权重，`euler` + `simple`，`8 steps`，`CFG 1.0`。

### Union ControlNet 2.1 与跨引擎动作风格化
- 通过 `ModelPatchLoader("Z-Image-Turbo-Fun-Controlnet-Union-2.1-2601-8steps.safetensors")` + `QwenImageDiffsynthControlnet`，单一权重即可通吃 **OpenPose 姿态、Depth 深度、Canny 边缘与 Tile 细化**，且全线 Apache-2.0 商用无忧。
- **经典联合作战**：
  - `zimage_pose+krea2`：Pass 1 用 Z-Image Union 2.1 精准锁死复杂人体动作与手脚透视 → Pass 2 经像素交接由 Krea 2 施加史诗概念原画/奇幻风格渲染；
  - `zimage+krea2`：Pass 1 用 Z-Image 定出自然清秀的东亚面孔 → Pass 2 用 Krea 2 提升 4K 商业摄影棚光与织物微细节。

---

## 2.4 Anima（Aesthetic v1.1 + Turbo LoRA v0.2）：2B 纯正二次元引擎深潜

### 架构特性与零冗余显存优势
- **底座**：NVIDIA `Cosmos-Predict2-2B` DiT + 内置 LLM Adapter，全精度 BF16（`anima-aesthetic-v1.1.safetensors`，4.18 GB）+ `qwen_3_06b_base.safetensors`（1.19 GB）+ **复用 `qwen_image_vae.safetensors`**。
- **12 GB 显存表现**：总占用仅 ~6 GB，全精度 100% 常驻无任何量化损毁，出图速度与线条洁净度双双拉满。

### 必须死守的 5 条工程铁律
1. **`CLIPLoader type="stable_diffusion"`（最高优先级铁律）**：
   - 虽然编码器文件名带 `qwen_3_06b`，但 ComfyUI 的 Anima 适配路径读取的是 `stable_diffusion` 类型接口；误选 `qwen_image` 会导致文本嵌入完全错位、输出马赛克/色块废图。
2. **尺寸必须是 16 像素整数倍**：
   - 原生最佳训练窗口为 **`1.0 MP – 1.6 MP`**：方图 `1024×1024`，竖版立绘 `896×1344` / `1024×1536`，横版 CG `1344×896` / `1472×832`。低于 `768px` 细节坍塌，高于 `1.8 MP` 易出现多人重影（高分辨率请走 Krea 2 4K 超分链）。
3. **两档采样器与 CFG 红线（严禁混用）**：

| 档位 | LoRA 配置 | 采样器 / 调度器 | 步数 | CFG | 避坑警示 |
| --- | --- | --- | --- | --- | --- |
| **精雕默认档 (`anima`)** | 无加速 LoRA | **`er_sde` / `simple`** | `32` | **`4.5`** | 严禁 `CFG > 5.0`（立刻烧图过饱和、线条变黑粗） |
| **极速草稿档 (`anima_fast`)** | `anima-turbo-lora-v0.2` (`0.85`) | **`euler` / `simple`** | `8–12`（推荐 `10`） | **`1.0`** | **严禁在 Turbo 档用 `er_sde`**，必出满屏随机噪点！ |
| **柔和 / 2.5D 变体档** | 无加速 LoRA | `euler_a` / `simple` | `32` | `5.0` | 边缘略柔，适合厚涂半写实二次元 |

4. **混合语法机制**：同时理解 **全小写空格分隔 Danbooru 标签**（`1girl, silver hair, red eyes`，仅 `score_9` / `score_8_up` 保留下划线）、**`@artist` 画风胶囊**、以及 **自然语言动作/光影句**（详见卷三 §3.4）。
5. **原生控制网 `Anima-LLLite`**：通过 ComfyUI 原生 `ModelPatchLoader` + `AnimaLLLiteApply` 挂载 `lineart`（线稿上色）、`depth`（景深构图）、`pose`（动作锁定）或 `inpainting-v2`（局部重绘），无需安装第三方黑盒 ControlNet 插件。

### 诚实的局限与 SG-05 链式补强闭环
- **局限 1**：`Qwen3-0.6B-Base` 无法理解几百字中文小作文，也不擅长复杂汉字渲染 → **补强**：写中文时由 SG-05 自动（或经 GPU VLM）转译为规范英文混合标签；需要画面汉字时用 MOSS-Image 或后期合成。
- **局限 2**：三人以上复杂交互或精细手部交叠仍有穿帮概率，且缺乏 SDXL 级 Tile ControlNet → **补强**：主图成型后，直接拖到 `edit / inpaint` 框选局部修手修脸；想要 4K 印刷级大图时，一键链入 **Krea 2 4K 超分**（两者共享 `qwen_image_vae.safetensors`，色域衔接极佳）。

---

## 2.5 跨模型双阶像素交接与 12 GB 显存安全铁律

在 12 GB 显存上串联两套大模型（如 `moss+krea2`、`krea2+zimage`、`zimage_pose+krea2`），之所以能 100% 稳定零 OOM、零潜空间花屏，靠的是 4 条不可妥协的底层工程铁律：

1. **不同 VAE 绝不可直传 Latent，必须走像素空间交接（Pixel-Space Handoff）**：
   - `MOSS-Image` 使用 `flux2-vae.safetensors`（16ch FLUX.2 潜空间）；
   - `Z-Image` 使用 `ae.safetensors`（FLUX.1 潜空间）；
   - `Krea 2` 与 `Anima` 共享 `qwen_image_vae.safetensors`（Qwen-Image 潜空间）。
   - 跨 VAE 直接传递 Latent 只会解出纯粹彩虹雪花噪点。SG-05 强制 Pass 1 完整 `VAEDecode` 落盘为无损 PNG，Pass 2 再 `LoadImage` + 对应 `VAEEncode` 进入第二阶段。
2. **阶段间强制 `/api/free` 显存屏障**：
   - 任意双阶管线（Pass 1 → Pass 2）之间、以及 GPU VLM 逆向推理之前，后端同步发送 `POST /api/free`（`{"unload_models": true, "free_memory": true}`），把上一阶段占用的 ~9–11 GB 权重彻底刷出 VRAM，确保下一阶段永远从干净的 12 GB 起跑。
3. **`>= 4 MP` 自动切入 Tiled VAE 与 USDU 分块**：
   - 当 `width × height >= 4,000,000`（如 4K/6K 超分）时，图谱自动从 `VAEEncode/Decode` 切换为 **`VAEEncodeTiled / VAEDecodeTiled(tile_size=512, overlap=64)`**；
   - 超过 4 MP 的重绘精修强制走 **`UltimateSDUpscale`（`1024×1024` 瓦片，`denoise=0.16`）**，从数学上杜绝 DiT 二次方自注意力显存爆炸；
   - 并自动叠加 **MKL ColorMatch（`strength=0.65`）** 对齐 Pass 1 原图色调，彻底消除跨引擎偏灰或过饱和漂移。
4. **GPU VLM 独立子进程 OS 级 0 MB 显存残留**：
   - `Qwen3-VL` 运行在受控独立 `llama.cpp` 子进程内（绝不导入 ComfyUI 主 Python 进程的 PyTorch CUDA Allocator）；空闲 20 秒或触发任意生图任务前同步销毁子进程，由操作系统内核 100.0% 回收显存，杜绝“连续工作两小时后神秘 OOM”。

---

# 卷三 · 提示词六层公式与「去形容词物理描写法」

为什么同样一套模型，高手出图是画册级艺术品，新手出图却总是“塑料网红脸、背景杂乱、风格不统一”？核心分水岭只有一句话：**不要对模型喊空洞的形容词（“高级感、史诗级、极致性感、大师杰作”），而要把你想看到的画面拆解成可被物理观察的形状、材质粗糙度、光源方向与镜头构图。**

## 3.1 通用六层提示词黄金公式

写任何复杂画面，按从核心到外围的 6 层依次拼装，模型注意力分配最稳健：

```text
[1. 主体与精确身份] + [2. 姿态/动作与神态] + [3. 服装剪裁与材质粗糙度]
+ [4. 环境空间与机位构图] + [5. 光源方向与色彩基调] + [6. 媒介笔触与后期光学]
```

| 层级 | 写什么（物理可观测） | 千万别写什么（空洞废词） |
| --- | --- | --- |
| **1. 主体与身份** | 年龄感、性别、精确发色与发型轮廓、标志特征（泪痣/伤疤/眼镜/兽耳形状） | `a very beautiful girl, stunning gorgeous face` |
| **2. 姿态与神态** | 重心腿、手部动作目标、视线朝向、微表情（半睁眼、微蹙眉、克制冷淡） | `dynamic cool pose, charming mysterious vibe` |
| **3. 服装与材质** | 轮廓剪裁（高领/不对称开叉/斗篷）+ **明确区分不同部位的粗糙度** | `luxury outfit, sexy dress, detailed clothes` |
| **4. 环境与构图** | 景别（特写/七分身/全景）、机位（低角度仰拍/过肩）、前中后景具体物体 | `epic background, amazing composition` |
| **5. 光影与色域** | 光源位置与性质（左侧冷窗光+暖色轮廓光）、明暗反差、主色相与饱和度天花板 | `cinematic lighting, masterpiece colors` |
| **6. 媒介与光学** | 明确画法或相机语言（赛璐珞平涂、visible flat oil brushwork、35mm 柯达胶片浅景深） | `8k uhd, best quality, trending on artstation`（对现代 DiT 几乎无效甚至诱导塑料感） |

> **双语路由建议**：给 **MOSS-Image / Z-Image** 写地道流畅的**简体中文长句**效果极佳；给 **Krea 2** 写精准的**英文物理描述**上限最高；给 **Anima** 则严格采用 §3.4 的**混合标签语法**。

---

## 3.2 「去形容词物理描写法」：材质粗糙度四重奏与轮廓锚点

### 1. 材质粗糙度四重奏（彻底告别全身塑料反光）
当画面缺乏材质声明时，AI 模型会把衣服、丝袜、金属和皮肤全部刷上同一层廉价油光。在提示词中显式声明 **3–4 个清晰的物理粗糙度层级**，高级感瞬间跃升一个维度：
1. **极哑光吸光基底（Roughness ~0.9）**：`matte light-absorbing charcoal velvet` / `heavy brushed wool coat`（压住暗部，建立画面视觉稳定基座）；
2. **半透明过渡材质（Semi-sheer）**：`translucent dark chiffon sash` / `semi-sheer matte black thigh-high stockings`（制造层次纵深与柔和边缘）；
3. **局部锐利镜面高光（Roughness ~0.15）**：`glossy dark patent leather boots` / `brushed titanium shoulder buckle catching crisp specular ribbons`（只在极少数面积打亮，拉出立体轮廓等高线）；
4. **温润亚表面散射肌肤（Soft SSS）**：`natural warm-toned skin with subtle subsurface scattering, warm rose-peach shadow shift, no muddy grey shadows, no plastic oil sheen`（皮肤阴影向暖玫瑰/桃红偏移，彻底消灭发灰发绿的死人肌）。

### 2. 轮廓地标与背面工程锚点（解决缩略图糊成一团 & 三视图背面崩坏）
- **25% 缩略剪影地标（Silhouette Landmarks）**：为每个核心角色设定 2–3 处即使缩小到 32px 纯黑剪影也能秒认的轮廓（例如：不对称右侧高马尾 + 弯月双角 + 破损高领短披风）。
- **背面三要素（Back-View Anchors）**：生成三视图/四视图时，绝不能只写 `back view`，必须明确写出背面设计语言——① **脊柱中轴锚点**（背饰/机械脊椎扣/菱形露背/背纹）、② **破对称衣摆或发尾**、③ **后腿纵向引导线**（绑带/长靴后系带/中缝）。
- **三层隔离防漂移（Character Bible）**：做系列图时，把提示词拆为 **Layer 1 全局画风 DNA（一字不改）+ Layer 2 角色身份硬锚点（一字不改，严禁同义词替换，如 `silver hair` 绝不改写成 `white hair`）+ Layer 3 单次可变槽位（姿势/服装/场景）**。

---

## 3.3 Anima 混合标签官方排序公式

Anima 独特地结合了 Danbooru 精准标签体系与自然语言理解能力。按照官方推荐的 **7 段顺序** 组织提示词，语义冲突最低、画风还原最准：

```text
[1. 质量前缀] masterpiece, best quality, score_9, score_8_up,
[2. 人数与角色] 1girl, solo,
[3. 外观与服饰（全小写、空格代下划线）] long silver hair, braided sidelock, amber eyes, dark navy academic cloak, brass compass brooch,
[4. 动作与表情] holding an open star chart, looking slightly down with a calm focused expression,
[5. 自然语言场景与光影句] Standing beside a tall arched observatory window at twilight, warm amber lantern glow illuminating her face from the left while cool indigo moonlight washes over her cloak, floating dust motes,
[6. 画风媒介与 @artist 胶囊] clean anime cel shading, crisp lineart, vibrant clear colors, @artist_tag_optional,
[7. 镜头构图] medium cowboy shot, slight low angle, shallow depth of field
```

- **铁律 A（下划线清洗）**：除了 `score_9` / `score_8_up` / `score_7_up` 等评分词保留下划线外，其余所有 Danbooru 标签**必须把下划线改为空格**（写 `long hair, blue eyes`，绝不写 `long_hair, blue_eyes`）。
- **铁律 B（标准负向词）**：`worst quality, low quality, score_1, score_2, score_3, artist name, signature, watermark, blurry, jpeg artifacts, bad anatomy, extra fingers`。

---

## 3.4 15 组 Bad vs Good 真实提示词对照表（覆盖全 8 大核心场景）

> 每一组均可直接复制到对应引擎实测，观察细节密度、光影可信度与结构稳定性的代际差异。

| # | 场景与推荐引擎 | 翻车 Bad Prompt ❌ | 专业 Good Prompt ✅ | 底层生效解析 |
| --- | --- | --- | --- | --- |
| **1** | **日系二次元赛璐珞立绘**<br>（`Anima` 精雕） | `1girl, anime_style, long_blue_hair, school_uniform, cute, beautiful lighting, 8k masterpiece` | `masterpiece, best quality, score_9, 1girl, solo, shoulder-length cobalt blue hair, asymmetrical bangs, bright amber eyes, crisp white sailor collar with navy pleated skirt, resting chin on palm beside a sunlit classroom window, warm afternoon sunlight casting sharp diagonal window-frame shadows across her desk, clean anime cel shading, crisp dark-brown lineart, clear luminous shadows, medium upper-body shot` | 清洗下划线转空格；用“斜向窗框硬影 + 深棕描边 + 赛璐珞清透暗部”替代空洞的 `beautiful lighting` |
| **2** | **轻小说氛围插画**<br>（`Anima` 混合语法） | `anime girl in rain with umbrella, sad, dark aesthetic, very detailed, epic rain` | `masterpiece, score_9, score_8_up, 1girl, solo, damp black bob hair clinging to cheeks, translucent vinyl umbrella, oversized beige trench coat, standing on a wet Tokyo crosswalk at dusk, reflections of warm traffic lights and cyan convenience-store signs rippling across black asphalt puddles, misted breath, soft painterly anime illustration with delicate fine ink lines, cinematic wide three-quarter shot, shallow depth of field` | 充分发挥 Anima 混合能力：前半段标签锁特征，后半段英文自然语言句精准描绘地面水洼冷暖双色倒影 |
| **3** | **奇幻概念原画大场景**<br>（`Krea 2`） | `epic fantasy floating castle in clouds, dramatic lighting, ultra detailed, unreal engine 5, artstation` | `Expansive painterly concept art of a weathered basalt citadel built atop fractured floating sea cliffs above a storm-lit cloud deck, tiny white waterfall ribbons cascading into the abyss, a lone traveler in a crimson cloak standing on a foreground stone bridge for scale, breaking shafts of cool silver sunlight piercing heavy slate-grey thunderclouds, visible directional oil brushwork, atmospheric depth haze, wide 16:9 cinematic frame` | 用“前景红斗篷旅人”建立物理尺度锚点；用具体材质（风化玄武岩、石板灰雷云、定向油画笔触）消灭塑料 CG 味 |
| **4** | **暗黑哥特/尼尔克制高级色气**<br>（`Krea 2` / `MOSS+Krea2`） | `sexy gothic anime girl, hot curvy body, revealing black dress, seductive pose, glossy skin` | `Full-body character illustration of a stoic silver-haired swordswoman in a poised S-curve contrapposto stance, pale porcelain face, cool restrained expression, sleek matte black cloth blindfold, 78% covered high-neck gothic combat dress in matte light-absorbing charcoal velvet with subtle silver hem embroidery, two clean geometric cutouts: a small crescent chest window and a sharp right-hip slit above semi-sheer matte black thigh-high stockings and dark leather heeled boots, soft diffused overcast studio light, strictly desaturated monochrome palette under 20% saturation, warm rose-tinted skin shadows` | 彻底禁绝 `sexy/hot`；通过 **78% 包裹基座 + 几何露肤窗 + 哑光丝绒/半透黑丝/漆皮靴粗糙度分级 + 暖红肤影** 实现高级克制色气 |
| **5** | **科幻高光机能战衣角色**<br>（`Krea 2`） | `cyberpunk sexy female warrior in tight sci-fi suit, shiny futuristic armor, neon lights` | `Three-quarter character concept render of an orbital vanguard woman in an idealized athletic hourglass silhouette, asymmetric dark espresso high ponytail secured by a brushed titanium clasp, form-fitting bodysuit combining four PBR material roughness tiers: high-gloss metallic emerald-teal polymer panels catching crisp specular ribbons along thigh contours, matte off-white tactical leather gauntlets, translucent iridescent split-tail chiffon sash, and luminous warm skin with subtle subsurface scattering and slight fabric compression at cutout edges, dark moody studio backdrop #121417, crisp rim lighting` | 显式声明 **PBR 材质四重奏** 与勒压微凸细节，彻底摆脱廉价全塑料反光和脏乱霓虹污染 |
| **6** | **东亚自然写实人像**<br>（`Z-Image`） | `beautiful Chinese woman portrait, flawless skin, studio photo, 8k, ultra realistic` | `自然日常纪实人像，26岁东亚女性，微卷深棕色齐肩发，素淡通透妆容，保留真实皮肤细微肌理与自然眼下卧蚕，身穿米白色粗针织毛衣，坐在午后旧书店靠窗木桌前微微侧头微笑，柔和自然散射窗光从右前方照亮半边脸颊，背景虚化的木质书架与温暖纸张色调，50mm f/2.0 胶片镜头质感，微弱胶片颗粒，绝无磨皮塑料油光` | 显式要求“保留自然肌理与卧蚕、粗针织毛衣、50mm 散射窗光”，精准激活 Z-Image 反网红脸强项 |
| **7** | **电影胶片雨夜街拍去塑料感**<br>（`Krea 2 + Z-Image` `0.25`） | `cinematic cyberpunk street man smoking in rain, moody, neon, photorealistic` | `Cinematic 35mm anamorphic film still of a weary East Asian detective in a rain-darkened wool overcoat standing under a rusted awning in a narrow Hong Kong alley at midnight, wet strands of hair across forehead, warm tungsten noodle-shop light spilling from the right contrasting with damp emerald-green reflections on wet concrete, subtle film halation around practical bulbs, natural skin texture and damp fabric weave` | Pass 1 由 Krea 2 铺电影级钨丝暖光×湿翠冷光反差；Pass 2 经 Z-Image `0.25` 重绘把羊毛湿织物与皮肤拉回胶片真感 |
| **8** | **中文多主体复杂构图 + 汉字招牌**<br>（`MOSS-Image`） | `ancient Chinese night market with many people and signs, lively, lanterns` | `盛唐长安雨后夜市全景横构图：前景左侧青石板路倒映暖红灯笼，一名身穿靛蓝短打的茶肆少年正提铜壶倒茶；中景中央石拱桥上，一名素白襦裙女子撑油纸伞回眸；右侧二层木质酒楼悬挂清晰工整的金色楷书木匾，上面写着“听雨轩”三个汉字，廊下悬两盏八角宫灯；远景隐入微雾的朱雀门飞檐；暖橘灯火与青灰雨雾形成冷暖纵深，细密工笔重彩融合电影光影` | 发挥 MOSS-Image 4K token 中文空间解析与精准汉字渲染优势，明确前/中/后景与精确引号内文字 |
| **9** | **真像素游戏角色精灵 64px**<br>（`Krea 2` + `k2-pixel64`） | `pixel art cute vampire girl sprite, detailed costume, dark fantasy` | `k2-pixel64, game-ready pixel art character sprite of a gothic vampire mage, 2.5-head-tall chibi-curvy proportion on a crisp native pixel grid, prominent silhouette with curved crimson horns and tattered high-collared black cloak, flat 1px pure black upper eyelashes without nose or mouth, crisp 1px black outer outline, limited 24-color dark-fantasy palette with warm rose-shifted skin shading, hard nearest-neighbor pixel edges, zero anti-aliasing, centered on flat solid neutral dark grey background` | 锁定 `2.5 头身`、`无鼻无嘴 1px 平直睫毛`、`1px 纯黑外描边`、`零抗锯齿纯底`，确保网格吸附与 ToonOut 完美抠图 |
| **10** | **真像素横版关卡场景 128px**<br>（`Krea 2` + `k2-pixel128`） | `retro pixel forest game background, 16-bit, nice colors` | `k2-pixel128, 16-bit side-scrolling action RPG pixel art environment, ancient mossy stone ruins inside a twilight bamboo forest, clear three-layer parallax depth: dark silhouetted foreground ferns, crisp walkable mid-ground cracked stone platforms with glowing amber shrine lanterns, misty blue-teal distant mountain pagoda, disciplined 32-color palette with hand-placed dithering transitions, zero blur, zero sub-pixel noise` | 明确 3 层视差结构与“可行走中景石台”，直接满足横版游戏美术可用标准 |
| **11** | **游戏中文整屏 UI**<br>（`MOSS-Image` `ui_screen`） | `fantasy RPG game UI menu screen, Chinese text, cool design` | `暗黑东方玄幻 RPG 游戏角色整屏界面设计（16:9 横版）：左侧为古铜铆钉深墨玉色九宫格属性面板，顶部清晰工整宋体字标“角色属性”，内含朱砂红生命条与靛青灵力条；中央留出暗影展台展示人物；右侧为垂直排列的四枚鎏金倒角装备槽与底部清晰标注“强化”“突破”“返回”的硬朗石刻质感按钮；整体低饱和黑金配暗玉青，布局工整留白清晰，无杂乱伪字` | 精确指定面板方位、功能分区、低饱和配色与引号内清晰中文按钮字样，发挥 MOSS 中文 UI 统治力 |
| **12** | **游戏九宫格 UI 部件套件**<br>（`MOSS-Image` `ui_kit`） | `fantasy wooden button and panel for game UI` | `独立游戏 UI 九宫格木质鎏金主对话框部件，严格居中水平对称，四角为精致黄铜卷草铆钉角花，四边保留笔直均匀的深胡桃木直边纹路以供九宫格无损拉伸，中心为平整微暗羊皮纸底面无杂物无文字，锐利外轮廓，放置在纯色洋红平底（#FF00FF）上，无投影无渐变背景` | 刻意要求“四角装饰 + 四边笔直可拉伸纯段 + 纯洋红平底无投影”，保证 `ui_kit.py` 自动切图与 CSS 九宫格零变形 |
| **13** | **角色四视图设定稿**<br>（`Krea 2` `sheet`） | `character turnaround sheet, front side back view, silver hair girl` | `Clean 4-panel character reference turnaround sheet on neutral flat light-grey studio background #D8D8D8 (left to right: upper-body close-up portrait, full-body front view, full-body side profile view, full-body back view, identical head height and foot baseline across all panels), maintaining exact identity from reference; back-view anchor explicitly showing a diamond open-back clasp along the spine, asymmetrical split cloak tails, and laced boot backs; flat even inspection lighting, no dramatic shadows obscuring costume seams` | 强制等高基线、中性平光与**背面三锚点**，彻底根治背面一片黑或左右镜像错位 |
| **14** | **局部重绘/换装修手**<br>（`edit` / `moss_edit` / `krea2_inpaint`） | `fix the hand, make it look better, change jacket to red` | `Keep the face, hairstyle, lighting direction, background, and torso pose completely unchanged. Replace only the masked leather jacket with a matte burgundy cropped wool flight jacket with brushed brass zippers and natural sleeve creases; render the right hand resting naturally on the railing with five anatomically proportioned fingers and realistic shadow contact.` | 改图黄金原则：**先明确声明“哪些区域绝对不变”**，再精确描写“仅在蒙版内发生的新材质与物理接触阴影” |
| **15** | **画风逆向「借画风换主体」**<br>（GPU Style Reverse Keep） | *(把整段反推提示词原封不动生成，结果又画出原图里的红裙少女)* | `[Keep from Reverse Style DNA]: 1990s hand-painted gouache animation background style, warm ochre and muted sage-green palette (#C89D54, #5B6E5D, #2C2A29), visible dry-brush paper grain, soft nostalgic late-afternoon rim light, gentle halation` + `[New Subject]: a sturdy brass-and-wood mechanical delivery owl perched on a rain-damp telegraph post overlooking a quiet coastal railway station` | 严格勾掉原图主体词、仅勾选 `Keep` 纯画风 DNA 与 6 色基调，把原图灵魂 100% 移植到全新原创题材 |

---

# 卷四 · LoRA 深度驾驭、高频翻车根因表与 10 点出图前自检清单

## 4.1 LoRA 深度驾驭五大工程法则

### 1. 不同类型 LoRA 的单枚甜点表

| LoRA 类别 | 单枚黄金甜点 | 安全上限 | 典型示例与备注 |
| --- | --- | --- | --- |
| **画风 / 媒介 LoRA** | `0.65 – 0.85` | `1.05` | 超过 `1.0` 易压制提示词主体控制力 |
| **原创角色 / 脸部 LoRA** | `0.70 – 0.90` | `1.00` | 与强画风 LoRA 同挂时，角色略高于画风（如 `0.80` vs `0.65`） |
| **功能结构 LoRA（像素 / 四视图）** | `0.85 – 1.00` | `1.10` | `k2-pixel32/64/128` 与 `krea2_style_reference` 通常需开足 `0.9–1.0` |
| **质感 / 细节 / 光影微调 LoRA** | `0.25 – 0.45` | `0.60` | 只做点睛，拧太高必发脏发油 |
| **官方加速蒸馏 LoRA（单独记账）** | `0.85 – 1.00` | 固定值 | `moss_image_sft_8steps_dmd` (`1.0`)、`Z-Image-Fun-8-Steps` (`0.85`)、`anima-turbo-lora-v0.2` (`0.85`) **不计入风格总权重红线** |

### 2. 同家族多 LoRA 叠加阻尼公式与 `<= 1.55` 总权重红线
当你必须在**同一个引擎阶段**叠加 2–3 枚**非蒸馏** LoRA（例如「角色 + 画风 + 胶片质感」）时，权重绝对不能简单原值相加（否则 `0.85 + 0.85 + 0.50 = 2.20`，DiT 残差流必然过载崩溃、画面出彩条或严重过曝）。

请遵循 **SG-05 叠加阻尼公式**：
- **定义**：令有效风格/内容 LoRA 列表为 $w_1, w_2, \dots, w_k$（**不含**系统托管的 8 步 DMD / Turbo 加速蒸馏 LoRA），定义总权重预算红线：
  $$\sum_{i=1}^{k} |w_i| \le 1.55$$
- **双 LoRA 阻尼（$k=2$）**：每枚在单用甜点基础上乘以 **`0.85`**（例如 `0.80 + 0.80` → 阻尼为 `0.68 + 0.68 = 1.36 <= 1.55`）；
- **三 LoRA 阻尼（$k=3$）**：按“主次分明”原则乘以 **`0.72`**，或直接归一化压回 `1.50` 以内（例如主画风 `0.65` + 角色 `0.60` + 细节微调 `0.25` = `1.50 <= 1.55`）；
- **绝对禁区**：严禁在单阶段叠加 **2 枚风格互相打架的主画风 LoRA**（如“水墨写意 0.8”+“硬核赛博 3D 0.8”），这只会抵消出灰糊杂交图。

### 3. 跨家族双阶零干扰法则
SG-05 涵盖 4 个完全不同的神经网络架构（`krea2` / `moss` / `zimage` / `anima`），权重张量维度互不兼容：
- 在双阶管线（如 `moss+krea2`）中，**Pass 1 只挂载 MOSS 家族 LoRA**（如 8 步 DMD、布局控制），**Pass 2 只挂载 Krea 2 家族 LoRA**（如艺术画风、像素网格），两阶段权重在物理上完全隔离、互不干扰；
- SG-05 的 `lora_lab.py` 会自动读取 `.safetensors` 头部张量键名识别目标家族并拦截错误混挂，切勿强行绕过架构校验。

### 4. 触发词隔离与残留清理
- 含专属触发词（Trigger Word，如 `k2-pixel64`、`moss_xvstyle`）的 LoRA，把触发词放在提示词**最前面或画风层开头**效果最稳；
- **最常被忽略的坑**：当你关掉或卸下一枚 LoRA 后，**务必同步清空提示词框里残留的触发词和关联风格词**，否则下一轮换画风时残留词会持续污染新画面（SG-05 界面中任何被手工改动偏离配方的字段旁都会亮起高对比红星 `*` 与单项复位键 `↺`，方便一眼排查）。

### 5. 商业授权与水印排雷清单

| 资产 / 引擎 | 权重本身能否转售/做收费 API？ | **生成的图像作品能否用于商业项目？** | 商稿安全建议 |
| --- | --- | --- | --- |
| **MOSS-Image（含 Edit / Control / DMD）** | ✅（Apache-2.0） | **✅ 100% 商用安全** | 商业 UI、中文海报、商业改图首选 |
| **Z-Image（含 Turbo / ControlNet Union 2.1）** | ✅（Apache-2.0） | **✅ 100% 商用安全** | 商业写实人像、姿态控制首选 |
| **Krea 2（Turbo / Raw / Style Ref / Pixel MIT）** | 受 Krea 2 Community 条款约束 | **✅ 年营收 < $1M 免费商用** | 独立团队与中小工作室完全安全；大厂超阈值需购商业授权 |
| **Anima（Aesthetic v1.1 / Turbo v0.2 / LLLite）** | ❌（CircleStone Non-Commercial v1.2） | **✅ 100% 商用安全**（官方明确放弃作品版权主张） | 独立游戏立绘、视觉小说、商稿插画放心使用 |
| **Krea 2 Identity / General Edit V2** | ❌（个人/非商用） | **❌ 非商用高危红灯** | **商业项目严禁用于正式改图/四视图交付**；请换用 `MOSS-Image-Edit`（Apache-2.0） |
| **第三方社区 LoRA（Civitai / LiblibAI）** | 视单个卡片协议而定 | **务必核对卡片 Commercial Use 标签** | 警惕部分训练不净的社区 LoRA 自带画师签名水印；在负向词补齐 `signature, watermark, patreon logo, artist name` 并在出图后四角放大检查 |

---

## 4.2 12 条高频翻车根因与一键修复对照表

| # | 翻车症状 | 底层根因 | SG-05 一键修复 / 正确操作 |
| --- | --- | --- | --- |
| **1** | **Anima 出图全是抽象色块/彻底无视提示词** | `CLIPLoader` 误选了 `"qwen_image"` 或混用了 `qwen_3_4b` 编码器 | 使用 SG-05 内置 `anima` 管线（硬锁定 `qwen_3_06b_base` + `type="stable_diffusion"`） |
| **2** | **Anima 极速档满屏随机颗粒噪点** | 挂载 `anima-turbo-lora-v0.2` 后仍用了 `er_sde` 采样器或 CFG > 1.0 | 切回 `anima_fast` 预设：强制 **`euler / simple` + `10 steps` + `CFG 1.0`** |
| **3** | **画面颜色焦黑、线条粗黑过曝（烧图）** | Krea 2 Turbo / Z-Image Turbo 的 CFG 超过 `1.0`，或 Anima 精雕 CFG 超过 `5.0` | 点 CFG 字段旁 `↺` 复位：蒸馏档锁 `1.0`，Anima 精雕锁 `4.5` |
| **4** | **Krea 2 人像好看但带轻微柔焦或塑料油光** | Krea 2 Turbo 审美偏向磨皮质感，且缺少物理材质分级声明 | 切换双阶 **`krea2+zimage`（`denoise=0.25`）** 去塑料感精修，并在词中加入材质粗糙度四重奏 |
| **5** | **像素图缩放模糊、边缘发灰或出现非网格杂色** | 未挂载 `k2-pixel32/64/128`、提示词写了渐变/光晕，或未走整数倍网格吸附 | 走「像素锻造 (`pixel`)」模式，提示词写明 `hard pixel edges, zero anti-aliasing`，确保 QA 满足 `edge_ratio >= 2.0` 且 `dirty_pct <= 12%` |
| **6** | **叠加多枚 LoRA 后出现彩条、重影、畸形手指** | 同阶段非蒸馏 LoRA 绝对权重之和突破 `1.55` 红线，或两枚画风 LoRA 冲突 | 按阻尼公式将总权重压回 `<= 1.55`；仅保留 1 枚主画风 LoRA |
| **7** | **画面里的中文招牌或游戏 UI 文字全是乱码** | 用 Krea 2 或 Anima 生成汉字（两者的文本编码器均不擅长汉字字形渲染） | 切至 **MOSS-Image**（或 `ui_screen` / `ui_icons` 中文自动路由），并用中文双引号精确括起所需汉字 |
| **8** | **12 GB 显卡连续出大图或识图后突然 CUDA OOM** | 外部 ComfyUI 未释放前阶段模型，或 4 MP 以上关闭了 Tiled VAE / USDU | 确认开启阶段间 `/api/free` 屏障与 `>= 4 MP` 自动 Tiled VAE；画风逆向走 SG-05 独立 `llama.cpp` 子进程（退出自动归零） |
| **9** | **套用画风库后，画猫却强行冒出白发少女或废墟** | 误用了带“主体污染”的旧模板词，或画风逆向时忘记取消勾选原图主体 | 升级使用 V2.1 净化版 397 画风库（主体已剥离至示例栏）；逆向时只勾选 `Keep` 画风 DNA |
| **10** | **双阶精修或 4K 超分后画面整体发灰/偏色** | 跨 VAE 编码解码或低步重绘导致色域漂移 | 启用 SG-05 内置 **MKL ColorMatch（`strength=0.65`）** 自动锁回 Pass 1 色彩分布 |
| **11** | **角色四视图背面一片纯黑或与正面服装对不上** | 提示词未写背面物理锚点，或用了强侧逆光遮挡服装接缝 | 在 `sheet` 提示词补充**背面三要素**（脊柱中轴锚点 + 破对称衣摆 + 后腿线条）并锁定中性平光 |
| **12** | **游戏 UI 按钮或面板拉宽后四角圆弧被拉扁** | 原始部件四边全是花纹、没有笔直纯色段供九宫格拉伸 | 在 `KitView` 检查九宫格拉伸线，点击单部件 `redoPart`，提示词强调“四角装饰 + 四边笔直均匀边条” |

---

## 4.3 10 点出图前自检清单（Pre-Flight Checklist）

正式点击「生成」生产成品图或交付商稿前，花 15 秒扫一遍这 10 项：

1. **[ ] 引擎对路**：纯二次元走 `Anima`、东亚自然写实走 `Z-Image`、中文排版/UI 走 `MOSS-Image`、大片原画/真像素/S-Ref 走 `Krea 2`？
2. **[ ] 尺寸合规**：宽高是否为 **16 像素整数倍**？`Anima` 是否落在 `1.0–1.6 MP` 原生窗口？`>= 4 MP` 是否确认走超分链路？
3. **[ ] 采样器与 CFG 匹配**：蒸馏/Turbo 档（Krea 2 Turbo / Z-Image Turbo / Anima Turbo）是否锁死 `CFG 1.0` + `euler`？Anima 精雕是否 `er_sde` + `CFG <= 4.5`？
4. **[ ] 权重总红线**：本阶段所有非蒸馏 LoRA 绝对权重之和是否 **`<= 1.55`**？是否已杜绝同阶段双画风互殴？
5. **[ ] 残留清理**：界面上亮起红星 `*` 的参数是否是你有意识的修改？卸掉旧 LoRA 后是否已删净残留触发词？
6. **[ ] 去形容词检查**：提示词里是否已删掉无意义的 `sexy / epic / 8k masterpiece`，替换为可观测的几何结构、材质粗糙度与光源方向？
7. **[ ] 语言与语法匹配**：给 Anima 的 Danbooru 标签是否全小写且去下划线转空格（仅保留 `score_X`）？给 MOSS 的汉字是否用引号精确标注？
8. **[ ] 主体纯净度**：使用 397 画风或 GPU 画风逆向时，是否已确认 `Keep` 清单里没有混入不需要的原图主体？
9. **[ ] 跨图一致性锚点**：做系列角色或四视图时，Layer 1 画风与 Layer 2 身份硬锚点是否逐字一致（零同义词替换），且已挂上黄金基准图？
10. **[ ] 商业合规与水印**：本次交付若为商业项目，是否已避开非商用的 `krea2-identity-edit`（改用 `MOSS-Image-Edit`），并在负向词保留了去水印/去签名约束？
