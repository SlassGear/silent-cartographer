# SG-05 安静制图机（The Silent Cartographer）V2.1 — 机器强制质检硬规范（QA_SPEC）

> **文档性质**：本规范为安静制图机 V2.1 的**权威、机器强制执行硬规格（Hard Specification）**，与方法论文档 [QA_METHODOLOGY.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/QA_METHODOLOGY.md) 配套。
> **强制约束**：任何向本仓库提交的新引擎、画风条目、精选配方、视觉积木、LoRA 注册表更新、RPC/CLI 命令或桌面端 UI 改动，必须通过下文 **Rule 1 – Rule 12** 全部准入规则，任一硬门禁失败即阻断合并与发布。

---

## 一、12 条机器强制准入硬规则（Hard Rules 1–12）

### Rule 1 — 397 画风库 Schema v2 静态完整性门禁（`qa-gate check-static` · Check 1）

- 文件 `src/silent_cartographer/data/styles_397.json` 必须满足 `schema_version == 2` 且 `count == len(styles) == 397`，所有既有 `id` 与 12 分类 ID **100% 向后兼容，零删减**。
- **零机械模板 `prompt_zh`**：逐条校验 397 条 `prompt_zh` 必须为地道具象的中文美术风格描述；严格正则拦截 V1 遗留套话（禁止匹配 `"美学风格，高细节质感与精准光影层次"`、`"高细节质感与精准光影"` 或仅重复 `label_zh + category_zh` 的空洞拼接）。**违规容忍度 = `0 / 397`**。
- **零主体词泄漏（Pure Style DNA）**：纯画风字段 `prompt_en` 与 `prompt_zh` 禁止包含写死的独立人物/特定生物/具体服饰/特定剧情主体（原 218 条主体污染词必须完整抽离至 `example_subject_en` 与 `example_subject_zh` 字段）。静态主体泄漏词典扫描 **违规容忍度 = `0 / 397`**。
- **零重复标签与 8 维情绪规范**：每条画风 `tags` 列表内部去重（消除原 166 条重复标签，要求 `len(tags) == len(set(tags))`）；必须声明合法 `mood_tags`（取自规范化的 8 维情绪色板词表）。
- **分类定制 `negative_hint`**：严禁 397 条全部复用同一默认负向词字符串；12 个分类须各自具备与该媒介/流派匹配的定制负向词（至少 `>= 8` 套差异化分类负向模板）。
- **合法引擎路由与 Anima 赋能**：
  - `recommended_pipeline` 必须属于合法管线集合 `{"krea2", "moss", "zimage", "anima", "moss+krea2", "zimage+krea2", "krea2+zimage", "krea2_pixel"}`；**禁止遗留非法值 `"pixel"`**（例如 `pixel-hd2d` 必须修正为 `"krea2_pixel"` 或 `"moss"`）。
  - `anime-cel` 等二次元向画风须合理声明 `recommended_pipeline == "anima"` 或包含 `"anima"` 于 `compatible_engines`。
  - `paired_loras` 中引用的所有 LoRA ID 必须真实存在于 `registry/loras-registry.json`（零悬空引用）。

---

### Rule 2 — 48 套精选配方（含 `@variant`）、`PRESET_ID_ALIASES` 与 30+ 视觉积木门禁（`qa-gate check-static` & `qa-gate check-presets` · Check 2）

- **`presets_v2.json`（48 套精选配方）**：
  - 总计 **`48`** 套顶级精选商业安全配方（严格覆盖 12 分类 × 每类 4 套置顶 `featured_rank ∈ {1, 2, 3, 4}`，其中含 **`8` 套专为 Anima 打造的纯正二次元配方**）。
  - 每套配方必须具备完整双语字段（`label_zh`, `label_en`, `summary_zh`, `summary_en`, `prompt_en`, `prompt_zh`）、合法 `category`、`engine`/`pipeline`、`style_id`（命中 397 画风库或显式独立配方）、合法 `mood_tags` 与默认安全参数。
  - **内联变体契约（`variants[]`）**：每套配方包含 `2–3` 个内联变体（如 `default` / `fast-turbo` / `soft-light` / `pixel-64`，合计 `≈ 140+` 验证可运行配方）；严格要求 `variants[0]["id"] == "default"` 且 `variants[0]["is_default"] is True`。
  - **`preset@variant` 与 `PRESET_ID_ALIASES` 无损解析**：`resolve_preset_variant("preset_id@variant")` 与所有登记在 `PRESET_ID_ALIASES` 中的历史别名必须无损解析且合并覆盖零字段丢失。
  - **Scheme A 预览缩略图清单**：配方缩略图清单（在线/本地 SHA-256 按需缓存，安装包 `0 MB` 冗余捆绑）中所有记录必须具备合法 64 位十六进制 `sha256`、`width`、`height` 与一致的相对路径。
- **`visual_blocks.json`（5 轨视觉导演积木）**：
  - 严格定义 5 条色彩轨道：`medium`（画材笔触）、`lighting`（光影氛围）、`camera`（镜头构图）、`palette`（色彩情绪）、`finish`（质感工艺），总数 **`>= 30`** 块（每轨 `>= 5` 块）。
  - 每块必须包含唯一 `id`、`track`、大白话双语名称 `label_zh / label_en`、解释 `hint_zh / hint_en`、编译片段 `prompt_en / prompt_zh / anima_tags` 以及互斥冲突声明 `conflicts_with[]`（所有冲突 ID 必须对称存在、零悬空）。

