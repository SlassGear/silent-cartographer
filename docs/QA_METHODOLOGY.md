# SG-05 安静制图机（The Silent Cartographer）V2.1 — 全项目质检与验收方法规范（QA Methodology）

> **文档状态**：V2.1 基线冻结（与 [QA_SPEC.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/QA_SPEC.md) 配套执行）
> **适用范围**：Krea 2 / MOSS-Image / Z-Image / Anima 四引擎生图管线、397 画风库（Schema v2）、48 套精选配方与 `@variant` 变体、5 轨视觉导演积木、86+ LoRA 生态、GPU/CPU 画风逆向、桌面端 Calm-UI 与 CLI/Agent 闭环。
> **硬件红线**：单卡 12 GB VRAM（RTX 4070 SUPER 基准）全流程零 OOM、跨模型显存 0 MB 残留、安全权重白名单零妥协。

---

## 一、四层验收体系与发布门禁（4-Tier Release Gate）

安静制图机 V2.1 参照业界图像生成评测基准、游戏资产管线量化标准（像素网格锁定、九宫格工程、四视图一致性）以及《Tape Deck》四层自动化门禁架构，建立从**静态数据与三端机械对等 → 6 轴可控消融与画风逆向 → 48 套精选配方实测与视觉终审 → 桌面端 Calm-UI 与双轴 Review** 的四层质量防线。

### 1.1 发布总分公式

项目候选发布版本（Release Candidate）的综合发布得分按以下加权公式计算，**且必须同时满足各层硬性准入门禁**：

$$\text{Overall Release Score} = 0.15 \times \text{Tier1}_{\text{Static\&Parity}} + 0.35 \times \text{Tier2}_{\text{6Axis\&Reverse}} + 0.50 \times \text{Tier3}_{\text{PresetRegression}} \ge 90.0$$

> **一票否决条款**：即使加权总分达到 `90.0`，只要存在以下任意情形即**自动拒绝发布**：
> 1. `Tier 1` 未达 `100.0 / 100` 或存在任意静态 Error / 三端失配；
> 2. `Tier 2` 任一控制轴 `< 90.0` 或 12 图画风逆向均分 `< 90.0`；
> 3. `Tier 3` 任意精选配方存在 `fatal_issues`、水印污染或 100% 细节视觉终审未签字；
> 4. `Tier 4` 客户端 E2E 未 100% 通过，或 Standards / Spec 双视角 Review 存在未清零的 `P0 / P1` 缺陷。

### 1.2 四层门禁矩阵

| 层级 | 验收对象 | 权重 | 准入门禁（Hard Gate） | 自动化执行入口 |
| --- | --- | --- | --- | --- |
| **Tier 1 · 静态数据、真中文与三端机械对等** | 397 画风（Schema v2）、48 精选配方及 `@variant`、30+ 视觉积木、86+ LoRA 注册表、`worker.py == main.cjs == cli.py == SKILL.md` | **15%** | **`100.0 / 100`**，`0 Error`，`0` 悬空引用，`0` 三端偏差 | `qa check-static --json` + `unittest`（含 `test_cli_parity.py`） |
| **Tier 2 · 6 轴控制力消融 + 12 图画风逆向** | 6 大控制变量消融实验（含 Anima、5 轨积木、LoRA 单调性、双阶去塑料感、真像素网格、局部重绘零漂移）+ 12 图 GPU/CPU 识图反推 | **35%** | **6/6 轴全通且每轴 `≥ 90.0`**；GPU 识图反推 **`≥ 90.0`**（CPU 兜底 **`≥ 82.0`**） | `qa check-reverse --json` + 6 轴消融脚本 |
| **Tier 3 · 48 精选配方实测 + 100% 细节视觉终审** | 48 套精选配方（覆盖 12 分类及 Anima / 像素 / 游戏 UI / 四视图 / 4K 超分）跑 7 域客观 QA + 导出 100% 细节拼图人工/多模态复核 | **50%** | **48/48 全员 `≥ 90.0`（S/A 级）**，`0 fatal_issues`，`0` 水印污染，视觉终审全签收 | `qa check-presets --json` + 100% 细节拼图核验 |
| **Tier 4 · 客户端 Calm-UI、既有精品零退化与双轴 Review** | TypeScript + Vite 构建、既有 `workflow.spec.mjs`（含 `PixelImage` 整数倍缩放、5 视口零溢出、中文纯净）、Calm-UI 10 红线、`US-1~US-7` E2E、Standards + Spec 双视角 Review | **强制前置闸门** | **100% PASS**，`P0 / P1` Review 缺陷 **`= 0`** | `npm --prefix desktop run build && SILENT_CARTOGRAPHER_TEST_BACKEND=fixture npm --prefix desktop test` |

### 1.3 等级划分（Grade Ladder）

| 等级 | 区间 | 语义与流转动作 |
| --- | --- | --- |
| **`S`** | `95.0 – 100.0` | 旗舰母带级，可直接纳入精选配方 / 宣传样张 / 生产交付 |
| **`A`** | `90.0 – 94.9` | **发布准入达标线**（精选配方、回归基准与新能力上线最低门槛） |
| **`B`** | `80.0 – 89.9` | 可用但未达发布线；界面展示 `QaDrawer` 诊断并建议执行 `fix_action` 或微调参数重跑 |
| **`C`** | `≤ 79.9` | **不合格 / 硬否决封顶区间**；存在任一 `fatal_issues` 时强制 `total_score = min(raw, 79.9)`、`grade = "C"`、`passed = False` |

