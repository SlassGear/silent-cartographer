# SG-05 安静制图机（The Silent Cartographer）信息架构与 Calm-UI 设计规范（V2.1）

> **文档状态**：V2.1 正式冻结基线（Wave 0 权威规范）  
> **适用范围**：`silent-cartographer/desktop/ui/*`、`desktop/components/*`、`desktop/tests/*` 及对应三端数据契约  
> **设计谱系**：整合 **HCI 渐进式披露（NN/g ≤ 2 层原则）**、**Hick / Fitts / Gestalt 亲和性法则**、**SG-03 Tape Deck V9.2 Calm-UI 工作台范式** 与 **SG-04 Shot Rail V2 工程严苛度**，并在 100% 保留 SG-05 全部既有精品生产力（8 大模式拖放链式流转、397 画风库、真像素锻造、游戏 UI 九宫格工坊）的基础上，面向 **Krea 2 + MOSS-Image + Z-Image + Anima** 四引擎黄金栈与 **GPU 全力画风逆向** 完成系统性演进。

---

## 一、四级信息层级模型（T0 – T3）

SG-05 V2.1 将全站视觉信息严格划分为 **T0 – T3** 四个层级。每个界面元素必须明确归属唯一层级，遵循「高优常驻、语境显露、按需即走、运维隔离」四项原则：

| 层级 | 定位 | 视觉权重与显露规则 | SG-05 V2.1 典型界面载体 |
| :---: | :--- | :--- | :--- |
| **T0** | **核心主任务（Primary Canvas & Execution）** | 常驻可见、最高视觉对比度、单视口实心主 CTA **`≤ 1` 个**，任何分辨率下必须 100% 位于视口内 | ① 顶栏 **保真型 Mode Deck（`.tabs`）** 与 **「简洁创作 / 专业工坊」双视野切换**；<br>② 左侧 **`RecipePanel`** 核心焦点（模式标题 + 源图槽 + 主提示词框 `prompt-input` + Inline 快速画风精选条）；<br>③ 左下角常驻 **`RunBar`**（配方摘要 + 主生成按钮 `generate-btn` + `再来一张 vary-btn`）；<br>④ 中央 **`Stage`** 主画布（预览 / `KitView` / `PixelImage` / `MaskCanvas` / `CompareSlider` / `StrengthStripView` / `StyleReverseView`）；<br>⑤ 底部图形化 **`StatusBar`（`h-7`）** 与右侧 **`History`（Shot Rail）** 缩略图轨 |
| **T1** | **当前工作上下文（Active Working Context）** | 仅在与当前模式、当前引擎或当前运行态直接相关时显现；低噪中性、等宽数字（`tabular-nums`）、零重复渲染 | ① 模式专属核心控件（如 `ui` 的产品形态切换 `ui_screen / ui_kit / ui_icons`、`pixel` 的 `32/64/128` 网格与透明抠图、`concept` 的画幅比例与批量开关）；<br>② **5 轨视觉导演积木（`VisualBlockBar`）** 与 **无痛 LoRA 效果器（`LoraPedalboard`）**（专业视野默认显现，简洁视野按需轻展开）；<br>③ 确定性冲突守卫提示条（如像素纯净守卫、Anima `CFG > 5`、同家族 LoRA 权重 `> 1.55` 预警 + 一键 `自动平衡`）；<br>④ `Stage` 顶栏视图切页（`preview / kit / compare / mask / panels / graph`）、可点击 `qa-badge` 分数徽标与底部 `chain-bar` 链式流转条；<br>⑤ `StatusBar` 中区实时步数进度条（`Stage 1/2 · 18/32 步` + 一键 `取消`）与静息态配方脉冲 |
| **T2** | **按需控制与辅助说明（On-Demand Controls & Popovers）** | 静息态零占位，**1 次交互**直达，用完点击外部或按 `Esc` 立即退场；最大嵌套深度 **`≤ 2` 层** | ① 全屏/居中 **`UnifiedStyleDeck`（`style-modal`）**：397 纯净画风 + 48 套精选配方（含 `@variant` 胶囊）；<br>② 全局单例视口钳制 **`?` `InfoPopover`**（大白话解释四大引擎、Anima 商用说明、CFG/步数/重绘/九宫格/像素网格/LoRA 强度）；<br>③ 可点击 **`QaDrawer`** 7 域诊断抽屉（带一键 `修复` 按钮直连 `qa.applyFix`）；<br>④ `StatusBar` 向上弹出且视口钳制的 **`StatusPopover`**（显存遥测 / 偏离默认清单 / 风格锁管理）；<br>⑤ 原地高对比红星 **`*`（`.modified-star`）** + 字段旁单项复位 **`↺`** + `Ctrl+K` **`SettingsFinder`** 全局参数快搜；<br>⑥ 折叠态 `AdvancedSettings`（`advanced-settings`）、Shot Rail 卡片 `⋯` 菜单、舞台 100% 放大镜面板与 **四连强度对比条（`StrengthStripView`）** |
| **T3** | **系统部署与深度配置（System, Models & Setup）** | 隔离至右侧独立停靠的 **`预设与模型库`（`tab-loras` / `LoraHub`）** 子页与 `AboutDialog`，创作主画布零占位（仅缺少必填权重时在 `notice` 给出 1 键直达 `notice-install` 按钮） | ① 模型管理器（`lora-models-panel`：`core-krea2 / core-moss / core-zimage / core-anima / pack-anima-lllite / pack-style-reverse / pack-sr-upscalers`）；<br>② 本地与在线 LoRA 商店、后台流式下载队列、URL/Civitai 解析器与 **Civitai Token 安全抽屉**（`0600` 落盘不回显）；<br>③ 本地/远端 ComfyUI 路由切换、数据目录与模型目录管理、`导出 ai-toolkit 训练套件`、GPU 识图反推档位切换（`Qwen3-VL-4B 默认` / `8B 精析`） |

### 空间骨架与视觉流向（桌面三栏 + 顶底双轨）

```mermaid
flowchart TB
    TOP["Topbar (h-11): BrandLockup | 项目选择 + 新建 | 简洁创作/专业工坊视野切换 | 引擎徽标 · 主题(3) · 语言(2)"]
    DECK["Mode Deck (.tabs): [创作: 概念·风格·四视图·姿势·像素·游戏UI] | [精修: 编辑·超分] | [画风逆向]  --->  [预设与模型库]"]
    subgraph BODY["Workbench (.workbench) 或 全页视图 (StyleReverseView / LoraHub)"]
        direction LR
        LEFT["左侧边栏 (.side-panel)\nRecipePanel (提示词 + Inline画风条 + 5轨积木 + LoRA效果器 + 核心/高级参数)\n+ RunBar (配方摘要 + 再来一张 + 唯一主CTA 生成)"]
        CENTER["中央舞台 (.stage)\nStageToolbar (视图切页 · 放大镜 · 可点击QA徽标 · 导出)\nStageView (预览/100%放大镜/KitView/PixelImage/MaskCanvas/任意A-B/四连条)\nChainBar (一键链入下一模式)"]
        RIGHT["右侧 Shot Rail (.history)\n项目风格锁指示 · 收藏/筛选\n拖拽排序/拖至ModeDeck/任意两图勾选A-B/一键回载配方/⋯导出SG-01&SG-04"]
    end
    BAR["底部 StatusBar (h-7): [引擎LED · GPU显存条 · 本地/远端] | [实时Step进度+取消 / 配方脉冲] | [* N 偏离 · 风格锁 · Ctrl+K]"]

    TOP --> DECK --> BODY --> BAR
```