---

### Rule 3 — 86+ LoRA 注册表 Schema 与商用/安全隔离门禁（`qa-gate check-static` · Check 3）

- 文件 `registry/loras-registry.json` 必须包含 **`>= 86`** 条有效 LoRA 记录（83 枚既有条目 + 晋升的 3 枚完全商用佳作 `3082469` / `3048544` / `3071944` + 首批 Anima 风格/加速 LoRA 含 `anima-turbo-lora-v0.2`）。
- **强制字段 Schema**：每条记录必须非空包含 `id`, `name_zh`, `name_en`, `family`（`∈ {"krea2", "moss", "zimage", "anima"}`）, `category`, `role_slot`（`∈ {"style", "format", "modifier"}`）, `filename`, `license`, `commercial_ok`（bool）, `nsfw`（bool）, `recommended_strength`（`0.1 <= x <= 1.2`）, `pixel_grid_strict`（bool）, `watermark_risk`（`∈ {"none", "low", "high"}`）, `preview_url`。
- **商业许可与 Anima 透明隔离硬红线**：
  1. 任何无 `Image` 商用出图许可（如 Civitai 仅 `RentCivit`）或作者要求商用前先书面授权（如 `672328 Aziib`）的 LoRA，严禁标记 `commercial_ok: true`，且**严禁进入默认 48 套商业安全精选配方**。
  2. 任何标记 `watermark_risk == "high"`（如实测产出画师署名水印的条目）**严禁进入精选配方或默认推荐**。
  3. **Anima 权重许可透明标注**：`models.json`、`components.json` 中 `core-anima` 组及 Anima 底座条目必须显式标注 `weights_non_commercial: true` 与 `outputs_commercial_ok: true`，UI 徽标与 `THIRD_PARTY.md` 必须如实呈现「生成图可商用 · 权重非商用」。
  4. **Anima VAE 零重复下载不变量**：`core-anima` 必须直接复用 Krea 2 已有的 `qwen_image_vae.safetensors`（SHA256 前缀 `a70580f0`），禁止重复登记同名 VAE 下载项。
- **安全权重白名单与凭据保护**：
  - 仅允许 `.safetensors`、`.gguf`、`.onnx` 权重扩展名；静态门禁与下载器硬拒绝 `.ckpt`、`.pkl`、`.pt`、`.bin`（非白名单 pickle 载荷）。
  - Civitai API Token 文件落盘权限必须为 `0600`（POSIX）；`getCivitaiTokenStatus` 与所有日志/JSON 报告**严禁回显明文 Token**。

---

### Rule 4 — 生成前 0-GPU 提示词与配方静态门禁（`qa-gate lint` / `pre_render_linter`）

在任何 GPU 计算启动前，必须通过 `lint_recipe_before_render()`（独立 CLI 入口 `silent-cartographer qa-gate lint`）。满分 `100.0`，**通过线 `>= 80.0` 且 `0` 个 `fatal` 级错误**；全部 48 套内置精选配方及内联变体在 `qa-gate check-static` / `qa-gate check-presets` 扫描中必须达到 **`100.0 / 100` 且 `0` warnings**。

| 规则代码（`code`） | 严重度 | 扣分 | 触发条件与硬性约束 | 自动修复 `fix_action` |
| --- | --- | --- | --- | --- |
| `anima_wrong_clip_loader` | `fatal` | `-40` | Anima 图编译使用了非 `CLIPLoader(type="stable_diffusion")` 节点 | `recipe.patch`（强制原生节点映射） |
| `anima_resolution_unaligned` | `fatal` | `-25` | Anima 管线输出 `width % 16 != 0` 或 `height % 16 != 0` | `recipe.patch`（就近 16px 对齐） |
| `anima_high_cfg` | `fatal` | `-25` | Anima 精雕模式 `cfg > 5.0` 或 Turbo 极速模式 `cfg > 1.5` | `recipe.patch`（精雕 `4.5` / Turbo `1.0`） |
| `mutually_exclusive_edit_loras` | `fatal` | `-40` | 同时加载 `krea2_identity_edit_v2` 与 `krea2_general_edit_v2` | `loras.removeConflict` |
| `unsafe_weight_extension` | `fatal` | `-50` | 配方引用了 `.ckpt / .pkl / .pt` 等非白名单权重文件 | 无（阻断执行） |
| `unknown_style_or_block` | `fatal` | `-30` | `style_id`、`preset_id` 或 `visual_blocks` ID 不存在于注册表 | `prompt.stripConflict` |
| `krea2_turbo_high_cfg` | `warning` | `-12` | Krea 2 Turbo（非 `raw`）管线设置 `cfg > 1.5` | `recipe.patch`（`cfg: 1.0`） |
| `lora_weight_budget_exceeded` | `warning` | `-10` / `-20` | 同家族激活 LoRA 总强度 `> 1.55` 扣 `10` 分；`> 1.65` 升级高危扣 `20` 分 | `loras.autoBalance`（缩放至 `1.35`） |
| `visual_block_conflict` | `warning` | `-12` | 同时选中互斥积木（如黑白单色×高饱和霓虹、像素模式×浅景深微距） | `prompt.stripConflict` |
| `sheet_grounding_nonzero` | `warning` | `-10` | `mode == "sheet"` 且 `grounding_px > 0`（会带入源背景污染白底） | `recipe.patch`（`grounding_px: 0`） |
| `chinese_prompt_on_en_engine` | `warning` | `-8` | 纯中文长句（汉字占比 `> 40%`）未提供英文/自动路由而直投 Krea 2 / Anima 纯英通道 | `pipeline.switch`（路由 `moss+krea2`） |
| `cross_family_lora_unrouted` | `warning` | `-10` | 单阶段管线挂载了异家族 LoRA 且未启用自动路由/双阶桥接 | `pipeline.switch`（按 `resolve_auto_pipeline`） |
| `anima_underscore_tags` | `warning` | `-4` | Anima 混合提示词包含未清洗的原始下划线 Danbooru 标签（如 `long_hair`） | `prompt.stripConflict`（自动转空格） |
| `zimage_nsfw_filter` | `warning` | `-10` | `nsfw == True` 且单阶段使用 `zimage`（会被严格过滤） | `pipeline.switch`（切 `krea2+zimage`） |