> **与旧版单图接口的兼容说明**：V1 旧版单图探索性生成允许 `total_score >= 85.0` 的宽松通过提示；V2.1 区分两级门槛——**发布准入与回归基准（`release_gate`）严格要求 `>= 90.0`（S/A 级）且零 `fatal_issues`**，交互式草稿单图默认同样采用 `>= 90.0` 为高质量绿标、`80.0–89.9` 为可一键修复的黄标、`< 80.0` 或有 `fatal_issues` 为红标阻断。

---

## 二、共享内核 + 7 域可插拔 QA 分析器架构

单一图像评价函数无法同时公平衡量**写实概念画**、**Anima 二次元赛璐珞**、**64×64 硬网格真像素精灵**、**四视图设定表**、**局部遮罩重绘**、**九宫格游戏 UI** 与 **4K/6K 超分母带**。例如：真像素精灵要求硬阶梯边缘与有限色板，若套用通用平滑度或高频细节公式会误罚；四视图要求纯白背景，若套用通用直方图饱满度公式会误报过曝。

因此，V2.1 将 `src/silent_cartographer/qa.py` 重构为 **共享内核（Shared Core）+ 7 域可插拔分析器（Domain Analyzers）**（实现分布在 `qa.py`、`qa_domains.py`、`qa_linter.py`、`qa_gate.py`）：

```mermaid
flowchart LR
    REQ["生成前配方 / 提示词"] --> D1["Domain 1: pre_render_linter\n(0-GPU 拦截与自动平衡)"]
    D1 -->|PASS| GEN["四引擎渲染管线\nKrea2 / MOSS / Z-Image / Anima"]
    GEN --> CORE["Shared Core (qa.py)\n分辨率/影调/裁剪/统一契约/两级严重度"]
    CORE --> D2["Domain 2: concept_style\n(概念/画风/姿势/Anima)"]
    CORE --> D3["Domain 3: pixel_art\n(真像素网格/色板/二值Alpha)"]
    CORE --> D4["Domain 4: character_sheet\n(四视图面板/基线/白底/一致度)"]
    CORE --> D5["Domain 5: edit_inpaint\n(未遮罩零漂移/接缝/有效编辑)"]
    CORE --> D6["Domain 6: ui_kit\n(九宫格/4态Alpha/去溢色/中文)"]
    CORE --> D7["Domain 7: upscale\n(锐度增益/MKL保真/瓦片接缝)"]
    D2 & D3 & D4 & D5 & D6 & D7 --> OUT["统一 QA Scorecard JSON\n+ 可执行 fix_actions"]
    OUT --> GUI["桌面端 QaDrawer\n一键修复按钮"]
    OUT --> CLI["CLI / Agent\nqa apply-fix"]
```

### 2.1 共享内核（Shared Core）职责

共享内核对所有图像产物执行确定性、零 GPU（CPU `< 350 ms`）基础采集与统一契约装配：

1. **基础容器与尺寸检查**：文件存在性、解码完整性、色彩通道（RGB/RGBA）、实际分辨率 `(w, h)` 与期望分辨率/画幅比校验。
2. **通用影调与防崩坏检测**：全局亮度均值与标准差（防死黑/死白/纯灰泥）、高光截断率（`luminance >= 253` 像素占比）与暗部死黑率（`luminance <= 2` 像素占比，纯白底四视图与透明底精灵自动按前景掩码豁免背景区）。
3. **两级严重度聚合与封顶裁决**：统一计算 `breakdown`（四大维度合计 100 分），并执行 `fatal_issues` 硬封顶（`≤ 79.9 / C / passed=False`）与 `warnings` 琥珀提示聚合。
4. **可执行修复动作编排（`fix_actions`）**：将每条诊断映射为结构化 `{op, params}` 动作，供 GUI `QaDrawer` 与 CLI `qa apply-fix` 同源调用。

### 2.2 七大领域可插拔分析器细则