---

## 二、十条可自动断言的 Calm-UI 量化红线

所有 10 条红线均为 **Wave 2D（`desktop/tests/calm-ui-v2.spec.mjs` + `desktop/tests/workflow.spec.mjs`）** 中的硬门禁自动化 Playwright 断言，任何一条失败即阻断合入与发布。

| # | 红线名称 | 量化指标与硬门槛 | 覆盖矩阵与自动断言规则 |
| :-: | :--- | :--- | :--- |
| **R1** | **全视口零横向溢出 & 主 CTA 可达** | `scrollWidth <= clientWidth + 1`（`0` 溢出）；`generate-btn` 100% 在视口内（`ratio: 1`） | 覆盖 **5 大视口**：`960×680`、`960×700`、`1280×720`、`1440×900`、`1920×1080`；覆盖全部 **9 个主工作视图**（`concept / style / sheet / pose / pixel / ui / edit / upscale / reverse`）及 `loras` 库页；扫描容器清单：`document.documentElement, .topbar, .tabs, .recipe-panel, .action-bar, .stage, .stage-toolbar, .chain-bar, .history, .status-bar`。 |
| **R2** | **三主题 WCAG AA 对比度达标** | 正文、标签、徽标、原地红星 `*`（`.modified-star`）、选中态胶囊对比度 **`>= 4.5:1`**；大字/图形元素 **`>= 3.0:1`** | 覆盖全部 **3 套主题**：`light`、`.dark`（`dark`）、`[data-theme="slassgear"]`（`slassgear` + `.dark`）。三主题下 `modified-star`、冲突预警条、QA 红/琥珀/绿态均需独立色值令牌并经自动化相对亮度脚本校验。 |
| **R3** | **中文界面零英文漏翻纯净门禁** | `lang="zh-CN"` 下界面可见文本中**未在白名单内的 ≥3 字母英文词 = `0` 个** | 沿用并升级 `workflow.spec.mjs` TreeWalker 断言，白名单严格限定为技术专名与品牌词：**`/^(LoRA|LoRAs|NSFW|QA|EN|PNG|JPG|WEBP|MOSS|Krea|Image|ComfyUI|SG|Apache-?|MOSS-Image|Z-Image|Anima|Civitai|GGUF|ONNX|VRAM|GPU|CPU|RGB|RGBA|Hex|px|MP|CFG|DMD|Ctrl|K|png|Turbo|Raw|VAE|S-Ref|HD-2D|PS1|OVA|UI|A\/B)$/`**（显式纳入 **`Anima`** 品牌名，排除 `.setting-raw, .topbar, script, style, svg, .history-card, [data-testid=source-slot], [data-code-literal]`）。 |
| **R4** | **单视口实心主 CTA 预算** | 任意时刻当前可见视口内实心主按钮（`data-cta="primary"` / `bg-primary`） **`<= 1` 个** | 创作工作台唯一主 CTA 为 `RunBar` 中的 `generate-btn`；全页 `StyleReverseView` 唯一主 CTA 为其主出口按钮；打开强模态框（如 `style-modal`）时模态内至多 1 个实心主 CTA。`vary-btn`、导出、链式流转、修复按钮统一采用 `outline` / `secondary` / `ghost`。 |
| **R5** | **零常驻多行黑话段落** | 卡片、表单与参数区常驻多行技术解释文本 **`= 0` 处** | 禁止在 `RecipePanel`、`LoraPedalboard`、`StyleReverseView` 内堆砌 `> 1` 行的灰色技术说明段落（如 `> 40px` 高度的 `.setting-hint` 说明块）。所有原理与参数解释必须收纳进视口钳制的 **`?` `InfoPopover`**，页面静息态仅保留简洁标签或单行状态提示。 |
| **R6** | **卡片静息态低噪密度上限** | 静息态列表/图鉴/历史卡片可见元数据徽章 **`<= 3` 个**、静息态行操作按钮 **`<= 2` 个** | 适用于 `UnifiedStyleDeck` 画风/配方卡、`LoraPedalboard` 槽位卡、`LoraHub` 清单卡与 `History` Shot Rail 卡片。次级动作（删除、重命名、导出至 SG-01/SG-04、设为项目风格锁等）收敛至零位移悬停操作组并完整镜像于 `⋯` 菜单（触屏禁用透明悬停误触）。 |
| **R7** | **零悬停布局抖动（Zero Hover Shift）** | 悬停/聚焦/激活任意按钮、卡片、模式标签或幽灵槽引起的边界框偏移 **`= 0 px`** | Playwright 采集 `hover` 前后 `getBoundingClientRect()` 的 `x / y / width / height` 差值必须 `<= 0.5px`；严禁在 `:hover` 中增删边框厚度、改变 `padding` 或动态插入占流 DOM 节点。 |
| **R8** | **单一事实来源与最大两层渐进显露** | 同屏重复控件/重复指标 **`= 0` 处**；渐进披露嵌套深度 **`<= 2` 层** | 例如：显存与引擎连通状态归属底部 `StatusBar`（顶栏不再重复长文字描述）；LoRA 选择不再在 `Advanced` 与外部双份渲染同一列表；渐进披露至多「主面板 → 浮层/抽屉/模态」2 层，禁止「模态内再弹二级模态」。 |
| **R9** | **空态独占引导 & 零遮挡通知浮层** | 已有作品后仍占位的 `start-screen` 或新手横幅 **`= 0` 处**；Toast / `notice` 与 `topbar / tabs / generate-btn / status-bar` 重叠面积 **`= 0 px²`** | 一旦项目产出首个作品或打开图谱，`StartScreen` 自动退场；悬浮通知固定在安全区（绝不覆盖 `generate-btn`、`StatusBar` 或 `stage-toolbar`）。 |
| **R10** | **既有精品功能零删减（Zero Feature Deletion）** | 全部 **8 大核心模式、397 种既有画风 ID、全部既有 `workflow.spec.mjs` 断言与 `data-testid` 100% 存活** | 每次降噪只能做「重新分层、大白话转译、按需显露与体验增强」，绝不允许删除或藏死 `pixel`、`ui`（`KitView` + `PixelImage`）、`sheet`、`pose`、`style`、`edit`、`upscale` 或 `Ctrl+K` 参数快搜、`dry-compile` 图谱调试中的任何一项能力。 |

---

## 三、保真型 Mode Deck 与双视野切换

### 3.1 保真型 Mode Deck（`.tabs`）分组与拖放链式流转契约

SG-05 的最高频专业心智是 **「一图多用、拖放即流转」**。V2.1 100% 保留原有 `create` 与 `refine` 两大模式分组的全部 8 个模式一键直达，在 `refine` 之后并列新增独立分析模式 **`reverse`（画风逆向）**，并将 **`loras`（预设与模型库）** 停靠在最右侧。