---

### Rule 5 — `qa` 统一 JSON 输出契约与通用扣分规则

所有 7 域分析器必须通过 `evaluate_artifact()` 输出**严格一致的 JSON 契约**（向后保留旧版 `scores` 字段别名以免破坏现有调用方）：

```json
{
  "schema_version": 2,
  "analyzer_domain": "pixel_art",
  "mode": "pixel",
  "pipeline": "krea2_pixel",
  "path": "/abs/path/to/sprite.png",
  "width": 64,
  "height": 64,
  "total_score": 95.5,
  "grade": "S",
  "passed": true,
  "release_gate_passed": true,
  "breakdown": {
    "technical_hygiene": 25.0,
    "tonal_and_visual": 24.0,
    "domain_structure": 23.5,
    "fidelity_and_consistency": 23.0
  },
  "scores": {
    "resolution": 25.0,
    "tonal_dynamics": 24.0,
    "structure": 23.5,
    "fidelity": 23.0
  },
  "metrics": {
    "edge_ratio": 16.24,
    "dirty_pct": 1.89,
    "nn_mae": 1.09,
    "semi_transparent_pixels": 0,
    "unique_colors": 24,
    "touches_edge_pct": 0.0,
    "orphan_1px_pct": 0.12
  },
  "diagnostics": {
    "corner_watermark": { "anomaly_score": 0.08, "flagged_corners": [] },
    "value_focus": { "top10_center_ratio": 0.74 },
    "silhouette_25pct": { "contrast": 0.62 }
  },
  "fatal_issues": [],
  "warnings": [
    {
      "code": "pixel_minor_orphans",
      "message": "Detected 3 isolated 1px foreground specks (0.12%).",
      "deduction": 1.5
    }
  ],
  "issues": [],
  "remediations": [
    "Run pixel.regrid with strip_orphans=true to clean stray 1px specks."
  ],
  "fix_actions": [
    {
      "id": "fix_strip_orphans",
      "issue_code": "pixel_minor_orphans",
      "severity": "warning",
      "label_zh": "清理孤立 1px 杂点",
      "label_en": "Remove isolated 1px noise specks",
      "auto_applicable": true,
      "requires_rerender": false,
      "op": "pixel.regrid",
      "params": { "target_size": 64, "max_colors": 32, "strip_orphans": true }
    }
  ]
}
```

#### 通用硬约束与跨领域共用扣分项

- **四大维度总分**：`technical_hygiene (25) + tonal_and_visual (25) + domain_structure (25) + fidelity_and_consistency (25) = 100.0`。
- **双层严重度硬公式**：
  - 若 `len(fatal_issues) > 0`：强制 `total_score = min(round(raw_total, 1), 79.9)`、`grade = "C"`、`passed = False`、`release_gate_passed = False`。
  - 若 `len(fatal_issues) == 0`：`release_gate_passed = (total_score >= 90.0)`；`passed = (total_score >= 85.0)`（保障 V1 既有测试兼容，发布/精选/回归门禁统一读取 `release_gate_passed`）。
- **通用基线扣分表**：
  - 分辨率不匹配期望值：`-10.0`（`technical_hygiene`）；尺寸 `< 32px` 或解码失败：**`fatal`**。
  - 近纯色/死图（RGB 标准差 `< 8.0`）：`-20.0` + **`fatal`**（`blank_or_flat_image`）；低对比灰泥（`8.0 <= std < 18.0`）：`-7.0`（`warning`）。
  - 高光死白截断（前景区 `L >= 253` 占比 `> 18%`）或暗部死黑截断（`L <= 2` 占比 `> 22%`）：各 `-6.0`（`warning`；超 `35%` 升格 `fatal`）。

---

### Rule 6 — `concept_style`（含 Anima）与 `character_sheet` 域精确扣分门禁