| # | `analyzer_domain` | 适用模式 / 场景 | 核心量化指标与物理红线 | 专属自动修复动作 |
| --- | --- | --- | --- | --- |
| **1** | `pre_render_linter` | 所有模式生成前（0-GPU） | ① **Anima 硬守卫**：`CLIPLoader(type="stable_diffusion")`、宽高 16px 对齐（`w%16==0, h%16==0`）、`CFG ≤ 5.0`（Turbo `≤ 1.5`）；② **Krea 2 Turbo 守卫**：`CFG ≤ 1.5`；③ **互斥 Edit LoRA**：严禁 `krea2_identity_edit_v2` + `krea2_general_edit_v2` 同时满载；④ **同家族 LoRA 权重预算**：总强度 `> 1.55` 琥珀警告、`> 1.65` 过曝高危；⑤ **视觉积木冲突守卫**（黑白×霓虹、像素×浅景深微距等）；⑥ `sheet` 模式 `grounding_px > 0` 警告；⑦ 中文长句误送 Krea 2/Anima 纯英通道检测 | `recipe.patch`、`loras.autoBalance`、`prompt.stripConflict`、`pipeline.switch` |
| **2** | `concept_style` | `concept`、`style`、`pose`、**`anima`** | ① **Laplacian 锐度方差**（防止失焦糊图）；② **影调截断与灰泥检测**（防死黑/过曝/低对比）；③ **角落水印/签名边缘异常检测**（四角 `12%×12%` 区域局部高频文字梯度突变，拦截类似 `@1041...` 画师署名污染）；④ **25% 缩略图剪影可读性**（前景/背景 Otsu 轮廓对比度与连通主体辨识度）；⑤ **灰度明度焦点测试**（Top-10% 最亮像素空间集中度，检验视觉焦点是否被杂乱背景抢走）；⑥ **风格迁移色域响应 `delta_pct`**；⑦ **Anima 专项**：16px 对齐核验 + 赛璐珞/二次元边缘清晰度与低噪点检查 | `recipe.patch`、`seed.reroll`、`pipeline.switch`（如切 `krea2+zimage` 去塑料感） |
| **3** | `pixel_art` | `pixel`（32/64/128/160 精灵与场景） | 全面移植 `pixel-lora-eval` 32 枚 LoRA 实测黄金指标：<br>① **真像素网格锁 `edge_ratio >= 2.0`**（网格边界与格内平均梯度比；`1.45–2.0` 半对齐告警，`< 1.45` 伪像素 mixel）；<br>② **最近邻回缩脏像素率 `dirty_pct <= 12.0%`**（推荐标杆 `<= 5.0%`）；<br>③ **块内一致度 `nn_mae <= 6.5`**（原图与最近邻回缩再放大图的 L1 均值误差，标杆 `<= 2.5`）；<br>④ **硬二值 Alpha**：`semi_transparent_pixels == 0`（任何 `0 < α < 255` 均视为半透明抗锯齿污染）；<br>⑤ **调色板约束**：`unique_colors <= max_colors` 且前景非空；<br>⑥ **主体贴边裁切 `touches_edge`**（前景接触画布外边缘像素占比检测，防止精灵头脚/武器被砍断）；<br>⑦ **孤立 1px 噪点比例**（8-邻域全透明的 1px 孤立杂点占比 `<= 0.5%`） | `pixel.regrid`、`pixel.requantize`、`pixel.stripOrphans`、`recipe.patch` |
| **4** | `character_sheet` | `sheet`（角色四视图设定表） | ① **横幅画幅比**：`w / h >= 1.30`（确保 4 面板横向不拥挤）；<br>② **4 面板独立前景检测**：横向四等分区每区均含独立非空前景主体，且面板间隔离清晰无重叠串框；<br>③ **头顶-脚底基线一致度**：正面/侧面/背面三全身面板的头顶 Y 与脚底 Y 最大偏差 `<= 4.5%` 画布高；<br>④ **纯白背景洁净度**：外框与隔离带纯白占比（`L >= 245`）`>= 92%`（杜绝 `grounding_px > 0` 带来的源背景残留）；<br>⑤ **跨面板身份色彩一致度**：4 面板前景 HSV/Lab 主色直方图 Bhattacharyya 相似度 `>= 0.78` | `recipe.patch`（强制 `grounding_px=0`）、`seed.reroll` |
| **5** | `edit_inpaint` | `edit`、`inpaint`（含 `anima_inpaint`） | ① **未遮罩区零漂移 `outside_mae <= 8.0`**（在 `mask == 0` 区域与源图的 RGB 平均绝对误差，严格保障未涂抹区域像素级保真；`> 12.0` 触发 `fatal_issues`）；<br>② **遮罩边界接缝连续度 `seam_gradient_ratio <= 2.2`**（遮罩内外 4px 过渡带梯度相对周边自然纹理的比值，拦截“贴纸硬边”）；<br>③ **遮罩内有效编辑率 `inside_delta_mae >= 4.0`**（防止重绘幅度过低导致“改了个寂寞”） | `inpaint.featherMask`、`recipe.patch`（调整 `denoise` / 切换 `moss_edit`） |
| **6** | `ui_kit` | `ui`（`screen` 整屏、`kit` 九宫格套件、`icons` 像素图标） | 继承并强化 `ui_kit.py` 生产校验：<br>① **九宫格角块保护与拉伸轴校验**：验证 `margins (left, right, top, bottom)` 非退化、拉伸带内纹理均匀度（拒绝中间带装饰破坏拉伸）；<br>② **4 态严格 Alpha 一致性**：按钮/页签/物品格的 `normal / hover / pressed / disabled` 四态像素 Alpha 掩码完全一致（`alpha_diff_pixels == 0`）；<br>③ **绿幕/品红去溢色校验**：针对 `#00FF00` / `#FF00FF` 抠图底色检测前景边缘残留色溢比例 `<= 1.5%`；<br>④ **像素 UI 网格锁**：`look == "pixel"` 时强制校验 `edge_ratio >= 2.0` 与有限色数（套件 `<= 48`，整屏 `<= 96`）；<br>⑤ **中文可读性与对比度**（`screen` 模式）：界面文字区域局部对比度与字形边缘清晰度校验 | `ui.redoPart`（单件定向重画保留其余部件）、`ui.rekeyBackdrop`、`pixel.regrid` |
| **7** | `upscale` | `upscale`（4K/6K 母带超分，含 Anima → Krea 2 接力） | ① **目标倍率与像素量达标**：输出分辨率 `>= target_scale × src` 且总像素误差 `<= 5%`；<br>② **高频锐度增益比 `sharpness_gain >= 1.15`**（与源图双三次上采样版本对比 Laplacian 高频方差比，防止“假超分糊大”）；<br>③ **MKL/Lab 色彩保真**：下采样对齐源图后的全局均值 Lab `ΔE <= 6.5`（拦截色偏与对比度塌陷）；<br>④ **USDU 瓦片接缝突变检测 `tile_seam_ratio <= 1.8`**（沿 Tiled VAE / USDU 瓦片边界线 512px 网格扫描梯度突变）；<br>⑤ **12 GB 显存安全核验**：输出 `>= 4 MP` 时确认已启用 `Tiled VAE (512/64)` | `upscale.enableTiledVae`、`upscale.applyMklMatch`、`recipe.patch`（降低超分 `denoise`） |