| 分组 (`role="group"`) | 模式标签 (`data-testid`) | 中文名 / 英文名 | 接受 Shot Rail 拖入 (`ARTIFACT_DRAG`) | 接受桌面图像拖入 (`TAKES_IMAGE`) | 接受 `.safetensors` 拖入 | 核心职责与主力引擎 |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **`create`（创作）** | `tab-concept` | 概念 / Concept | 否（纯文生图） | 否 | 否（交由 `stage-drop` / 库页） | 4 引擎通用概念原画（`MOSS+Krea2` / `Krea2` / `MOSS` / `Z-Image` / `Anima` / `Krea2→Z-Image 低重绘去塑料感`） |
| **`create`（创作）** | `tab-style` | 风格 / Style | **是**（设为风格参考图） | **是** | 否 | 官方 `krea2_style_ref` 风格迁移 + 双阶风格融合 |
| **`create`（创作）** | `tab-sheet` | 四视图 / Sheet | **是**（设为角色参考图） | **是** | 否 | 角色正/侧/背四视图设定表与 4 面板切片（`view-panels`） |
| **`create`（创作）** | `tab-pose` | 姿势 / Pose | **是**（设为骨架/深度参考） | **是** | 否 | `Z-Image` Union ControlNet 2.1 / `MOSS` 深度 / `Anima-LLLite` 线稿与姿势控图 |
| **`create`（创作）** | `tab-pixel` | 像素 / Pixel | **是**（自动携带源图提示词并切入像素锻造） | 否（像素按描述重绘） | 否 | `krea2_pixel` 32/64/128 硬网格真像素 + 硬二值抠图 + ≤32 色量化 |
| **`create`（创作）** | `tab-ui` | 游戏UI / Game UI | **是**（整屏直链 `ui_kit` 作为风格参考） | **是** | 否 | 中文游戏整屏（`ui_screen`）+ 九宫格 UI 套件（`ui_kit` + `KitView`）+ 像素/手绘道具图标（`ui_icons`） |
| **`refine`（精修）** | `tab-edit` | 编辑 / Edit | **是**（设为主图或 `source_b`） | **是** | 否 | 画笔局部重绘（`MaskCanvas` / `krea2_inpaint` / `anima_inpaint`）与双图换装/融合（`krea2_edit_v2` / `moss_edit`） |
| **`refine`（精修）** | `tab-upscale` | 超分 / Upscale | **是**（设为超分源图） | **是** | 否 | 4K/6K 母带放大（`sr4x_krea2_4k` / `usdu_4k` / `4xNomosWebPhoto_RealPLKSR` / `krea2_dual_15x`，支持 Anima 出图共享 VAE 直连超分） |
| **`analyze`（反推 · 新增）** | `tab-reverse` | 画风逆向 / Reverse | **是**（直接进入该图逆向拆解） | **是**（拖图直达逆向） | 否 | GPU 全力版 3 步画风逆向（`Qwen3-VL + WD-EVA02 + CSD-ViT-L`） |
| **右对齐库区** | `tab-loras` | 预设与模型库 / Library | 否 | 否（误拖报错提示 `.safetensors`） | **是**（`library-drop` 自动安装入库） | 48 精选配方与 397 图鉴、本地/在线 LoRA 库、模型与运行环境管理 |

#### `960px` 窄屏零溢出自适应契约（确保 R1 在 `960×680` / `960×700` 100% 通过）
- 在 `viewport width <= 1080px` 断点下，`.tabs` 自动切换紧凑密度模式：
  1. 隐藏 `.tab-group-name` 文本标签（保留 `role="group"` 与 `aria-label` 无障碍语义），以 `1px` 细竖线分隔各组；
  2. 模式按钮收紧内边距（`px-2 gap-1 text-xs`），使用精炼短中文名（`概念 / 风格 / 四视图 / 姿势 / 像素 / UI / 编辑 / 超分 / 逆向` + 右侧 `资源库`），确保 **10 个按钮总宽度 `<= 920px`**，在 `960px` 视口中 **0 换行、0 截断、0 横向滚动条**；
  3. `<DropZone>` 的拖拽武装提示（`armed`）采用内部叠层徽标或细高亮框，绝不撑宽按钮盒模型（满足 R7 `0px` 位移）。

### 3.2 顶栏双视野切换：「简洁创作 / 专业工坊」（零数据割裂）

在顶栏中央偏右（或项目选择器右侧）提供轻巧的分段开关 **`data-testid="workspace-view-toggle"`**，提供 **`简洁创作`（`simple`，新用户默认）** 与 **`专业工坊`（`pro`）** 两档视野，持久化至 `localStorage`（键名 `silent-cartographer.workspace-view`）：

| 区域 / 模块 | 简洁创作（`simple` · 零门槛默认） | 专业工坊（`pro` · 深度可控） | 数据与行为同步契约 |
| :--- | :--- | :--- | :--- |
| **模式导航与拖放流转** | 100% 完整可见（8 核心模式 + 画风逆向 + 预设与模型库） | 100% 完整可见 | 完全一致，绝不因简洁模式隐藏任何模式 |
| **提示词与源图槽** | 完整可见（含批量开关、必填/可选源图槽） | 完整可见 | 同一 `Form.prompts` / `source` |
| **画风选择** | **Inline 快速画风精选条**（4–6 张视觉卡片）+ `浏览全部 397 种…` 按钮 | Inline 精选条 + 完整当前画风 DNA 胶囊 + 推荐引擎一键切换 | 同一 `Form.style` / `preset_id` |
| **5 轨视觉导演积木（`VisualBlockBar`）** | 默认收拢为单行紧凑胶囊条（`+ 视觉导演积木` 幽灵槽；已选积木始终可见） | 完整展开 5 轨彩色积木槽 + 冲突守卫实时条 | 同一 `Form.blocks`，简洁态下若已选中积木绝不隐藏 |
| **无痛 LoRA 效果器（`LoraPedalboard`）** | 静息收拢为单行胶囊（`+ 叠加画风 LoRA`；一旦有已选 LoRA 自动展开 3 语义槽） | 默认展开 3 语义效果器槽位 + 专家 5 槽切换 + 总权重预算条 + 一键四连强度对比条 | 同一 `Form.values['shared.loras']`；从库页点击 `使用 LoRA` 时自动显露 |
| **引擎切换（`MethodPicker`）** | 收敛为紧凑单行当前引擎胶囊（如 `Krea 2 · 切换` / `Anima 二次元 · 切换` + `?` 解释） | 展开引擎对比选项与 `fast_8step` / 去塑料感双采开关 | 同一 `${mode}.pipeline`；改值后均显示原地红星 `*` |
| **高级参数（`AdvancedSettings`）** | 默认关闭（`data-state="closed"`，严格满足 `workflow.spec.mjs` 新手断言） | 保持用户记忆展开态，支持一键展开 | 任意视野下按 **`Ctrl+K`** 检索任意参数，若该参数被收纳则自动穿透展开并滚动定位（`revealSetting`） |

> **零数据割裂铁律**：切换 `简洁创作` ↔ `专业工坊` **仅控制显露粒度，绝不重置、清空或改写任何表单字段、积木、LoRA、遮罩或种子**；若某隐藏字段在当前配方中已被修改（偏离默认值），其所属折叠区标题旁及底部 `StatusBar` 的 `* N` 胶囊必须明确指示偏离状态。

---

## 四、397 视觉画风图鉴 + 48 套精选配方融合契约

V2.1 彻底终结「画风库与预设配方两张皮」的割裂体验：将 **48 套精雕商业安全配方（含 `@variant` 内联变体，覆盖 Anima 8 套纯正二次元配方）** 直接融合为 **397 画风 12 分类视觉图鉴** 每类顶部的「精选推荐配方」一等公民。

### 4.1 双入口 100% 同源架构