#### 6.1 `concept_style`（覆盖 `concept / style / pose / anima`）

| 检测项 | 量化阈值 | 扣分与严重度 | 归属维度 |
| --- | --- | --- | --- |
| **Laplacian 锐度 / 失焦检测** | 归一化灰度 Laplacian 方差 `< 35.0`（严重失焦）；`35.0–70.0`（偏糊） | `< 35.0`: `-14.0` (`fatal`)；`35–70`: `-6.0` (`warning`) | `technical_hygiene` |
| **角落水印 / 签名边缘异常** | 四角 `12%×12%` 块内高密度文字特征梯度比 `> 3.2×` 邻近背景且形成孤立字符连通域 | `-20.0` + **`fatal`**（`corner_watermark_anomaly`） | `domain_structure` |
| **25% 缩略图剪影可读性** | 缩至 25% 后前景/背景最大类间方差（Otsu 分离度）`< 0.22` | `-5.0` (`warning`, `weak_thumbnail_silhouette`) | `tonal_and_visual` |
| **灰度明度焦点测试** | 灰度 Top-10% 最亮像素落入核心视觉区比例 `< 0.35` 且外围边缘杂光过多 | `-5.0` (`warning`, `scattered_value_focus`) | `tonal_and_visual` |
| **风格迁移色域响应（`style` 模式）** | 相对参考图 Lab 色域迁移 `delta_pct < 6%`（几乎无迁移）或 RGB 均值偏移 `> 95.0`（严重色崩） | 迁移不足 `-8.0` (`warning`)；严重色崩 `-10.0` (`warning`) | `fidelity_and_consistency` |
| **Anima 专属校验（`pipeline` 含 `anima`）** | ① `w % 16 != 0` 或 `h % 16 != 0`；② 二次元边缘噪点率过高（平滑色块区内局部方差超限） | 未 16px 对齐 `-15.0` (`fatal`)；高频噪点脏污 `-7.0` (`warning`) | `technical_hygiene` / `domain_structure` |

#### 6.2 `character_sheet`（四视图设定表专项）

| 检测项 | 量化阈值 | 扣分与严重度 | 归属维度 |
| --- | --- | --- | --- |
| **横幅画幅比** | `w / h < 1.30` | `-12.0` (`warning`；`< 1.0` 升格 `fatal`) | `technical_hygiene` |
| **4 面板独立前景检测** | 四等分区内有效非白前景面板数 `< 4` | 每缺 1 面板 `-10.0` + **`fatal`**（`sheet_missing_panel`） | `domain_structure` |
| **头顶-脚底基线一致度** | 全身 3 面板（正/侧/背）头顶 Y 或脚底 Y 跨度偏差 `> 4.5%` 画布高 | `4.5%–8%`: `-6.0` (`warning`)；`> 8%`: `-12.0` (`fatal`) | `domain_structure` |
| **纯白背景洁净度** | 外框与面板间背景区纯白像素（`L >= 245`）占比 `< 92%` | `80%–92%`: `-6.0` (`warning`)；`< 80%`: `-14.0` (`fatal`, `sheet_background_leak`) | `tonal_and_visual` |
| **跨面板身份色彩一致度** | 4 面板前景主色直方图平均 Bhattacharyya 相似度 `< 0.78` | `0.65–0.78`: `-7.0` (`warning`)；`< 0.65`: `-15.0` (`fatal`) | `fidelity_and_consistency` |

---

### Rule 7 — `pixel_art` 真像素域精确扣分门禁

严格落盘 `pixel-lora-eval` 实证指标，杜绝伪像素（mixel）、半透明毛边与贴边裁切：

| 检测项 | 达标值 | 扣分与严重度 | 归属维度 |
| --- | --- | --- | --- |
| **前景非空检查** | 不透明像素数 `> 0`（且占画布 `>= 2%`） | 为 0 触发 **`fatal`**（`empty_pixel_sprite`，`domain_structure = 0`） | `domain_structure` |
| **真像素网格锁 `edge_ratio`**（原始高分辨率输入或放大图） | **`>= 2.0`**（标杆 `>= 8.0`） | `1.45 <= r < 2.0`: `-7.0` (`warning`, 半对齐)；`< 1.45`: `-18.0` + **`fatal`**（`pixel_fake_grid`） | `domain_structure` |
| **最近邻回缩脏像素率 `dirty_pct`** | **`<= 12.0%`**（标杆 `<= 5.0%`） | `12% < d <= 20%`: `-6.0` (`warning`)；`> 20%`: `-14.0` (`fatal`) | `fidelity_and_consistency` |
| **块内像素一致度 `nn_mae`** | **`<= 6.5`**（标杆 `<= 2.5`） | `6.5 < m <= 10.0`: `-5.0` (`warning`)；`> 10.0`: `-10.0` (`warning`) | `fidelity_and_consistency` |
| **硬二值 Alpha** | **`semi_transparent_pixels == 0`** | `> 0`: `-15.0` + **`fatal`**（`pixel_semi_alpha`，附 `pixel.regrid` 修复） | `domain_structure` |
| **有限调色板约束** | **`unique_colors <= max_colors`**（默认 `32`） | 超出 `1–8` 色: `-5.0` (`warning`)；超出 `> 8` 色: `-12.0` (`fatal`，附 `pixel.requantize`) | `tonal_and_visual` |
| **主体贴边裁切 `touches_edge`** | 精灵外框 4 边不透明前景接触占比 `<= 1.0%`（单精灵模式） | `1%–5%`: `-5.0` (`warning`)；`> 5%`: `-12.0` (`warning`, `pixel_touches_edge`) | `domain_structure` |
| **孤立 1px 噪点比例** | 8-邻域全透明的 1px 孤立点占前景比例 `<= 0.5%` | `0.5%–2.0%`: `-3.0` (`warning`)；`> 2.0%`: `-8.0` (`warning`，附 `pixel.regrid`) | `technical_hygiene` |