### 2.3 核心数学公式定义

为保证所有指标在不同平台上 100% 确定性复现，关键量化公式统一定义如下：

1. **真像素网格梯度比（`edge_ratio`，网格尺寸 $c \in \{4, 8, 16, 32\}$）**：
   设图像像素矩阵为 $I \in \mathbb{R}^{H \times W \times 3}$，沿水平与垂直方向一阶差分 $G_x(y, x) = \|I(y, x+1) - I(y, x)\|_1$、$G_y(y, x) = \|I(y+1, x) - I(y, x)\|_1$。寻找最优相位 $(p_y, p_x) \in [0, c-1]^2$：
   $$\text{edge\_ratio}_x = \max_{p_x \in [0, c-1]} \frac{\text{mean}\{G_x(y, x) \mid x \equiv p_x \pmod c\}}{\text{mean}\{G_x(y, x) \mid x \not\equiv p_x \pmod c\} + \varepsilon}, \quad \text{edge\_ratio} = \min(\text{edge\_ratio}_x, \text{edge\_ratio}_y)$$
   其中 $\varepsilon = 10^{-4}$。`edge_ratio >= 2.0` 表明颜色跳变严格锁定在整数像素格边界。

2. **最近邻回缩一致性（`nn_mae` 与 `dirty_pct`）**：
   将原图按检测相位 $(p_y, p_x)$ 与格宽 $c$ 进行格心采样得低分辨率真像素图 $S$，再以最近邻插值放大回原尺寸得 $\hat{I}$：
   $$\text{nn\_mae} = \frac{1}{3HW} \sum_{y,x,k} |I(y,x,k) - \hat{I}(y,x,k)|, \quad \text{dirty\_pct} = \frac{100}{HW} \sum_{y,x} \mathbb{I}\!\left(\max_{k \in \{R,G,B\}} |I(y,x,k) - \hat{I}(y,x,k)| > 15\right)$$

3. **局部重绘未遮罩区零漂移（`outside_mae`）**：
   设原图为 $I_{\text{src}}$，重绘结果为 $I_{\text{out}}$，二值编辑掩码为 $M \in \{0, 1\}^{H \times W}$（`1` 表示允许重绘，`0` 表示锁定保留），$\Omega_0 = \{(y,x) \mid M(y,x) = 0\}$：
   $$\text{outside\_mae} = \frac{1}{3|\Omega_0|} \sum_{(y,x) \in \Omega_0} \|I_{\text{out}}(y,x) - I_{\text{src}}(y,x)\|_1$$

4. **超分高频锐度增益（`sharpness_gain`）**：
   将源图以 Bicubic 插值放大至与超分图同尺寸得到基线 $I_{\text{bicubic}}$，在灰度图上计算 $3\times 3$ Laplacian 算子方差 $\text{Var}(\nabla^2 Y)$：
   $$\text{sharpness\_gain} = \frac{\text{Var}(\nabla^2 Y_{\text{out}}) + \varepsilon}{\text{Var}(\nabla^2 Y_{\text{bicubic}}) + \varepsilon}$$

5. **灰度明度焦点集中度（`value_focus_ratio`）**：
   将图像转为 Rec.709 灰度图 $Y$，取全图最亮前 10% 像素集合 $T_{10}$，统计其落入主体/中心视觉权重区（由显著性或前景掩码加权）的比例。过低说明高光分散在边缘杂乱噪点或边框上，视觉缺乏主次。

---

## 三、双层严重度模型（Two-Tier Severity Model）

借鉴《Tape Deck》V8.6 的分级严重度治理经验，所有 7 个领域分析器统一区分**硬否决缺陷（`fatal_issues`）**与**非阻断建议警告（`warnings`）**，避免将主观审美偏好与硬工程故障混为一谈：

| 严重度层级 | 字段名 | 评分与门禁裁决 | UI 呈现 | 典型触发条件 |
| --- | --- | --- | --- | --- |
| **硬否决上限（Hard-Veto Ceiling）** | `fatal_issues[]` | 只要列表非空，强制：<br>• `total_score = min(raw_score, 79.9)`<br>• `grade = "C"`<br>• `passed = False` | 红色阻断徽章 + `QaDrawer` 置顶高亮 + 禁用“一键晋升为精选配方” | ① 空图 / 全黑全白 / 前景零像素；<br>② 生成前硬冲突（互斥 Edit LoRA、Anima 错误 `CLIPLoader`、非安全权重格式）；<br>③ 严格像素精灵出现半透明抗锯齿污染或伪像素（`edge_ratio < 1.45` 且未走后处理量化）；<br>④ 局部重绘未遮罩区严重漂移（`outside_mae > 12.0`）；<br>⑤ 明显角落水印/画师签名污染；<br>⑥ 四视图缺失面板（`< 4` 有效面板）或 UI 九宫格 4 态 Alpha 不一致 |
| **温和建议警告（Advisory Warnings）** | `warnings[]` | 施加有上限的透明轻扣分（单项 `2.0–8.0` 分，总建议扣分上限 `15.0` 分），**绝不单独触发硬封顶或强制阻断用户保存** | 琥珀色温和提示条 + 附带一键 `fix_action` 建议 | ① 同家族 LoRA 总权重 `1.55 < sum <= 1.65`；<br>② 像素精灵轻微贴边或色数略超 `max_colors`（`+1 ~ +8` 色）；<br>③ 局部重绘未遮罩区轻微漂移（`8.0 < outside_mae <= 12.0`）或轻度羽化接缝；<br>④ 25% 缩略剪影偏弱 / 灰度明度焦点分散；<br>⑤ `sheet` 模式 `grounding_px > 0`；<br>⑥ 风格迁移 `delta_pct` 偏低（迁移幅度保守） |