1. **Inline 快速画风精选条（`RecipePanel` 内嵌）**：
   - 紧贴 `open-style-modal-btn` 下方展示横向 4–6 张带视觉缩略图的小卡（宽屏 3 列 × 2 行或 2 列 × 2 行，自适应零横向溢出），按**当前工作模式动态精选**：
     - `concept`：展示 Anima 二次元、MOSS+Krea2 概念厚涂、Z-Image 写实人像、Krea 2 电影胶片等跨引擎代表；
     - `pixel`：置顶真像素精选配方（32/64/128、HD-2D、Sword & Sworcery、PS1 低模）；
     - `ui`：置顶手绘奇幻 UI、像素复古 RPG UI、科幻赛博 HUD 等专属风格；
     - `style / sheet / pose`：置顶对应领域高分验证配方。
   - 右侧提供 `浏览全部 397 种…` 按钮（保留 `data-testid="open-style-modal-btn"`）直开全图鉴。
2. **全量视觉图鉴（`UnifiedStyleDeck`）**：
   - 顶栏弹窗 **`StyleBrowserModal`（保留 `data-testid="style-modal"`）** 与 `tab-loras` 库页下的 **`画风与配方` 子页** 渲染同一个 `UnifiedStyleDeck` 组件，保证视觉、搜索、收藏与套用语义 100% 一致。

### 4.2 12 分类分层布局与卡片契约

在 `UnifiedStyleDeck` 内部采用 **「筛选工具栏 → 精选推荐配方置顶带 → 全量纯净画风网格」** 三段式结构：

- **顶部筛选工具栏**：
  - 双语实时搜索框（保留 `data-testid="style-search-input"`，支持搜中文名、英文名、画风 DNA 关键词、情绪标签与 LoRA 名称）；
  - **引擎筛选胶囊**：`全部` / `Anima 二次元` / `Krea 2` / `MOSS` / `Z-Image` / `Pixel`；
  - **8 维情绪色板标签**（单行紧凑圆点胶囊，可与分类叠加过滤）；
  - **12 分类导航栏**（动态显示每个分类下的实时命中计数，点击 `0` 计数分类时自动清除引擎/情绪二级过滤并提示，杜绝死胡同）。
- **每分类顶部「精选配方置顶区（4 张/类 × 12 类 = 48 套精选配方）」**：
  - 每张精选配方卡展示：16:10 视觉缩略图、中英标题、推荐引擎徽标（如 `Anima` / `MOSS+Krea2` / `Krea2 Pixel`，静息徽章 `<= 3` 个）、以及 **`@variant` 内联变体胶囊**（如 `@default` / `@fast-turbo` / `@soft-light` / `@pixel-64`）；
  - 支持单卡交互：**主点击直接套用配方**（写入 `preset_id@variant`、风格 DNA 与推荐配对 LoRA），悬浮/底栏提供 `试一试示例词`（将 `example_subject_zh/en` 填入空提示词框，若用户已写词则不覆盖或提供确认）。
- **全量 397 纯净画风网格**：
  - 紧接精选配方区完整展示该分类全部升级后的 Schema v2 纯净画风，**100% 保留每个条目的 `data-testid="style-item-${id}"`**；
  - 卡片展示视觉缩略图（或和谐色板渐变兜底）、升级后的**地道中文标题与单行中文画风 DNA**（告别旧版机械模板与写死主体污染）；
  - 提供两项轻动作：`应用画风`（默认点击）与 `+ 仅混搭画风` / `试一试示例词`（保留用户当前主体词不被覆盖）。

### 4.3 温和一键引擎切换建议（Gentle Engine Suggestion）

当用户选中的画风或精选配方具有 `recommended_pipeline`（例如选择了二次元赛璐珞画风，其推荐引擎为 `anima`；或选择了真像素画风，推荐引擎为 `krea2_pixel`），而用户当前处于其他引擎（如 `moss`）时：
- **严禁静默覆盖用户已选引擎**；
- 在 `RecipePanel` 的画风卡下方立即显现一条温和低噪的 T1 建议胶囊（`data-testid="style-engine-suggestion"`）：
  > `此画风在 Anima 二次元 引擎下表现最佳` · `[ 一键切换至 Anima ]` · `[ 保持当前 ]`
- 若目标引擎（如 `core-anima`）尚未下载权重，按钮自动变为 `[ 下载 Anima 引擎 (~5.5 GB) ]` 并直达 `lora-models-panel` 对应卡片，绝不让用户在点击生成后才踩红字报错。

### 4.4 Scheme A 缩略图在线优先 + SHA-256 本地缓存契约

参照 Tape Deck V9.2 Scheme A 策略，确保 **桌面端安装包 0 MB 缩略图增重**：
1. 缩略图索引清单随应用轻量化下发（仅元数据 + `thumb_url` + `sha256` + 主色板 Fallback Hex）；
2. **三级加载顺序**：
   - **L1 本地命中**：优先读取 `<data_dir>/cache/thumbs/<sha256>.webp`（含本机实测生成并归档的精选样张）；
   - **L2 在线按需缓存**：未命中时后台异步从静态镜像拉取，校验 `sha256` 后原子落盘永久缓存；
   - **L3 优雅离线兜底**：离线或 Fixture 环境下不出现破图图标，自动以该画风专属 Lab 主色板渐变 + 材质纹理徽标渲染高质感占位卡（无布局跳动，固定 `aspect-[16/10]`）。

---

## 五、无痛 LoRA 效果器（`LoraPedalboard`）与 5 轨视觉积木（`VisualBlockBar`）

### 5.1 无痛 LoRA 效果器（`LoraPedalboard`）交互规范

将 LoRA 从深藏在 `Advanced` 里的参数列表，进化为面向零美术基础用户也能一眼看懂的 **「效果器踏板（Pedalboard）」**（同时 100% 保留 `data-testid="lora-stack-section"`、`lora-item-${index}`、`lora-up-${index}`、`lora-down-${index}` 与拖拽排序语义）：

1. **语义槽位编排（3 槽默认 + 专家 5 槽切换）**：
   - **默认 3 语义槽位**：
     - 槽位 1 · **`主画风 Look`**（油画 / 水墨 / 赛璐珞 / 胶片 / 像素主笔触）；
     - 槽位 2 · **`主体与格式 Format`**（四视图 / 道具图标 / 角色特征 / Anima `@artist` 画师胶囊）；
     - 槽位 3 · **`光影与质感 Modifier`**（体积光 / 细节强化 / 胶片颗粒 / Turbo 加速）；
   - 右上角提供 **`专家 5 槽`（`MAX_LORAS = 5`）** 轻切换，开启后可自由叠加至 5 枚 LoRA，且既有项目若已保存 4–5 枚 LoRA 时自动展开为 5 槽视图，绝不截断旧配方。
   - **Anima `@artist` 专用胶囊**：当当前引擎为 `anima` 时，允许在 `主画风` 或 `主体与格式` 槽位中以零文件开销挂载可视化 `@artist` 画师标签胶囊，后端自动按 Anima 混合语法编译。
2. **轻柔 / 均衡 / 浓郁三档手感 + 按需细调**：
   - 每枚已装入 LoRA 卡片右侧提供三枚直观分段按钮：**`轻柔 (0.50)` / `均衡 (0.80)` / `浓郁 (1.05)`**；
   - 点击右侧等宽数字数值（保留原有 `NumberField` 精确输入契约，支持 `0.00 – 2.00`、`step 0.05`）即刻展开微调滑块，兼顾新人直觉与老手微操。
3. **自动引擎路由胶囊（彻底消灭 `lora.mismatch` 死胡同）**：
   - 后端 `resolve_auto_pipeline` 按已装入 LoRA 所属家族（`krea2 / moss / zimage / anima`）实时评估兼容性：
     - 单家族兼容：显示绿色低噪徽标（如 `已接入 Anima`）；
     - 跨家族双阶可桥接（如同时装入 `moss` + `krea2` LoRA）：顶部显示温和胶囊 `检测到 MOSS + Krea 2 组合 · [ 启用双阶桥接 moss+krea2 ]`，并由后端按家族分轨注入触发词，杜绝触发词串台；
     - 无法同阶共跑（如 `anima` + `moss`）：明确告知原因并提供 `[ 切至 Anima ]` 或 `[ 仅保留当前引擎 LoRA ]` 一键修正，不再静默忽略。