---

### Rule 8 — `edit_inpaint`、`ui_kit` 与 `upscale` 域精确扣分门禁

#### 8.1 `edit_inpaint`（编辑与遮罩局部重绘）

| 检测项 | 达标值 | 扣分与严重度 | 归属维度 |
| --- | --- | --- | --- |
| **未遮罩区零漂移 `outside_mae`** | **`<= 8.0`**（标杆 `<= 2.0`） | `8.0 < mae <= 12.0`: `-8.0` (`warning`)；`> 12.0`: `-20.0` + **`fatal`**（`inpaint_outside_drift`） | `fidelity_and_consistency` |
| **遮罩边界接缝连续度 `seam_gradient_ratio`** | **`<= 2.2`** | `2.2–3.2`: `-6.0` (`warning`)；`> 3.2`: `-14.0` (`fatal`，附 `inpaint.featherMask`) | `domain_structure` |
| **遮罩内有效编辑变化 `inside_delta_mae`** | **`>= 4.0`** | `< 4.0`: `-10.0` (`warning`, `inpaint_no_effect`) | `domain_structure` |

#### 8.2 `ui_kit`（游戏 UI 整屏 / 九宫格套件 / 像素图标）

| 检测项 | 达标值 | 扣分与严重度 | 归属维度 |
| --- | --- | --- | --- |
| **九宫格角块与拉伸轴完整性** | `ui_report.issues == []`；所有可拉伸部件边段无装饰阻断 | 每个阻断部件 `-16.0` + **`fatal`**（附 `ui.redoPart`）；每项 `warning` `-5.0` | `domain_structure` |
| **4 态 Alpha 严格一致**（`button/tab/slot/close`） | `normal/hover/pressed/disabled` 任意两态 Alpha 差异像素 `== 0` | `> 0`: `-15.0` + **`fatal`**（`ui_state_alpha_mismatch`，附 `ui.redoPart`） | `fidelity_and_consistency` |
| **绿幕/品红背景去溢色残留** | 抠图后前景外沿 2px 内绿/品红溢色像素占比 `<= 1.5%` | `1.5%–4.0%`: `-6.0` (`warning`)；`> 4.0%`: `-14.0` (`fatal`) | `tonal_and_visual` |
| **像素风 UI 网格锁**（`look == "pixel"`） | `edge_ratio >= 2.0` 且套件色数 `<= 48`（整屏 `<= 96`） | 同 Rule 7 网格与色数扣分 | `domain_structure` |
| **中文可读性与对比度**（`screen` 模式） | 文字区域局部前景/背景 WCAG 对比度 `>= 3.5:1` 且无大面积模糊涂抹 | `< 3.5`: `-7.0` (`warning`, `ui_low_text_contrast`) | `tonal_and_visual` |

#### 8.3 `upscale`（4K / 6K 母带超分）

| 检测项 | 达标值 | 扣分与严重度 | 归属维度 |
| --- | --- | --- | --- |
| **目标倍率与像素量** | 输出宽/高达标且像素量偏差 `<= 5%` | 偏差 `> 5%`: `-12.0` (`fatal`, `upscale_resolution_shortfall`) | `technical_hygiene` |
| **高频锐度增益 `sharpness_gain`** | **`>= 1.15`**（相对源图 Bicubic 上采样） | `1.00–1.15`: `-6.0` (`warning`, 锐度增益偏弱)；`< 1.00`: `-16.0` (`fatal`, 反向变糊) | `tonal_and_visual` |
| **MKL / Lab 色彩保真** | 下采样对齐源图后全局 Lab `ΔE <= 6.5` | `6.5–10.0`: `-6.0` (`warning`，附 `upscale.applyMklMatch`)；`> 10.0`: `-14.0` (`fatal`) | `fidelity_and_consistency` |
| **USDU / Tiled 瓦片接缝突变** | 512px 瓦片边界线梯度相对相邻 4px 背景比值 `tile_seam_ratio <= 1.8` | `1.8–2.5`: `-7.0` (`warning`)；`> 2.5`: `-16.0` + **`fatal`**（`upscale_tile_seam`） | `domain_structure` |
| **12 GB 显存 Tiled VAE 核验** | 当 `width * height >= 4_000_000` 时，编译图必须启用 `Tiled VAE (512/64)` | 未启用触发 **`fatal`**（`missing_tiled_vae_4mp`，附 `upscale.enableTiledVae`） | `technical_hygiene` |

---

### Rule 9 — 12 图画风逆向基准（`qa-gate check-reverse`）与 6 轴消融门禁