---

## 四、可执行修复动作契约（Executable `fix_action` Contract）

传统 QA 只给一段冷冰冰的报错文本，逼迫用户自己猜参数。安静制图机 V2.1 强制规定：**每一条可自动修复的 `fatal_issues` 或 `warnings` 都必须附带机器可执行、幂等的 `fix_action: {op, params}` 对象**，由桌面端 `QaDrawer`（一键「修复」按钮）与 CLI/Agent（`silent-cartographer qa apply-fix`）共享同一执行器。

### 4.1 `fix_action` JSON Schema

```json
{
  "id": "fix_balance_lora_weights",
  "issue_code": "lora_weight_budget_exceeded",
  "severity": "warning",
  "label_zh": "一键平衡同家族 LoRA 总权重至 1.35",
  "label_en": "Auto-balance same-family LoRA weights to 1.35",
  "auto_applicable": true,
  "requires_rerender": true,
  "op": "loras.autoBalance",
  "params": {
    "family": "krea2",
    "target_total": 1.35
  }
}
```

### 4.2 标准可执行 `op` 词表（GUI `QaDrawer` 与 CLI `qa apply-fix` 100% 同源）

| `op` | 含义与执行行为 | 典型 `params` | 是否需重渲 |
| --- | --- | --- | --- |
| `recipe.patch` | 按路径原地修补配方参数（如 CFG、分辨率 16px 对齐、`grounding_px=0`、`denoise`） | `{"cfg": 1.0}` / `{"width": 1024, "height": 1024}` / `{"grounding_px": 0}` | 是 |
| `loras.autoBalance` | 按比例缩放同家族激活 LoRA 强度，使总权重落入安全预算（默认 `1.35`） | `{"family": "krea2", "target_total": 1.35}` | 是 |
| `loras.removeConflict` | 移除互斥 Edit LoRA 或异家族冲突条目 | `{"remove_id": "krea2_general_edit_v2"}` | 是 |
| `pipeline.switch` | 切换至匹配引擎或双阶桥接管线（如切换 `anima` 或 `krea2+zimage` 去塑料感） | `{"pipeline": "anima", "full_image_polish": true}` | 是 |
| `prompt.stripConflict` | 移除触发视觉积木冲突的积木 ID 或异常标签 | `{"remove_blocks": ["finish-shallow-dof"]}` | 是 |
| `pixel.regrid` | 在 CPU 端重新执行网格相位锁定采样 + 硬二值 Alpha 化 + 孤立 1px 清理 | `{"target_size": 64, "max_colors": 32, "strip_orphans": true}` | **否（瞬时 CPU）** |
| `pixel.requantize` | 按目标色数重新中位切分量化并保持 100% 硬透明通道 | `{"max_colors": 32}` | **否（瞬时 CPU）** |
| `ui.redoPart` | 保留 UI 套件其余合格部件，仅对不合格的单件（如 `button`）重新生成并重建 `ui_kit.json` | `{"artifact_id": "...", "parts": ["button"]}` | 是（局部） |
| `inpaint.featherMask` | 对当前遮罩应用 4–8px 柔化羽化并微调重绘幅度以消除接缝 | `{"feather_px": 6, "denoise": 0.65}` | 是 |
| `upscale.enableTiledVae` | 强制开启 `Tiled VAE (512/64)` 与 CPU MKL 色彩对齐 | `{"tile_size": 512, "overlap": 64, "mkl_strength": 0.70}` | 是 |
| `upscale.applyMklMatch` | 对已生成的超分图在 CPU 端执行零重渲 MKL 色彩校准 | `{"strength": 0.75}` | **否（瞬时 CPU）** |
| `seed.reroll` | 保留全部锁定参数，仅递增/随机更换种子重跑（用于消除偶发水印或肢体偶发异常） | `{"seed_delta": 1}` | 是 |

### 4.3 安全与幂等性约束

- 所有 `fix_action` 必须通过白名单 `ALLOWED_FIX_OPS` 校验，禁止执行任意 Shell 命令或写工作区外路径。
- 非重渲类修复（如 `pixel.regrid`、`upscale.applyMklMatch`）必须产出新的版本化产物并保留原产物可撤销，**严禁静默覆盖用户的原始输入文件**。
- 同一 `fix_action` 连续应用两次不得放大破坏或产生循环震荡（幂等收敛）。

---

## 五、Tier 2：6 轴可控消融实验协议（6-Axis Controlled Ablation）

为避免“系统看似能出图，但切换画风/积木/强度其实不听指挥”，V2.1 采用严格的**单变量控制 A/B 消融协议**：在每个测试轴内固定种子、画幅与基础主体，仅改变目标控制变量，并结合客观图像测量打分（每轴满分 100 分，准入线 `≥ 90.0`）。