4. **防炸图总权重预算条 + 一键自动平衡**：
   - 在效果器底栏常驻细长型 **同家族权重预算条**（仅在挂载 `>= 2` 枚同家族 LoRA 时出现）：
     - `总权重 <= 1.25`：安全绿；
     - `1.25 < 总权重 <= 1.55`：正常提醒（低噪中性）；
     - `1.55 < 总权重 <= 1.65`：琥珀预警（`画面可能过曝或笔触过重` + `[ 一键平衡 ]`）；
     - `总权重 > 1.65`：红线强告警（触发生成前 Linter 提示，点击 `[ 一键平衡 ]` 按比例回缩至安全区间 `1.35`）。
5. **静默触发词提示胶囊**：
   - 若 LoRA 具备 `trigger_words`，在卡片标题下方以小巧只读胶囊显示 `已自动注入触发词`（点击展开查看原文或切换手动覆盖），让新手不必背诵晦涩触发词。
6. **一键 4 连强度对比条（`StrengthStripView`）**：
   - 每枚 LoRA 卡片提供 **`四连测强度`（`data-testid="lora-strength-strip-${index}"`）** 按钮；
   - 点击后用固定种子连续生成 **`0.00 / 0.50 / 0.80 / 1.10`** 四张同构图对比图，强制写入独立隐藏隔离项目 **`lora-quick-test`**（绝不污染用户当前作品历史）；
   - 结果直接呈现在中央舞台的 4 列并排条中（带同步缩放检视），用户只需 **单击最满意的那一张**，即刻把该强度回写锁定到对应 LoRA 槽位并切回预览！
7. **`LoraHub` 后台流式下载与 Civitai Token 安全抽屉**：
   - 在线商店与 URL 安装改为**非阻塞后台流式下载**：卡片原地显示实时进度条（百分比 + 已下载 MB + 速率）与 `取消` 按钮，切回主工作台继续创作也不中断（同步投影至底部 `StatusBar`）；
   - URL 解析器原生支持 HuggingFace / ModelScope / 直链 `.safetensors` / **Civitai 模型与版本链接**；
   - 提供独立 **`Civitai 令牌设置` 安全抽屉**：输入框默认掩码、保存后仅以 `0600` 权限落盘本地密钥文件，前端**永不回显明文**（仅显示「已配置 · 末尾 4 位」与 `清除令牌` 按钮）。

### 5.2 5 轨彩色视觉导演积木（`VisualBlockBar`）交互规范

参照 Tape Deck 整曲积木范式，面向零美术基础用户提供 5 条大白话视觉导演积木轨：

| 轨道 ID | 中文名 | 视觉色标（三主题适配） | 典型积木例（真中文 + 英文 + Anima 标签三轨映射） |
| :--- | :--- | :--- | :--- |
| `medium` | **画材笔触** | 蓝钴色（Cobalt） | 水彩晕染 / 赛璐珞平涂 / 厚涂油画 / 钢笔淡彩 / 3D 粘土 / 像素硬边 |
| `lighting` | **光影氛围** | 琥珀金（Amber） | 黄金时刻逆光 / 赛博霓虹雨夜 / 柔光棚拍 / 丁达尔圣光 / 烛火暖影 |
| `camera` | **镜头构图** | 翡翠绿（Emerald） | 特写半身 / 全身立绘 / 2.5D 等距俯视 / 广角史诗远景 / 极简留白 |
| `palette` | **色彩情绪** | 绯红紫（Rose/Violet） | 莫兰迪低饱和 / 高对比暖冷撞色 / 黑白高反差 / 糖果清透 / 暗黑哥特 |
| `finish` | **质感工艺** | 石墨青（Teal/Slate） | 胶片颗粒 / 宣纸纹理 / 干净无噪线稿 / 金属旧化 / 发光微粒 |

- **交互语法**：
  - 空态显示单行紧凑虚线幽灵槽 **`.ghost-block-slot`（`+ 添加视觉导演积木`）**，点击唤起 `BlockQuickAddPopover`（`autoFocus` 搜索 + 5 轨色块分类 + 方向键/回车直加 + `Esc` 关闭）；
  - 非空时按轨道色标排列已选积木胶囊（单击可切同轨替换，`×` 一键移除），末尾常驻虚线 `+ 添加` 幽灵槽；
- **确定性冲突守卫（`ConflictGuardBanner`）**：
  - 实时校验 5 类已知翻车组合并在 `VisualBlockBar` 正下方弹出低噪单行预警 + **`一键修复`** 按钮：
    1. **像素纯净守卫**：`pixel` 模式下误挂「胶片颗粒 / 柔和散景 / 油画厚涂」→ 一键移除冲突积木；
    2. **四视图几何守卫**：`sheet` 模式下误挂「广角夸张透视 / 仰拍镜头」或 `grounding_px > 0` → 一键复位为正交设定视角；
    3. **色彩冲突守卫**：同时挂载「黑白高反差」与「赛博霓虹彩光」→ 提示二选一；
    4. **引擎参数守卫**：`anima` 下 `CFG > 5.0` 或 Turbo 档误选非 `euler` 采样器、`krea2` Turbo 下 `CFG > 1.5` → 一键对齐推荐安全值；
    5. **中文长句路由提示**：检测到大段纯中文描述但引擎选为英文偏好的 `krea2 / anima` → 温和提示 `切至 MOSS-Image` 或 `自动转译为英文混合词`。

---

## 六、GPU 画风逆向全页 3 步交互规范（`StyleReverseView`）

用户点击顶栏 **`tab-reverse`（画风逆向）** 或直接将任意参考图拖放到 `tab-reverse` 时，中央工作区切换为清晰聚焦的 **全页 3 步向导视图（`StyleReverseView`）**（右侧 Shot Rail 保持常驻以便随手挑历史图，底部 `StatusBar` 实时反映 VLM 显存状态）。

```mermaid
flowchart LR
    S1["Step 1 · 放入参考图\n本地拖图 / 选择文件 / 从右侧 Shot Rail 点选\n引擎态徽标: GPU Qwen3-VL(4B/8B)+WD-EVA02+CSD | CPU兜底"]
    S2["Step 2 · 结构化画风 DNA 拆解\n交互式 6 色板 Swatch (单击锁定/排除)\n画材·光影·镜头·情绪·真像素检测卡片\nTop-5 397画风 & LoRA 匹配一键套用\n逐维 Keep 复选框 (6维独立勾选)"]
    S3["Step 3 · 策略编译与 3 路出口\n策略: 忠实微调 | 借画风换主体★ | 锁结构换画风\n出口1: 立即生成 ×2 (唯一主CTA)\n出口2: 送入工坊继续精修\n出口3: Krea 2 Style Ref 风格迁移"]

    S1 --> S2 --> S3
```