- **`qa-gate check-reverse --json`（12 图多画风基准）**：
  - 必须评测覆盖二次元、复古 OVA、真像素、HD-2D、写实人像、暗黑哥特、中国水墨、赛博朋克、油画厚涂、水彩绘本、PS1 低模、中文游戏 UI 的全部 **12 张基准图**。
  - 4 维 100 分制：色板与 L1 物理精度（`25`）+ 画材/光影/引擎路由（`25`）+ 397 画风与 86+ LoRA Top-5 召回（`25`）+ 主体-画风剥离与 Prompt Lint（`25`）。
  - **GPU 全力模式门禁**（`--require-gpu`）：12 图均分 **`>= 90.0 / 100`**，单图最低 **`>= 80.0`**，且在每次 `StyleReverse` 结束或 ComfyUI 派发前同步销毁 `llama.cpp` 子进程，OS 级显存残留 **`= 0 MB`**。
  - **Zero-GPU CPU/Fixture 兜底门禁**（`--backend fixture` / `--allow-cpu-fallback`）：12 图均分 **`>= 82.0 / 100`**，单图最低 **`>= 70.0`**，0 异常退出、0 非法 JSON 字段。
- **6 轴可控消融门禁（Tier 2）**：
  - 依据 [QA_METHODOLOGY.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/QA_METHODOLOGY.md) 第五节执行 6 轴控制变量实验，要求 **`6 / 6` 轴全通且每轴 `>= 90.0`**。

---

### Rule 10 — 48 套精选配方回归（`qa-gate check-presets`）、能力强制打分与视觉终审

- **48 套精选配方全量回归**：执行 `silent-cartographer qa-gate check-presets --json`（以及聚合三层总分 `silent-cartographer qa-gate report --json`），全部 48 套配方及其 `@variant` 变体、别名与 `opt_in_packs` 必须达到 **`100.0 / 100`**，实机生成在对应领域分析器下必须 **`>= 90.0`（S/A 级）**、`0 fatal_issues`、`0` 水印污染。
- **能力更新强制打分纪律**：任何新增或升级的引擎管线（含 Anima、双采去塑料感、新控制 LoRA、新后处理或逆向模型），均须运行量化评测并将实测得分、硬件配置与日期写入 **`docs/QA_REPORT.md`** 与 **`docs/qa_benchmark_summary.json`**，并固化防回归单测至 `tests/`。
- **强制 100% 细节视觉终审**：发版前必须导出 4 类无损视觉核验拼图（100% 细节裁切板、像素 1×/4× 网格板、灰度明度焦点与 25% 剪影板、UI 九宫格拉伸 4 态板）并完成全部 8 条视觉红线签收。

---

### Rule 11 — 三端机械对等门禁（`test_cli_parity.py` & `cli_parity.py`）

为彻底消灭“后端写了接口、Electron 没白名单、CLI 没命令、Agent SKILL 文档过期”的长期漂移问题，设立**零容忍机械对等门禁**（在每次 `unittest` 与 CI 自动执行）：

1. **三端 RPC / CLI 集合严格相等**：
   - `src/silent_cartographer/worker.py` 的 `dispatch()` 全部方法名集合 **`==`** `src/silent_cartographer/cli_parity.py` 中的 `WORKER_METHOD_PARITY` 键集合 **`==`** `desktop/main.cjs` 中的 `ALLOWED_OPS` 集合（同时校验 `KIT_OPS` 一致性）。
   - 任何增删 RPC 方法必须同步更新三处并在 `cli_parity.py` 声明对应的 CLI 映射（`cli_command`）或明确标注为 `desktop_only_ui_helper`（如本地文件系统对话框），否则 `test_cli_parity.py` 直接红灯失败。
2. **CLI 自文档化强制规范**：
   - `src/silent_cartographer/cli.py` 中每一个顶级子命令与 `qa` / `loras` / `styles` / `reverse` 等二级子命令，必须同时具备非空 `help`、非空 `description` 与至少 1 条可直接复制运行的 `epilog` 示例命令。
3. **Agent Skill 紧凑性与 100% 覆盖门禁**：
   - `skills/silent-cartographer/SKILL.md` 总行数必须严格满足 **`<= 120` 行**（保持高信噪比、低上下文占用）。
   - `skills/silent-cartographer/references/cli-schema.md` 必须 **100% 覆盖** `cli.py` 注册的所有子命令名称与关键选项，零缺失、零残留已废弃命令。

---

### Rule 12 — 桌面端 Calm-UI 10 红线、既有精品零退化与双视角 Review 门禁

1. **桌面端自动化编译与零回归门禁**：
   - `npm --prefix desktop run build`（TypeScript 严格检查 + Vite 打包）`0` Error。
   - `SILENT_CARTOGRAPHER_TEST_BACKEND=fixture npm --prefix desktop test` 必须 **100% PASS**，覆盖：
     - 既有 `desktop/tests/workflow.spec.mjs` 全部不变量（8 大模式一键直达与拖放链式流转、`PixelImage` 整数倍锐利缩放、`KitView` 实时九宫格拉伸/4 态/单件重画、5 视口含 `960×680` 零横向溢出、三主题对比度、中文纯净白名单仅放行登记品牌名如 `Anima`）；
     - 新增 `desktop/tests/calm-ui-v2.spec.mjs` 全部 **10 条 Calm-UI 量化红线**（含 `InfoPopover` 视口边界钳制、底部 `StatusBar`、`QaDrawer` 一键 `apply-fix`、原地红星 `*` 与单项复位）；
     - 新增 `desktop/tests/user-stories.spec.mjs` 全流程 **`US-1 ~ US-7`** 端到端断言。