| 消融轴 | 控制变量设计（固定种子与基础主体） | 客观量化验收判据 | 满分 / 达标线 |
| --- | --- | --- | --- |
| **轴 1 · 画材与 LoRA 风格响应（含 Anima）** | 固定主体「雪崖执剑银发少女」，对比：① Krea 2 写实电影概念 vs ② Krea 2 油画厚涂 vs ③ **Anima 二次元赛璐珞** vs ④ 挂载风格 LoRA（`strength=0.85`） | ① 四组输出均通过 `concept_style` QA（`≥ 90`）；② Anima 组 16px 对齐且高频线条密度/色彩饱和度分布与写实组显著分离（Lab 色彩直方图距离 `≥ 0.25`）；③ LoRA 组相对基线 `delta_pct ≥ 12%` 且无水印污染 | `100 / ≥ 90.0` |
| **轴 2 · 5 轨视觉导演积木独立生效** | 固定主体与引擎，逐轨开启单项积木并对比无积木基线：`medium`（水彩/版画）、`lighting`（逆光丁达尔）、`camera`（仰拍广角）、`palette`（低饱和哥特黑白 vs 霓虹赛博）、`finish`（胶片颗粒） | ① 5/5 轨编译产物 100% 注入对应中英文/Anima 描述词且无冲突报错；② 至少 4/5 轨实测图像指标呈现预期方向变化（例如 `palette` 哥特黑白饱和度均值 `< 22%` 而霓虹组 `> 45%`，`lighting` 逆光轮廓对比度上升）；③ 全部单图 `≥ 90` | `100 / ≥ 90.0` |
| **轴 3 · LoRA 强度单调性扫描** | 固定主体、LoRA 与种子，执行四连强度扫描 `s ∈ {0.0, 0.5, 0.8, 1.1}` | ① 相对 `s=0.0` 基线的视觉偏移距离 $d(s)$ 严格满足单调递增 $0 = d(0.0) < d(0.5) < d(0.8) < d(1.1)$（允许相邻高档极小平台容差 `≤ 1%`）；② `s=0.8` 档无过曝/炸图且 `qa >= 90`；③ 自动权重预算条在叠加强度 `> 1.55` 时正确触发提示 | `100 / ≥ 90.0` |
| **轴 4 · 双阶中英构图与去塑料感双采** | ① `moss+krea2`：用中文提示词指定精确左右构图与场景文字/元素，英文指定材质工艺；② `krea2+zimage`：对比纯 Krea 2 vs 开启 `full_image_polish`（Z-Image 全图 `denoise=0.25`）东亚人像 | ① 双阶通道触发词 0 串台（Krea 2 英文触发词不污染 MOSS 中文通道）；② `full_image_polish` 组皮肤区域过曝塑料高光占比下降且中频微纹理自然度提升；③ 两组单图 `≥ 90` 且跨阶段 `/free` 后峰值 VRAM `≤ 11.5 GB` | `100 / ≥ 90.0` |
| **轴 5 · 像素画真网格锁与抠图纯度** | 固定精灵主体，实跑 `pixel` 模式（`64×64` 与 `128×128`，含 Krea 2 与 MOSS `3024672` 真像素 LoRA） | ① 原始扩散输出 `edge_ratio >= 2.0`、`dirty_pct <= 12%`；② 编译后成品 `semi_transparent_pixels == 0`、`unique_colors <= max_colors`、孤立 1px 噪点 `<= 0.5%`、无贴边裁切；③ 整数倍放大 4× 零插值模糊；④ 单图 `≥ 90` | `100 / ≥ 90.0` |
| **轴 6 · 局部重绘未遮罩保真与边界融合** | 固定源图与 15%–25% 面积局部遮罩（替换服饰/配饰/手部），实跑 `inpaint` 与 `anima_inpaint` | ① 未遮罩区 `outside_mae <= 8.0`（标杆 `<= 2.0`）；② 遮罩接缝梯度比 `seam_gradient_ratio <= 2.2`；③ 遮罩内有效变化 `inside_delta_mae >= 4.0`；④ 单图 `≥ 90` | `100 / ≥ 90.0` |

---

## 六、Tier 2：12 图跨画风逆向评测基准（Style Reverse Benchmark）

GPU 全力版画风逆向流水线（`L1 Lab 色板与像素网格 + L2 Qwen3-VL-4B/8B GGUF GBNF 强 JSON + L3 WD-EVA02-Large-Tagger-v3 ONNX + L4 CSD-ViT-L 风格检索`）及 CPU/Fixture 兜底路径，均需通过**12 张跨流派真值基准图**评测（`qa check-reverse --json`）。

### 6.1 12 图基准覆盖矩阵

| 编号 | 基准类别 | 核心考察点 | 预期推荐引擎 |
| --- | --- | --- | --- |
| `R01` | 现代二次元赛璐珞立绘 | `is_anime_or_2d=true`、WD-EVA02 标签命中、Anima 混合句法 | `anima` |
| `R02` | 90s 复古 OVA 赛璐珞 | 胶片颗粒/暖色偏移 DNA、非现代厚涂误判 | `anima` |
| `R03` | 64×64 硬网格真像素角色精灵 | L1 `edge_ratio >= 2.0` 自动识别真像素、色板还原 | `krea2_pixel` |
| `R04` | HD-2D 像素 RPG 场景 | 区分半对齐 HD-2D 与纯 1:1 网格、推荐 MOSS HD-2D LoRA | `moss` |
| `R05` | 东亚自然光写实人像 | 肤质/自然光/浅景深还原、正确路由 Z-Image / 双采 | `zimage+krea2` |
| `R06` | 暗黑低饱和哥特概念原画 | 低饱和天花板（`< 25%`）识别、材质粗糙度分级提取 | `moss+krea2` |
| `R07` | 中国水墨/国风工笔插画 | 留白/宣纸/水墨晕染中文描述质量、非西式油画误判 | `moss+krea2` |
| `R08` | 赛博朋克霓虹雨夜街景 | 高对比冷暖色板（青蓝/品红）、湿润地面反射光影 | `krea2` |
| `R09` | 古典油画厚涂厚笔触肖像 | 画材（`oil impasto`）与伦勃朗侧光精准剥离 | `krea2` |
| `R10` | 吉卜力水彩绘本风景 | 手绘水彩纸纹 + 柔和自然光 + 清新色板 | `anima` / `krea2` |
| `R11` | PS1 240p 低多边形复古 3D | 识别 Low-Poly 几何面与复古抖动，不误判 2D 像素 | `moss` |
| `R12` | 中文奇幻游戏 UI 界面整屏 | 识别正面平视 2D UI 结构与边框材质，推荐 MOSS UI | `moss` |