### 6.1 Step 1 · 放入参考图与显存状态透明化
- **左/顶区源图投放框（`data-testid="reverse-dropzone"`）**：支持本地拖图、文件选择器、粘贴剪贴板图片，或直接点击右侧 Shot Rail 中任意历史图导入；
- **引擎状态徽标（`data-testid="reverse-engine-badge"`）**：清晰展示当前运行路径——
  - `GPU 深度逆向 · Qwen3-VL-4B + WD-EVA02 + CSD-ViT-L`（默认，约 2–3 秒）；
  - `GPU 精析逆向 · Qwen3-VL-8B`（用户在设置/模型页切换）；
  - `CPU 极速兜底模式`（未下载 GPU 逆向包或 Fixture 测试态，明确告知并提供 `[ 安装 GPU 逆向包 ]` 轻入口）；
- **显存生命周期提示**：分析中显示阶段进度（`释放生成显存 → 多模态画风剥离 → 二次元标签/向量检索`），分析完毕后在 `StatusBar` 给出「子进程空闲后自动 100% 归还显存」的低噪状态提示（生图前同步销毁，0 MB 残留）。

### 6.2 Step 2 · 剥离「画风 DNA」与「画面主体」的交互拆解面板
拆解结果以双栏低噪卡片展开，**严格区分「纯画风」与「原图主体」**，每个维度右上角配备独立的 **`Keep` 复选框（`data-testid="reverse-keep-${dim}"`）**：
1. **交互式 6 色板 Swatch（`dim = palette`）**：展示 Lab 聚类 6 主色色块、Hex 值、面积占比条与色彩和谐类型（如互补色 / 邻近暖色）。**用户可单击任意单个色块循环切换：`保留（默认）→ 强调主色 → 排除该色`**；
2. **画材笔触与工艺卡片（`dim = medium`）**：展示识别到的画材、笔触、纹理，以及确定性真像素检测结果（若 `edge_ratio >= 2.0`，自动点亮「检测到真像素网格」建议路由至 `pixel`）；
3. **光影氛围与镜头构图卡片（`dim = lighting` / `dim = camera` / `dim = aspect`）**：展示结构化标签与对应映射出的 5 轨视觉积木预览胶囊；
4. **原图主体与双语提示词卡（`dim = subject`）**：独立隔离原图主体内容（如「穿风衣的少女与雨伞」），并排展示可编辑的 **中文描述（MOSS/Z-Image）**、**英文描述（Krea 2）** 以及检测到二次元时由 `WD-EVA02-Large-Tagger-v3` 自动融合生成的 **Anima 混合标签**；
5. **Top-5 相似画风 & LoRA 推荐条（CSD-ViT-L 去主体风格检索）**：
   - 并排展示视觉风格最接近的 **Top-5 397 画风卡片**（带相似度百分比）与 **Top-5 匹配 LoRA**（已安装可 1 键勾选叠加，未安装显示 1 键流式安装按钮），确保「油画猫」只匹配「油画风格」而不会错误匹配「写实摄影猫」。

### 6.3 Step 3 · 3 路借鉴策略与 3 路直达出口
底栏提供清晰的策略分段选择器（`data-testid="reverse-strategy"`）与 3 个出口按钮：
- **策略 A · `忠实微调（stay_close）`**：默认勾选全部 6 维 `Keep`，适合复刻近似构图与氛围并小幅微调；
- **策略 B · `借画风换主体（fresh_twist ★ 推荐默认）`**：自动取消 `Keep 主体` 并聚焦「新主体输入框」（一句话写出想画的新东西，如「换成一只在茶馆看书的橘猫」），只保留纯画风 DNA + 色板 + 光影 + 匹配画风/LoRA；
- **策略 C · `锁结构换画风（mashup）`**：保留原图构图/骨架/深度结构，自动挂载对应控图管线（`Z-Image Pose / MOSS Depth / Anima-LLLite`），允许用户叠加全新画风。
- **三个出口**：
  1. **`立即生成 ×2`（唯一实心主 CTA，`data-testid="reverse-run-btn"`）**：直接按编译出的最佳引擎产出 2 张候选图并跳转中央舞台对比；
  2. **`送入工坊继续精修`（`outline`，`data-testid="reverse-send-workbench"`）**：将编译好的提示词、5 轨积木、画风、LoRA 与推荐引擎完整灌入对应模式（`concept / pose / pixel / anime`）的 `RecipePanel`；
  3. **`用 Krea 2 Style Ref 风格迁移`（`outline`，`data-testid="reverse-send-styleref"`）**：直接将原参考图送入 `tab-style` 的 `krea2_style_ref` 源图槽并附带新主体描述。

---

## 七、全局友好交互组件与舞台/历史专业检视规范

### 7.1 底部图形化 `StatusBar`（`h-7`，常驻底栏）
紧贴窗口底部常驻，高度锁定 `28px`（`h-7`），与主体区以 `1px` 细边分隔，左右统一内边距确保像素级对齐。三区结构如下：

| 区域 | 承载内容 | 点击交互（向上弹出且视口边界钳制的 `StatusPopover`） |
| :--- | :--- | :--- |
| **左区 · 引擎与显存** | 状态 LED（绿=就绪 / 琥珀=运行或排队 / 灰=离线或 Fixture）+ 后端标识（本地/远端 ComfyUI）+ 迷你 GPU 显存条（如 `5.4 / 12.0 GB`）+ 后台下载指示（如有 LoRA/模型正在下载） | 展开硬件与路由浮层：当前 4 引擎就绪灯、ComfyUI 地址切换（`本地 / 远端`）、一键释放显存（`POST /free`）、后台下载任务进度与取消按钮 |
| **中区 · 实时任务 / 配方脉冲** | **运行态**：实时 WebSocket 阶段与步数进度条（如 `阶段 1/2 · 18/32 步 · 56%`）+ 一键 **`取消`（`/interrupt`）** 按钮；<br>**静息态**：当前配方单行等宽摘要脉冲（如 `Anima 精雕 · 896×1344 · 2 积木 · 1 LoRA`） | 运行态点击可看当前图谱阶段耗时明细；静息态点击可一键复制完整配方 JSON 或触发 `dry-compile` |
| **右区 · 偏离 / 锁 / 快捷** | 已改参数计数胶囊 **`* N`**（无偏离时不显示）+ 项目风格锁徽标（如 `锁：吉卜力水彩`）+ `Ctrl+K` 快搜快捷键提示 | 点击 `* N` 向上展开当前所有偏离默认值的参数列表，支持逐项 `↺` 恢复或 `全部恢复默认`；点击风格锁胶囊可快速查看或解除锁定 |

> **视口钳制铁律**：所有 `StatusPopover` 必须通过动态几何计算钳制在 `window.innerWidth` 与 `window.innerHeight` 安全边距（`>= 8px`）内，内部支持独立滚动不触发外层关闭，点击外部或按 `Esc` 立即关闭。

### 7.2 全站 `?` `InfoPopover` 解释体系
- 彻底取代表单与卡片里的多行灰字说明；
- 全局采用 **单例受控 `InfoPopover`**（同一时刻全屏最多开启 1 个 `?` 浮层，打开新浮层自动关闭旧浮层，自动避让视口四边与 `StatusBar`）；
- 必配 `?` 说明清单（通俗大白话 + 1 句实操建议）：
  - 四大引擎对比（Krea 2 / MOSS-Image / Z-Image / **Anima**——清晰透明标注「生成图 100% 可商用 · 权重非商用」）；
  - 双采开关（`Krea 2 → Z-Image 低重绘 0.25 去塑料感`、`fast_8step` 极速档）；
  - 核心高级参数（`CFG`、`步数`、`ref_boost`、`grounding_px`、`control_strength`、`seed`）；
  - 像素网格（`32/64/128` 与色数限制）、游戏 UI 九宫格拉伸规则、LoRA 三档强度与总权重防炸图预算。