2. **Standards + Spec 双视角并发 Review 签收**：
   - 必须由两个独立视角（Standards 工程规范轴 + Spec 需求与体验轴）完成审查，并清零全部 `P0 / P1` 问题（见第四节签收表）。

---

## 二、可执行 CLI 命令与退出码契约

单图客观评测使用 `silent-cartographer qa <image_path>`，发版门禁与配方静态检查通过统一入口 `silent-cartographer qa-gate <subcommand>`（或 `PYTHONPATH=src python3 -m silent_cartographer qa-gate <subcommand>`）执行：

### 2.1 `qa-gate check-static`（Zero-GPU CI 必跑 · 覆盖 Rule 1 / 2 / 3 / 4）

```bash
silent-cartographer qa-gate check-static
silent-cartographer qa-gate check-static --json
```

- 校验内容：397 画风 Schema v2（0 模板中文、0 主体污染、0 重复标签、合法引擎路由）、48 精选配方 + `@variant` + `PRESET_ID_ALIASES` + Scheme A 清单、30+ 视觉积木、86+ LoRA 注册表与商业/安全隔离、以及三端机械对等摘要。
- **退出码**：`0` = **PASS**（`100.0 / 100`, `0` errors）；`1` = **FAIL**。

### 2.2 `qa-gate lint`（Zero-GPU 生成前 Linter · 覆盖 Rule 4）

```bash
# 校验 Anima 二次元配方
silent-cartographer qa-gate lint \
  --recipe-json '{"mode":"concept","pipeline":"anima","prompt":"1girl, silver hair, holding katana on snowy cliff, cel shading","width":1024,"height":1024,"cfg":4.5}' --json

# 校验多 LoRA 配方并检查权重预算与冲突
silent-cartographer qa-gate lint --recipe-json path/to/recipe.json --json
```

- **退出码**：`0` = 输出 Linter 结构化评估 JSON（含 `passed`, `score`, `fatal_issues`, `warnings`, `fix_actions`）。

### 2.3 `qa`（单图 / 单套件 7 域客观评测 · 覆盖 Rule 5 / 6 / 7 / 8）

```bash
# 评测概念/Anima 图
silent-cartographer qa outputs/hero.png --mode concept --pipeline anima --json

# 评测 64px 真像素精灵
silent-cartographer qa outputs/knight_64.png --mode pixel --max-colors 32 --json

# 评测局部重绘（传入原图与遮罩以核验 outside_mae <= 8）
silent-cartographer qa outputs/inpainted.png --mode edit --reference outputs/src.png --mask outputs/mask.png --json

# 评测 4K 超分母带（传入源图计算锐度增益与 MKL 色保真）
silent-cartographer qa outputs/hero_4k.png --mode upscale --reference outputs/hero.png --json
```

- **退出码**：`0` = `passed`；`1` = **FAIL**。

### 2.4 `qa-gate apply-fix`（执行 Scorecard 中的 `fix_action` · GUI/CLI 同源）

```bash
# 对指定配方 JSON 执行单个可机执修复动作
silent-cartographer qa-gate apply-fix \
  --recipe-json path/to/recipe.json \
  --fix-json '{"op":"set_cfg","params":{"cfg":1.0}}' --json
```

- **退出码**：`0` = 修复动作应用成功并输出更新后的配方；非 `0` = 非法 `op` 或执行失败。

### 2.5 `qa-gate check-reverse`（12 图跨画风逆向基准 · 覆盖 Rule 9）

```bash
# Zero-GPU CI 兜底基准
silent-cartographer --backend fixture qa-gate check-reverse --json

# 实机模式基准（Qwen3-VL + WD-EVA02 + CSD-ViT-L + OS 显存回收检查）
silent-cartographer qa-gate check-reverse --json
```

- **退出码**：`0` = **PASS**（均分 `>= 90.0` 且显存零残留）；`1` = **FAIL**。

### 2.6 `qa-gate check-presets` 与 `qa-gate report`（48 套精选配方与三层综合门禁 · 覆盖 Rule 10）

```bash
# 校验全部 48 套精选配方、@variant 解析、别名、opt_in_packs、配对画风与积木
silent-cartographer qa-gate check-presets --json

# 聚合运行 Tier 1 (check-static) + Tier 2 (check-reverse) + Tier 3 (check-presets) 并输出加权总分
silent-cartographer --backend fixture qa-gate report --json
```

- **退出码**：`0` = **PASS**；`1` = **FAIL**。

---

## 三、CI 流水线执行分层