### 6.2 100 分制评分维度与准入阈值

| 评分维度 | 权重 | 量化计算规则 |
| --- | --- | --- |
| **A. 色板与低层物理特征精度（Palette & L1 Metrics）** | **25 分** | 主色 Lab 6 色板与真值色板的匈牙利最优匹配平均 $\Delta E_{00}$：`≤ 10` 满分、`≤ 18` 得 `20`、`≤ 26` 得 `14`；像素图 `is_true_pixel` 判定正确占 `5` 分 |
| **B. 画材、光影与引擎路由召回（Medium / Lighting / Engine）** | **25 分** | `style_dna`（画材笔触 / 光影氛围 / 色彩情绪 / 推荐积木）命中真值概念簇比例占 `18` 分；`recommended_engine` 命中允许集合占 `7` 分 |
| **C. 397 画风与 86+ LoRA 检索召回（Top-5 Match Recall）** | **25 分** | 目标画风分类命中 Top-1 得 `15` 分（Top-3 得 `12`、Top-5 得 `9`）；目标相关 LoRA 或二次元标签命中 Top-5 得 `10` 分 |
| **D. 画风-主体剥离纯度与生成前 Lint（Disentanglement & Lint）** | **25 分** | `style_prompt_en/zh` 零主体名词泄漏占 `10` 分；`subject_prompt_en/zh` 完整保留画面主体占 `5` 分；三路策略（`stay_close / fresh_twist / mashup`）编译产物全部通过 `pre_render_linter` 占 `10` 分 |

- **GPU 全力模式准入线**：12 图平均分 **`≥ 90.0 / 100`**，单图最低 **`≥ 80.0`**，且 VLM 子进程释放后显存净增量 **`= 0 MB`**。
- **CPU / Fixture 零显存兜底模式准入线**：12 图平均分 **`≥ 82.0 / 100`**（确保无 GPU 环境下 CI 与离线体验稳定可用），零崩溃、零非法 JSON。

---

## 七、强制 100% 细节裁切人工 / 多模态视觉终审规则

自动化数值指标能捕获 90% 的工程故障，但永远无法单独替代眼睛对**五官神态、手部解剖、衣褶逻辑、二次元线条自然度、像素美学与 UI 排版韵律**的最终裁决。参考 `design-runbooks` 的 12 项视觉红线与灰度/剪影审图方法论，本规范确立不可跳过的**100% 细节终审制度**：

### 7.1 必须自动导出的视觉核验拼图（Contact Sheets）

每次 Tier 3 精选配方回归或重大引擎升级（如 Anima 接入、双采改动），QA 流水线必须自动导出以下 **4 类无损检查板**：

1. **100% 原始像素细节裁切板（`detail_crops_100pct.png`）**：
   - 人物/立绘类：自动裁切 **面部五官（256×256）**、**手部/武器交接处（256×256）**、**衣领/材质高光交界（256×256）**；
   - Anima 二次元类：额外裁切 **头发丝与线稿闭合交点（256×256）**；
   - 4K/6K 超分类：额外裁切 **USDU/Tiled VAE 512px 接缝跨区条带（512×128）**；
   - 严禁压缩缩放，必须 1:1 原始像素呈现。
2. **真像素 1× + 4× 最近邻对比板（`pixel_grid_inspect.png`）**：
   - 并排展示 1× 原寸精灵、4× 最近邻放大图（叠加 1px 半透明网格开关）、纯黑底与浅灰棋盘格底透明通道检查图。
3. **灰度明度焦点与 25% 缩略剪影板（`value_and_silhouette.png`）**：
   - 按 `design-runbooks` 规范自动生成：① Rec.709 灰度图（高亮标注 Top-10% 亮度区检验视觉焦点）；② 25% 缩略图与纯黑剪影图（检验大轮廓地标是否一眼可辨）。
4. **UI 九宫格实拉与 4 态对照板（`ui_nineslice_inspect.png`）**：
   - 将每个 UI 部件按 `ui_kit.json` 实际拉伸至 `1.5× 宽`、`2× 高`、`2× 宽高`，并排陈列 `normal / hover / pressed / disabled` 4 态与实机背景叠加预览。

### 7.2 视觉终审 8 条一票否决红线（Human / Multimodal Sign-Off）

审查员（或高分辨率多模态视觉审图模型辅助 + 人类终审）逐项勾选，**任一条触发即打回重调**：