### 7.3 原地红星 `*`（`.modified-star`）+ 单项复位 `↺` + `Ctrl+K`
- 任何参数偏离后端默认值时，在其标题紧右侧渲染高对比原地红星 **`*`（`.modified-star`）**，并在控件旁显露单项恢复默认按钮 **`↺`**（**严格保留**既有 DOM 契约：`data-setting-id="${spec.id}"`、`data-changed` 属性、`data-testid="reset-${spec.id}"`）；
- 三主题 `.modified-star` 色值必须独立校验满足 WCAG AA `>= 4.5:1`（Light 深红 `#b91c1c`、Dark 亮绯红 `#f87171`、SlassGear 鲜珊瑚红 `#fb7185`）；
- **`Ctrl+K` `SettingsFinder`** 完整保留并升级：支持按中英文名、大白话意图、底层参数键搜索，选中后跨模式、跨视野（自动展开收纳区域或 `AdvancedSettings`）精准高亮滚动定位，按 `Esc` 归还原始焦点。

### 7.4 舞台 100% 放大镜、任意两图 A/B 对比与可点击 `QaDrawer`
1. **舞台 100% 像素放大镜与滚轮缩放平移（`Stage`）**：
   - 在 `stage-toolbar` 新增缩放控制组（`适应窗口` / `100% 原寸` / `放大镜` 开关，支持滚轮缩放与空格拖拽平移），用于检视 4K/6K 超分纹理、人像发丝、Anima 线稿与手部细节；
   - **真像素保护互斥**：当展示像素画或像素风 UI（`PixelImage`）时，严格保持 `devicePixelRatio` 整数倍缩放与 `image-rendering: pixelated`，放大镜同样锁定整数倍采样，绝不出现双线性插值发糊。
2. **任意两图 A/B 对比（扩展 `CompareSlider`）**：
   - **向后兼容**：保留既有父子图自动出现 `view-compare`（`CompareSlider` + `compare-slider` 键盘左右箭头 `0.5%` 步进）；
   - **任意两图对比**：用户在右侧 Shot Rail 可按住对比图标（或勾选两张任意历史作品的 `A/B` 标记）直接拉起 `CompareSlider`，横向滑动对比不同引擎（如 Krea 2 vs Anima）、不同配方或不同 LoRA 强度的出图差异。
3. **可点击 `QaDrawer` 7 域诊断与一键修复**：
   - 点击 `stage-toolbar` 中的 **`qa-badge`**（保留 `data-testid="qa-badge"` 与 `data-passed` 属性），在舞台右侧滑出非阻断的 **`QaDrawer`（`data-testid="qa-drawer"`）**；
   - 展示：总分与等级（S/A/B/C）、所属 QA 域（7 域之一：`concept_style / pixel_art / character_sheet / edit_inpaint / ui_kit / upscale / pre_render`）、细项指标条、双层严重度分组——
     - **致命问题（`fatal_issues`，封顶 ≤ 79.9 C 级，红标）**；
     - **优化建议（`warnings`，非阻断，琥珀标）**；
   - 每条带 `fix_action` 的问题均配有一键 **`修复` 按钮（`data-testid="qa-fix-${code}"`）**，点击后直连后端 `qa.applyFix`（与 CLI `qa apply-fix` 100% 同源，如一键降权重、单件重画 `redo_ui_part`、切真像素防混色、回退安全 CFG 等）。

### 7.5 Shot Rail（右侧 `History`）增强与跨工具导出
在完整保留现有拖拽（`ARTIFACT_DRAG`）、点击切换预览与 `data-testid="artifact-card-${id}"` 的基础上，增强为创作者的轻量版本轨：
- **静息态克制**：每张历史卡仅显示缩略图 + 模式/名称 + 分辨率 +（若有）1 枚小巧星标或 QA 异常点，严格遵守 R6（静息徽章 `<= 3`、静息按钮 `<= 2`）；
- **零位移悬停操作 + 镜像 `⋯` 菜单**：
  - `回载配方`（一键恢复该图当时的提示词、画风、积木、LoRA、引擎与种子到左侧 `RecipePanel`）；
  - `★ 收藏`（支持顶部 `仅看收藏` 快速筛选）；
  - `加入 A/B 对比`（选择任意两张图进 `CompareSlider`）；
  - **`设为项目风格锁（Pin as Project Style）`**：锁定该图的画风/LoRA/主色 DNA 至项目级 `style_lock_json`，后续同项目新建角色/场景自动保持视觉统一（状态栏同步显示风格锁胶囊）；
  - `删除作品`（仅软删/移除项目记录，绝不删除用户本地原始素材）；
  - **跨工具一键导出**：
    - 四视图作品提供 `导出至 SG-01 Rift Frame`；
    - 16:9 关键帧概念图提供 `导出至 SG-04 Shot Rail`。

---

## 八、既有精品功能与 E2E `data-testid` 不可破坏契约

Wave 2 所有前端改动必须将本节作为 **不可协商的硬不变量（Invariants）** 严格守护：

### 8.1 不可破坏的既有精品组件不变量
1. **`KitView`（游戏 UI 九宫格工坊，`desktop/ui/kit-view.tsx`）**：
   - 7 部件（`panel / title / button / tab / slot / close / bar`）实时 CSS `border-image-slice` + `border-image-width` 九宫格双向拉伸不变量：拉宽 `#kit-wide` 或拉高 `#kit-tall` 时，可拉伸部件（如 `button`）按比例拉伸，**四角切片宽度 `borderImageWidth` 严禁变形**，不可拉伸部件（如 `close`）尺寸严禁变化；
   - 4 态实时切换（`kit-state-normal / hover / pressed / disabled`）直接切换各部件对应状态贴图；
   - 单部件一键重画（`kit-redo-${id}`）仅重绘目标部件，其余部件二进制字节保持 100% 不变；
   - 文件夹整包导出必须包含 `ui_kit.json` 与全部切片 PNG；`ui_screen` 经由 `chain-to-ui` 链入 `ui` 时自动切至 `ui_kit` 并将整屏挂载为风格参考源图。
2. **`PixelImage`（真像素整数倍缩放，`desktop/ui/pixel-image.tsx`）**：
   - 必须通过 `ResizeObserver` 按 `devicePixelRatio` 计算最大整数倍缩放因子 `times = Math.max(1, Math.floor(...))`，满足断言：
     `Math.abs((rect.width * devicePixelRatio) / (naturalWidth / cell) - Math.round(...)) < 0.01`，且常驻 `image-rendering: pixelated`。
3. **拖放安全、遮罩绑定与非打断并发**：
   - 拖入非法文件（`.txt`、破损 `.png`）或不安全权重（`.ckpt / .pt / .pkl`）必须通过 `notice` 解释原因、禁止创建空项目且绝不触发 Electron 页面跳转；
   - 画笔遮罩（`MaskCanvas`）按源图 ID 严格隔离持久化（重启保留、换图清空），后台生成完成时**严禁打断用户正在进行的画笔绘制或强行拉回已切换的模式标签**；
   - 提示词继承守卫（从源图带入的词仅在用户未手写前跟随切换，手写后以用户为准）。

### 8.2 既有 `data-testid` 零回归保留清单（对照 `workflow.spec.mjs`）