| 执行环境 | 必跑命令 | 阻断条件 |
| --- | --- | --- |
| **每次 Push / PR（Zero-GPU CPU CI）** | 1. `PYTHONPATH=src python3 -m unittest discover -s tests -v`（含 `test_cli_parity.py`）<br>2. `python3 -m silent_cartographer --backend fixture qa-gate check-static --json`<br>3. `python3 -m silent_cartographer --backend fixture qa-gate check-reverse --json`<br>4. `python3 -m silent_cartographer --backend fixture qa-gate check-presets --json`<br>5. `python3 -m silent_cartographer --backend fixture qa-gate report --json`<br>6. `npm --prefix desktop run build`<br>7. `SILENT_CARTOGRAPHER_TEST_BACKEND=fixture npm --prefix desktop test` | 任一项返回非 `0` 退出码即阻断合并 |
| **发版前 / 引擎与预设变更（RTX 4070 SUPER 12 GB 实机）** | 1. `qa-gate check-reverse --json`<br>2. 6 轴可控消融实验脚本<br>3. `qa-gate check-presets --json` 与 `qa-gate report --json`<br>4. 人工/多模态 100% 细节视觉终审与双视角 Review 签收 | 综合发布分 `< 90.0`、任一硬门禁未过、或存在未清零 `P0/P1` 缺陷即阻断发版 |

---

## 四、Standards + Spec 双视角 Review 签收清单（Dual-Review Sign-Off Checklist）

每次发版或重大里程碑合并前，必须并行执行以下双视角审查，所有条目逐一签字确认后方可进入最终收敛：

### 4.1 视角 A · Standards Review（工程规范、12 GB VRAM 与安全红线）

- [ ] **12 GB VRAM 硬不变量**：跨模型阶段严格执行像素空间交接 + `POST /free` 显存清空；`>= 4 MP` 自动启用 Tiled VAE（`512 / 64`）；峰值显存 `<= 11.5 GB`。
- [ ] **Anima 引擎规范**：`CLIPLoader(type="stable_diffusion")` 正确绑定 `qwen_3_06b_base`；100% 复用既有 `qwen_image_vae`（`0 MB` 重复下载）；输出宽高强制 16px 对齐；`er_sde/simple`（精雕 CFG `<= 5.0`）与 `anima-turbo-lora-v0.2`（`euler/simple` CFG `<= 1.5`）零自定义节点。
- [ ] **GPU 画风逆向显存零残留**：`Qwen3-VL` `llama.cpp` 子进程使用 GBNF 强 JSON 约束，空闲超时及**任何 ComfyUI 生图派发前强制同步终止**，OS 级释放 100% 显存。
- [ ] **安全红线**：仅接受 `.safetensors / .gguf / .onnx`；Civitai Token `0600` 落盘且永不回显明文；所有 `fix_action` 与导出目录严守沙盒与非覆盖原则（零误删用户文件）。
- [ ] **双阶通道与过滤 hygiene**：所有单阶段管线均过滤异家族 LoRA；双阶管线（`moss+krea2`、`zimage+krea2`、`krea2+zimage`）触发词零串台；已清理死代码（如废弃 `comfy_bridge.py`）。
- [ ] **许可透明**：`models.json`、`loras-registry.json`、`THIRD_PARTY.md` 与 UI 徽标准确区分全商用、仅出图商用（含 Anima 权重非商用）与非商用限制项。

### 4.2 视角 B · Spec & UX Review（产品需求、零美术门槛与三端机械对等）

- [ ] **397 画风与 48 精选配方达成**：`qa-gate check-static == 100/100` 且 `qa-gate check-presets == 100/100`；397 条 `prompt_zh` 全部地道真中文、0 主体泄漏、0 重复标签；48 套精选配方（含 8 套 Anima）置顶嵌入 12 分类图鉴。
- [ ] **既有精品功能 100% 零退化**：8 大核心模式顶栏一键直达 + 拖放链式流转保留完整；像素画 32/64/128 硬网格抠图与 `PixelImage` 整数倍缩放完整；游戏 UI 整屏/`KitView` 实时九宫格拉伸/4 态/单件重画完整。
- [ ] **零美术门槛与 Calm-UI 10 红线**：简洁/专业视野无缝切换同源；无痛 LoRA 3 语义效果器 + 自动引擎路由 + 四连强度对比条无死胡同；`? InfoPopover`、底部 `StatusBar`、原地红星 `*` 全部工作；5 视口（含 `960×680`）零横向溢出；中文纯净门禁 100% 通过。
- [ ] **7 域 QA 与可执行 `fix_action` 闭环**：GUI `QaDrawer` 一键修复与 CLI `qa-gate apply-fix` 行为 100% 一致；双层严重度（`fatal_issues <= 79.9 C` vs 琥珀 `warnings`）触发准确。
- [ ] **三端机械对等**：`test_cli_parity.py` 100% 绿灯；`worker.py == main.cjs ALLOWED_OPS == cli.py == references/cli-schema.md` 零漂移；`skills/silent-cartographer/SKILL.md <= 120` 行。
- [ ] **7 大用户故事与终审证据**：`US-1 ~ US-7` 自动化 E2E 全绿；`docs/QA_REPORT.md`、`docs/qa_benchmark_summary.json` 与 100% 细节视觉终审拼图归档完整；**P0 / P1 Review 缺陷数量 `= 0`**。