1. [ ] **解剖与结构卫生**：无多余/缺失手指、双头双瞳、悬浮武器或断裂衣带。
2. [ ] **材质与防塑料脸**：非写实/写实人像无廉价塑料反光油膜；不同面料具备清晰粗糙度分级；肌肤暗部无发灰脏泥感。
3. [ ] **明度焦点与 25% 剪影**：转灰度后视觉焦点准确落在主体与面部；缩至 25% 仍可瞬间识别主体姿态与轮廓。
4. [ ] **零水印与零伪字**：四角及画面任意位置无画师签名（如 `@...`）、平台 Logo、乱码伪英文/伪汉字。
5. [ ] **Anima 二次元纯正度**：线条干净闭合、色块无脏污噪点、无写实油腻皮肤混入赛璐珞画面。
6. [ ] **真像素网格纯净度**：4× 最近邻下无错位混杂像素（mixel）、无枕头阴影（pillow shading）、无半透明毛边。
7. [ ] **游戏 UI 工程可用性**：九宫格拉伸后四角无变形、边段无拉伸条纹、中文字形端正无缺笔错字、无绿/品红残边。
8. [ ] **四视图与超分保真**：四视图正侧背发色/衣摆/比例严格一致且背面完整；4K 超分无网格瓦片接缝与过度锐化光晕。

---

## 八、低分闭环修复标准操作程序（Closed-Loop Remediation SOP）

当任意单图、控制轴或精选配方出现 `total_score < 90.0` 或 `fatal_issues` 非空时，严格按以下 6 步闭环迭代，禁止盲目碰运气抽卡：

```mermaid
flowchart TD
    S1["1. 读 QA Scorecard\n定位 breakdown 失分项 + fatal_issues / warnings"] --> S2{"2. 存在 auto_applicable\nfix_action?"}
    S2 -->|是 · 非重渲 CPU 修复| S3A["执行 qa apply-fix\n(如 pixel.regrid / upscale.applyMklMatch)"]
    S2 -->|是 · 需调整配方重渲| S3B["执行 qa apply-fix 应用参数补丁\n并先跑 qa check-prompt 确认 0 Error"]
    S2 -->|否 · 视觉/构图级缺陷| S3C["按失分根因手动定向调优\n(去塑料感双采 / 换主控积木 / 局部 Inpaint)"]
    S3A --> S4["3. 复跑 qa evaluate\n+ 100% 细节图目检"]
    S3B --> S4
    S3C --> S4
    S4 --> S5{"4. total_score >= 90.0\n且 fatal_issues == 0?"}
    S5 -->|否| S1
    S5 -->|是| S6["5. 固化配方/预设 + 补充回归单测\n6. 更新 docs/QA_REPORT.md 与 qa_benchmark_summary.json"]
```

### 常见根因 → 定向处置速查表

| 诊断现象 / 报错码 | 根因定位 | 首选处置动作 |
| --- | --- | --- |
| `lora_weight_budget_exceeded` / 过曝伪影 | 同家族多枚 LoRA 强度叠加 `> 1.55` 导致潜空间梯度爆炸 | 调用 `loras.autoBalance` 缩放至 `1.35`，或用四连强度对比条定档 |
| `krea2_turbo_high_cfg` / 画面油腻塑料感 | Krea 2 Turbo 使用了 `CFG > 1.5`，或单 Krea 2 渲染东亚人像皮肤过塑 | 先复位 `CFG = 1.0`；人像类启用 `krea2+zimage` 的 `full_image_polish`（`denoise=0.25`） |
| `anima_resolution_unaligned` / `anima_high_cfg` | Anima 宽高未按 16px 对齐或 `CFG > 5.0` / Turbo 下 `CFG > 1.5` | 执行 `recipe.patch` 对齐 16px 与规范 CFG（精雕 `4.5` / Turbo `1.0`） |
| `pixel_fake_grid`（`edge_ratio < 2.0`） | 使用了非网格像素插画 LoRA 或未对齐格宽 | 切换真像素锁死 LoRA（`k2-pixel64` / `3024672`），或执行 `pixel.regrid` 强制格心采样 |
| `inpaint_outside_drift`（`outside_mae > 8.0`） | 全图潜空间编码解码或羽化过宽导致未遮罩区漂移 | 在像素空间按掩码做硬保护合成（原图未遮罩区直拷 + 边界窄羽化），执行 `inpaint.featherMask` |
| `corner_watermark_anomaly` | 某社区 LoRA 携带画师签名先验（如 `@1041...`） | 立刻在注册表标记 `watermark_risk: "high"` 并淘汰出精选配方，当前图用 `seed.reroll` 或 `inpaint` 清除 |
| `sheet_background_leak` | 四视图 `grounding_px > 0` 把参考图背景带入白底 | 执行 `recipe.patch` 设 `grounding_px = 0` 后重跑 |
| `ui_part_fixed_size` / `ui_state_alpha_mismatch` | UI 部件边段中间长出装饰导致无法九宫格拉伸，或按钮 4 态轮廓偏移 | 执行 `ui.redoPart` 仅定向重画该单件，保留其余合格部件 |
| `upscale_tile_seam` | 4K/6K 超分瓦片重叠过小或 `denoise` 过高 | 执行 `upscale.enableTiledVae`（512/64）并下调超分 `denoise` 至 `0.20–0.32` |

---

## 九、与 `QA_SPEC.md` 的分工与演进纪律

- 本文档（`docs/QA_METHODOLOGY.md`）定义**方法论、数学公式、7 域架构、消融实验设计与视觉审图 SOP**；
- [QA_SPEC.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/QA_SPEC.md) 定义**机器强制执行的 12 条硬准入规则（Rule 1–12）、精确扣分表、JSON 输出 Schema、CLI 退出码与双视角签收清单**。
- 任何新增引擎、模式、预设、视觉积木或逆向模型上线前，必须在 `docs/QA_REPORT.md` 与 `docs/qa_benchmark_summary.json` 中落盘实测分数，严禁“未打分即发布”。