| 归属模块 | 必须 100% 保留的 `data-testid` / 选择器（不可改名、不可移除） |
| :--- | :--- |
| **顶栏与启动** | `topbar`、`project-select`、`new-project-btn`、`backend-badge`、`theme-toggle`（含 `data-theme-value`）、`lang-toggle`、`boot-retry`、`notice`、`notice-install` |
| **模式导航与拖放** | `tabs`、`tab-concept`、`tab-style`、`tab-sheet`、`tab-pose`、`tab-pixel`、`tab-ui`、`tab-edit`、`tab-upscale`、`tab-loras`、`library-drop`、`stage-drop` |
| **启动屏与示例** | `start-screen`、`start-${mode}`（8 大模式）、`sample-${sample.id}`（如 `sample-sheet-edit`） |
| **配方与运行栏** | `recipe-panel`、`prompt-input`、`batch-mode-toggle`、`batch-prompts-input`、`prompt-zh-input`、`chinese-in-use`、`source-slot`、`source-slot-remove`、`source-b-slot`、`source-b-slot-pick`、`open-style-modal-btn`、`clear-style`、`aspect-select`、`pixel-grid-32`、`pixel-grid-64`、`pixel-grid-128`、`ui-look-painted`、`ui-look-pixel`、`ui-items-input`、`ui-part-${part}`、`method-change`、`method-${pipeline}`、`seed-input`、`dry-compile-btn`、`open-comfy`、`generate-btn`、`vary-btn`、`action-blocked`、`run-progress` |
| **高级参数与快搜** | `advanced-settings`（含 `data-state="open"\|"closed"`）、`advanced-toggle`、`[data-setting-id="..."]`、`[data-changed]`、`reset-${spec.id}`、`finder-input`、`finder-result-${id}` |
| **画风与 LoRA** | `style-modal`、`style-search-input`、`style-item-${id}`、`lora-stack-section`、`lora-item-${index}`、`lora-up-${index}`、`lora-down-${index}`、`lora-library-panel`、`lora-models-panel`、`lora-subtab-library`、`lora-subtab-store`、`lora-subtab-models`、`installed-lora-${id}`、`use-lora-${id}`、`quick-test-${id}`、`quick-test-result-card`、`data-folder` |
| **舞台、套件与历史** | `stage-preview-img`、`view-preview`、`view-kit`、`view-compare`、`view-mask`、`view-panels`、`view-graph`、`qa-badge`（含 `data-passed`）、`export-btn`、`compiled-graph-json`、`compare-slider`、`mask-canvas`（含 `data-painted`）、`mask-undo`、`sheet-panels-grid`、`kit-view`、`#kit-wide`、`#kit-tall`、`kit-state-${state}`、`kit-part-${part}`、`kit-redo-${part}`、`chain-to-${mode}`、`history`、`artifact-card-${id}` |

### 8.3 V2.1 新增规范 `data-testid` 约定（供 Wave 2 统一实现与测试）
- **视野与导航**：`workspace-view-toggle`、`tab-reverse`
- **状态栏与浮层**：`status-bar`、`status-vram`、`status-progress`、`status-cancel-btn`、`status-modified-count`、`status-style-lock`、`status-popover`、`info-popover`
- **画风融合与积木**：`inline-style-strip`、`style-engine-suggestion`、`preset-variant-${variant}`、`visual-block-bar`、`ghost-block-slot`、`block-quick-add`、`conflict-guard-banner`
- **无痛 LoRA**：`lora-pedalboard`、`lora-slot-${slot}`、`lora-preset-soft/balanced/strong`、`lora-routing-pill`、`lora-weight-budget`、`lora-auto-balance`、`lora-strength-strip-${index}`、`strength-strip-view`、`civitai-token-drawer`
- **画风逆向**：`style-reverse-view`、`reverse-dropzone`、`reverse-engine-badge`、`reverse-palette-swatch-${i}`、`reverse-keep-${dim}`、`reverse-strategy`、`reverse-run-btn`、`reverse-send-workbench`、`reverse-send-styleref`
- **舞台与 QA 增强**：`stage-zoom-fit`、`stage-zoom-100`、`stage-loupe-toggle`、`qa-drawer`、`qa-fix-${code}`、`history-reload-${id}`、`history-star-${id}`、`history-ab-${id}`、`history-lock-style-${id}`

---

## 九、已废止的旧版设计假设清单

以下早期（V1.x / V2.0 调研初期）设想或实现方式已在 V2.1 中正式废止，Wave 1 / Wave 2 / Wave 3 严禁回退至旧假设：

- ~~「将 8 大创作与精修模式折叠进 3–4 个聚合导航按钮，隐藏像素画与游戏 UI 到次级菜单」~~ → **已废止**。实测证明 8 模式一键直达 + 拖放链式流转（`DropZone`）是 SG-05 最高效的生产力核心，V2.1 采用**保真型 Mode Deck（8 核心模式 + `reverse` + `loras`）+ 双视野切换**解决信息密度问题，绝不藏匿或拆散 8 大精品模式。
- ~~「引入 FLUX.2 Klein 4B / 9B / Dev 作为新增文生图主力」~~ → **已废止**。12 GB 显存一线实测证明 FLUX.2 Klein 4B 质感弱于现役三巨头、9B 非商用、Dev 不可实用；V2.1 锁定 **Krea 2 + MOSS-Image + Z-Image + Anima** 四引擎黄金栈。
- ~~「画风逆向仅限纯 CPU 轻量统计（不使用 GPU VLM），以免显存冲突」~~ → **已废止**。V2.1 全面放开 GPU 能力，采用独立受控 `llama.cpp` 子进程（`Qwen3-VL-4B` 默认 / `8B` 可选 + `WD-EVA02` + `CSD-ViT-L`），通过 `POST /api/free` 与生图前同步销毁子进程实现 **OS 级 100% 显存回收**，仅在无 GPU 逆向包或 Fixture 模式下自动回退 CPU 兜底。
- ~~「新建一套独立的 40 套精选预设体系，把既有 397 种画风降级为旧版归档或另起弹窗」~~ → **已废止**。V2.1 原地将全部 397 画风升级至 Schema v2（真中文、零主体污染、修复引擎路由），并将 **48 套精选配方（含 `@variant` 胶囊）置顶嵌入同一 12 分类视觉图鉴**，实现单源融合。
- ~~「LoRA 仅深埋在折叠 `Advanced` 面板内、跨家族 LoRA 只显示静态不兼容红字、Quick A/B 测试直接混入用户当前项目历史」~~ → **已废止**。V2.1 升级为 **`LoraPedalboard`**（3 语义槽 + 专家 5 槽 + 自动引擎路由胶囊 + 防炸图预算条 + 4 连强度对比条），且 Quick A/B 与 4 连测强度强制隔离至隐藏项目 `lora-quick-test`，零污染用户作品历史。
- ~~「在左侧 `RecipePanel` 内常驻多行灰色技术说明文本、在右侧用集中式列表罗列已修改参数」~~ → **已废止**。全面对齐 Tape Deck V9.2：技术解释收敛至视口钳制 **`?` `InfoPopover`**，偏离默认采用 **原地高对比红星 `*` + 字段旁 `↺` 单项复位 + 底部 `StatusBar` `* N` 向上浮层**。
- ~~「生成中仅显示无进度旋转条与已耗时秒数、且无法取消正在运行的 ComfyUI 任务」~~ → **已废止**。V2.1 接入 ComfyUI `/ws` 实时步数与阶段进度并投影至底部 `StatusBar`（同时保留 `run-progress` 契约），并标配 `POST /interrupt` 一键取消生成。
- ~~「将所有画风/LoRA 视觉预览缩略图打包进 Electron 安装包内」~~ → **已废止**。采用 **Scheme A 在线优先 + SHA-256 本地缓存 + 离线和谐色板占位**，保证桌面安装包 **0 MB 增重**。
