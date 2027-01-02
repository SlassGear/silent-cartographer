# SG-05 安静制图机（The Silent Cartographer）V2.1 — 复审闭环与全量质检报告（QA_REPORT）

> **报告状态**：**Grade S · PASS（0 项 P0 阻断 · 0 条一票否决 · R1 + R2 双审修复全部闭环）**
> **报告生成时间（UTC）**：`2027-01-02`（应用版本 `0.4.0` · V2.1 Post-Remediation Release Candidate）
> **配套数据文件**：[qa_benchmark_summary.json](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/qa_benchmark_summary.json)
> **评测依据**：[QA_METHODOLOGY.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/QA_METHODOLOGY.md) · [QA_SPEC.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/QA_SPEC.md)
> **执行模式透明声明（重要）**：本次 Tier 1 – Tier 4 复审后全量自动化门禁与回归均在严格隔离临时目录（`--data-dir /tmp/sg05_qa_final/data --models-dir /tmp/sg05_qa_final/models`，绝不触碰真实 `~/.local/share` 或 `SLASSGEAR_HOME`）下以 **Zero-GPU 确定性 `fixture` / CPU 后端** 执行，**未执行实机 ComfyUI GPU 出图渲染**（绝不伪造 GPU 指标）。文末第七节如实记录本机 RTX 4070 SUPER（12 GB VRAM）探测实况、已缓存权重与实机 GPU 视觉终审待办清单。

---

## 一、执行摘要与四层发布总分（Executive Summary）

按 V2.1 发布门禁加权公式：
$$\text{Overall Release Score} = 0.15 \times \text{Tier 1} + 0.35 \times \text{Tier 2} + 0.50 \times \text{Tier 3}$$

| 验收层级 | 权重 | 实测得分 | 门禁要求 | 执行后端 | 结论 |
| --- | :---: | :---: | :---: | :---: | :---: |
| **Tier 1 · 静态数据、真中文、三端对等与 Python 单测** | 15% | **`100.0`** | `= 100.0` 且 `0 Error` | Zero-GPU / CPU | **PASS** |
| **Tier 2 · 6 轴可控消融（`100.0`）+ 12 图画风逆向（`97.83`）** | 35% | **`98.91`** | 6/6 轴 `≥ 90` + 逆向 `≥ 90`（CPU `≥ 82`） | Fixture / CPU | **PASS** |
| **Tier 3 · 48 配方 × 112 变体 × 20 别名全量回归** | 50% | **`99.75`**（CLI 静态门禁 **`100.0`**） | 48/48 全员 `≥ 90` 且 `0 fatal` | Fixture / CPU | **PASS（48 / 48 Grade S）** |
| **Tier 4 · 桌面端构建与 Playwright E2E** | 强制闸门 | **28 / 28 PASS**（`0` 编译错误，`1.1m`） | 100% PASS（5 视口 + V2.1 全用户故事） | Fixture + Electron/Vite | **PASS** |
| **综合发布总分（全量 4 层 Fixture 基准口径）** | **100%** | **`99.49`** | `≥ 95.0` 为 S 级且 **0 条一票否决** | Fixture / CPU | **Grade S · PASS** |
| **内置 CLI 门禁总分（`qa-gate report --json`）** | **100%** | **`99.24`** | `T1=100.0, T2=97.83, T3=100.0` | Zero-GPU / CPU | **Grade S · PASS** |

### 复审修复前后关键指标对比

- **阻断缺陷（P0）**：由复审前的 **`8` 项**（R1 P0-1..3 + R2 P0-1..4 + S3-QA `ui_look:"flat"` P0）清零至 **`0` 项**。
- **内置配方 Lint 纯净度**：48 套默认配方与全部 112 个 `@variant` 的预检 Lint 均达到 **`100.0 / 100` 且 `0` 告警**（`pixel-64-chibi-sprite` 与 `ui-pixel-rpg-kit` 的 P2 负向表述告警已全部清零）。
- **48 套配方编译与渲染通过率**：由 `47 / 48`（触发 Tier 3 硬否决）提升至 **`48 / 48` 全员 Grade S**（`ui-scifi-tactical-kit` 与 `ui-fantasy-hud-screen@cyber-pop` 均已编译通过并实测 `100.0 / S`）。
- **Python 自动化测试覆盖**：由 `144` 例扩展至 **`170` 例**（新增 `tests/test_v21_backend.py` **18** 项 V2.1 专项测试），全量运行 **`160` 通过 · `10` 平台专属跳过 · `0` 失败 · `0` 错误**。

---

## 二、R1 + R2 双审修复闭环总表（Remediation Closure Table）

| 编号 | 级别 | 问题领域与根因 | 落地修复摘要 | 自动化回归验证证据 | 状态 |
| --- | :---: | --- | --- | --- | :---: |
| **R1 P0-1** | **P0** | 安全边界加固（Endpoint / Role 路径穿越 / LoRA 反序列化与路径覆盖 / Civitai 令牌） | `set_runtime_endpoint()` 仅放行 `http/https`；`import_image_to_project()` 正则锁定安全 `role`；`install_lora_from_url()` 与 `parse_lora_url()` 硬拒 `.ckpt/.pkl/.pt/.bin` 与 `../`；Civitai 令牌强制 `0600` 权限且状态仅返回脱敏掩码 | `test_security_hardening_endpoint_role_and_lora_file_override`、`test_civitai_url_parsing_and_pickle_rejection`、`test_civitai_token_permissions_and_masked_only_status` **PASS** | **CLOSED** |
| **R1 P0-2** | **P0** | ComfyUI 中断取消、WS 粘包解析与 Worker 流隔离 | `_ComfyWSListener` 修复 HTTP 101 握手同包粘连帧解析；`cancel_event` + `/interrupt` 贯通 `run_recipe` / `run_vary_grid` / `_run_ui`；`worker.py` 新增 `stream.call`/`stream.cancel`，隔离 ComfyUI 与非 ComfyUI 取消并在活跃流期间拒绝 `data.move` | `test_ws_listener_parses_piggybacked_frame_in_handshake_packet`、`test_worker_stream_cancel_isolation_and_data_move_guard`、`test_cancellation_and_vram_release_and_progress_forwarding` **PASS** | **CLOSED** |
| **R1 P0-3** | **P0** | VLM 识图子进程防泄漏与 ComfyUI 前置清显存 | `VlmReverseRunner` 在成功、错误及超时路径通过 `try/finally` 销毁并注销 `_ACTIVE_VLM_PROCS`（`vram_residual_mb = 0`）；`service._comfy()` 启动前无条件调用 `release_reverse_vram()` | `test_vlm_subprocess_teardown_on_success_error_and_timeout`、`test_cancellation_and_vram_release_and_progress_forwarding` **PASS** | **CLOSED** |
| **R2 P0-1** | **P0** | `@variant` 配方参数透传与 Anima / Z-Image Turbo 图编译不变量 | `run_recipe()` 补全 `preset_id` 解析后的 `steps/cfg/sampler/scheduler/loras/visual_blocks/pixel_grid/ui_look`；强制 Anima 16px 对齐（`[512, 1536]`）、`CLIPLoader(stable_diffusion)`、共享 `qwen_image_vae`、Turbo LoRA 去重与 `zimage_turbo` 自动路由 | `test_preset_variant_propagation_into_recipe`、`test_anima_t2i_precision_and_turbo_invariants`、`test_anima_pose_and_inpaint_invariants`、`test_anima_visual_blocks_and_trigger_propagation`、`test_zimage_turbo_family_normalization_and_auto_route` **PASS** | **CLOSED** |
| **R2 P0-2** | **P0** | Electron IPC 流式进度/取消通道与三端机械对等 | `desktop/main.cjs` 与 `preload.cjs` 落地 `studio:stream` / `studio:streamProgress` / `studio:streamCancel` 并同步 `60` 项 `ALLOWED_OPS`，`App.tsx` 与 `LoraHub.tsx` 全量接入实时进度与一键取消 | `tests/test_cli_parity.py`（4/4 PASS）+ Playwright E2E（28/28 PASS） | **CLOSED** |
| **R2 P0-3** | **P0** | Tier 3 配方门禁 `qa.checkPresets` 三端闭环 | 实现 `check_presets_catalog()` 全量校验 48 配方、112 变体、20 别名与 2 组可选包，贯通 CLI `qa-gate check-presets` / `qa-gate report`、Worker `qa.checkPresets` 与 Electron `ALLOWED_OPS` | `test_check_presets_gate_passes_100`、`qa-gate report --json`（`tier3_presets = 100.0`）**PASS** | **CLOSED** |
| **R2 P0-4** | **P0** | V2.1 后端专项回归单测补全 | 新增 [test_v21_backend.py](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/tests/test_v21_backend.py) 共 **18** 项完全隔离单测，覆盖图编译、服务安全、逆向 Keep 严格剥离、LoRA 实验室、WS/Worker 流隔离与 Store CRUD | `tests/test_v21_backend.py`（18/18 PASS），全套单测 170 ran / 160 passed / 0 failed | **CLOSED** |
| **S3-QA P0** | **P0** | `presets_v2.json` 非法 `ui_look: "flat"` 编译阻断 | 将 `ui-scifi-tactical-kit`（`@default`、`@amber-mech`）与 `ui-fantasy-hud-screen@cyber-pop` 的 `ui_look` 修正为合法 `"painted"` | 48 配方 × 112 变体 × 20 别名全量编译 + Fixture 渲染：3 处变体均获 Lint **`100.0`**、QA **`100.0 / S`**、`0` fatal | **CLOSED** |
| **R1 + R2 P1** | **P1** | 变体护栏、Anima 标签格式化、遮罩 2× 缩放、Civitai 令牌 UI、Skill 瘦身与像素 Lint 清零 | 补齐 `compile_vary_recipes()` CFG 安全护栏、`format_anima_prompt()` 下划线转空格且保留 `score_X`/`@artist`、`MaskCanvas.tsx` 1×/2× 缩放与羽化反转、`LoraHub.tsx` 令牌抽屉与流取消、`SKILL.md` 精炼至 `76` 行，并消除 `pixel-64-chibi-sprite` 与 `ui-pixel-rpg-kit` 的 P2 负向表述告警 | `test_v21_backend.py`（18/18）、`test_cli_parity.py`（4/4）、48/48 配方 Lint `100.0`（0 warning）、Playwright E2E（28/28）**PASS** | **CLOSED** |

---

## 三、Tier 1 · 静态数据目录、真中文、三端对等与 Python 单测（`100.0 / 100` · PASS）

### 3.1 `qa-gate check-static` 与三端机械对等实测

| 静态资产 / 审计项 | 实测指标 | 硬规范要求 | 状态 |
| --- | --- | --- | :---: |
| `styles_397.json`（Schema v2） | `397` 条；模板中文 `0`；重复标签 `0`；非法管线 `0`；分类负向模板 `12` 套 | `= 397`、`0` 违规、`≥ 8` 套负向 | **PASS** |
| `presets_v2.json` | `48` 套精选配方、`112` 个内联 `@variant`、`20` 个 `PRESET_ID_ALIASES`、`2` 组可选包（`6` 配方）、`8` 套 Anima 配方 | `= 48`、商用零泄漏、编译零报错 | **PASS** |
| `visual_blocks.json` | `36` 块，完整覆盖 5 轨（`medium: 7, lighting: 7, camera: 7, palette: 8, finish: 7`） | `≥ 30` 块、5 轨齐全、真中文 | **PASS** |
| `registry/loras-registry.json` | `87` 枚 LoRA；缺失 `role_slot` = `0`；非法权重扩展名 = `0` | `≥ 86` 枚、安全扩展白名单 | **PASS** |
| 三端机械对等（`cli_parity.py`） | `worker.py` = **`60`** 方法 == `main.cjs ALLOWED_OPS` = **`60`**；`KIT_OPS` = **`17`**（`0` 差集）；CLI 子命令 **`62`** | 三端集合严格相等 | **PASS** |
| Agent Skill 紧凑性 | `skills/silent-cartographer/SKILL.md` 共 **`76` 行**（文档化命令 `54` 项）；`references/cli-schema.md` 完备 | `≤ 120` 行，100% 覆盖命令 | **PASS** |

### 3.2 Python 全量单元测试实测（`.venv/bin/python -m unittest discover -s tests -v`）

> 实测总计：**`170` 用例运行 · `160` 通过 · `10` 跳过 · `0` 失败 · `0` 错误**（总耗时 `149.67s`）。跳过的 `10` 项为预期平台专属用例（`test_data_folder.py` 中 `2` 项 Linux 挂载/文件系统特性用例 + `test_data_folder_windows.py` 中 `8` 项 Windows 专属用例）。

| 测试套件 | 运行数 | 通过 | 跳过 | 失败 / 错误 | 覆盖重点 |
| --- | :---: | :---: | :---: | :---: | --- |
| `tests/test_v21_backend.py`（新增） | **18** | **18** | 0 | 0 | Anima/Turbo 图不变量、安全边界、WS 粘包与流取消隔离、VLM 零残留销毁、逆向 Keep 开关、LoRA 预算/Civitai 令牌、Store CRUD 与 `qa.checkPresets` |
| `tests/test_cli_parity.py` | 4 | 4 | 0 | 0 | `worker.py (60) == main.cjs ALLOWED_OPS (60) == cli.py (62) == SKILL.md (76 行)` 机械对等 |
| `tests/test_qa_v2.py` | 15 | 15 | 0 | 0 | 7 域分析器、双层严重度、12 个 `apply_qa_fix` 算子、总分与一票否决 |
| `tests/test_studio.py` | 40 | 40 | 0 | 0 | 4 引擎图编译、双阶接力、LoRA 实验室、服务状态与工程流转 |
| `tests/test_ui_kit.py` | 22 | 22 | 0 | 0 | 游戏 UI 整屏 / 九宫格拉伸 / 4 态 Alpha / 像素图标与单件重画 |
| `tests/test_data_move.py` | 6 | 6 | 0 | 0 | 数据目录迁移完整性与元数据一致性 |
| `tests/test_data_folder.py` | 57 | 55 | 2 | 0 | 数据目录崩溃安全、锁机制与异常恢复（2 项非挂载环境按预期跳过） |
| `tests/test_data_folder_windows.py` | 8 | 0 | 8 | 0 | Windows 平台专属路径/联接测试（Linux 宿主机按预期全部跳过） |
| **合计** | **170** | **160** | **10** | **0** | **100% PASS（0 失败 / 0 错误）** |

---

## 四、Tier 2 · 6 轴可控消融与 12 图画风逆向基准（均分 `98.91 / 100` · PASS）

### 4.1 6 轴可控消融程序化复验（`6 / 6` 全通 · `40 / 40` 断言通过 · 均分 `100.0`）

| 消融轴 | 复验内容与实测关键指标 | 断言通过 | 得分 | 状态 |
| --- | --- | :---: | :---: | :---: |
| **Axis 1 · 四引擎编译与 Anima 合规** | Krea 2 / MOSS / Z-Image / Anima / Anima Turbo 全部编译通过且 fixture QA 均 `100.0 / S`；Anima 严格映射 `CLIPLoader(type="stable_diffusion", clip_name="qwen_3_06b_base")`、100% 复用 `qwen_image_vae.safetensors`（0 MB 重复下载）、16px 对齐（`1000×1005 → 992×1008`）、`er_sde` + `CFG ≤ 5.0` / Turbo `CFG = 1.0` 且 Turbo LoRA 零重复；Krea 2 vs Anima 渲染输出差异 `MAE = 54.96` | `9 / 9` | **`100.0`** | **PASS** |
| **Axis 2 · 5 轨视觉积木与冲突自修复** | 36 块覆盖全部 5 轨；5 轨代表积木对 `prompt_en / prompt_zh / prompt_anima` 产生独立增量且 Lint 均 `100.0`；同轨超选、像素不兼容、未知积木与跨轨互斥对均准确告警并一键 `autofix_blocks` 收敛至 `valid=True` | `10 / 10` | **`100.0`** | **PASS** |
| **Axis 3 · LoRA 强度扫描与权重预算平衡** | `compile_strength_sweep([0.0, 0.5, 0.8, 1.1])` 严格锁种（`seed=777`）单调注入；超限总权重自动触发 `needs_balance=True` 并缩放至 `≤ 1.35`；蒸馏加速 LoRA 豁免预算；`anima` / `zimage_turbo` / `moss+krea2` / `zimage+krea2` 自动路由 100% 命中 | `6 / 6` | **`100.0`** | **PASS** |
| **Axis 4 · 双阶触发词隔离与 `full_image_polish`** | `moss+krea2` / `zimage+krea2` / `krea2+zimage` 均生成 2 阶段图、`cross_vae_handoff=True`、`vram_flush_barriers=1`、像素空间交接与 MKL 色彩匹配；触发词 0 串台；`full_image_polish=True` 准确全图去塑料感 | `6 / 6` | **`100.0`** | **PASS** |
| **Axis 5 · 真像素工坊（32/64/128）与网格锁** | 32×32、64×64、128×128 精灵精确输出原寸与 4× 最近邻预览，`semi_transparent_pixels == 0`、色数 `≤ 32`、QA 均 `100.0 / S`；真 8×8 锁格图实测 `edge_ratio = 209100.53`、`dirty_pct = 0.0%`、`nn_mae = 0.0` | `4 / 4` | **`100.0`** | **PASS** |
| **Axis 6 · 遮罩重绘零漂移、7 域 QA 与 12 修复算子** | `krea2_inpaint` / `moss_edit` / `anima_inpaint` 实测 `outside_mae ≤ 3.1`（阈值 `≤ 8.0`）、QA 均 `100.0 / S`（`0` fatal）；全部 7 个 QA 域均 `100.0`；全部 12 个 `apply_qa_fix` 算子纯函数幂等收敛并拒绝非法算子 | `5 / 5` | **`100.0`** | **PASS** |

### 4.2 12 图跨画风逆向基准（`qa-gate report --json` · `tier2_reverse` · 均分 `97.83 / 100` · PASS）

> 门禁线：`90.0`（Zero-GPU CPU 兜底门禁 `82.0`）；实测最低单图 `87.0`，错误 `0`，`used_fallback = false`。仅 `R06_neon_cyber` 与 `R12_tall_poster_9_16` 在 CPU 合成几何条纹基准上存在非阻断像素误判（P2 备注）。

| 编号 | 基准用例 | 色板得分 (/25) | 像素判定 | 画幅对齐 | 主体剥离 | 有效画风匹配数 | 总分 |
| --- | --- | :---: | :---: | :---: | :---: | :---: | :---: |
| `R01` | `R01_pixel_sprite` | 25.0 | PASS | PASS | PASS | 5 | **100.0** |
| `R02` | `R02_high_key_pastel_cel` | 25.0 | PASS | PASS | PASS | 5 | **100.0** |
| `R03` | `R03_dark_gothic` | 25.0 | PASS | PASS | PASS | 5 | **100.0** |
| `R04` | `R04_warm_golden_sunset` | 25.0 | PASS | PASS | PASS | 5 | **100.0** |
| `R05` | `R05_monochrome_manga` | 25.0 | PASS | PASS | PASS | 5 | **100.0** |
| `R06` | `R06_neon_cyber` | 25.0 | FAIL（P2 备注） | PASS | PASS | 5 | **87.0** |
| `R07` | `R07_portrait_vertical` | 25.0 | PASS | PASS | PASS | 5 | **100.0** |
| `R08` | `R08_watercolor_landscape` | 25.0 | PASS | PASS | PASS | 5 | **100.0** |
| `R09` | `R09_chinese_ink_wash` | 25.0 | PASS | PASS | PASS | 5 | **100.0** |
| `R10` | `R10_oil_impasto` | 25.0 | PASS | PASS | PASS | 5 | **100.0** |
| `R11` | `R11_pixel_platformer_16x` | 25.0 | PASS | PASS | PASS | 5 | **100.0** |
| `R12` | `R12_tall_poster_9_16` | 25.0 | FAIL（P2 备注） | PASS | PASS | 5 | **87.0** |
| **汇总** | **12 图平均** | **25.0** | **10 / 12** | **12 / 12** | **12 / 12** | **5.0 / 5** | **`97.83`** |

---

## 五、Tier 3 · 48 套精选配方 × 112 变体 × 20 别名全量复验（`99.75` · `48 / 48 Grade S` · PASS）

- **CLI 静态配方门禁（`qa-gate report --json` · `tier3_presets`）**：**`100.0 / 100` · PASS**（`0` errors、`0` warnings；`48` 配方、`112` 变体、`20` 别名、`2` 组可选包 / `6` 配方、`8` 套 Anima 配方、`8` 大分类）。
- **48 套默认配方 Fixture 渲染与 QA 实测**：**`48 / 48` 全部为 Grade S**（45 套 `100.0`，3 套 `96.0` 仅含程序化 Fixture 非阻断 `scattered_value_focus` 提示），平均 QA 得分 **`99.75`**，最低分 **`96.0`**，**`0` 条 fatal issues**，**`0` 条 P0 否决**。
- **112 个内联 `@variant` 编译 + Lint 校验**：**`112 / 112` 编译通过（`0` 错误）**，**`112 / 112` 预检 Lint 满分 `100.0`（`0` 警告）**。
- **20 个 `PRESET_ID_ALIASES` 历史别名**：**`20 / 20` 无损解析通过（`0` 错误）**。
- **重点修复条目专项复验确认**：
  - `ui-scifi-tactical-kit@default`（`ui_look: "painted"`）：Lint **`100.0`**（0 warnings）· Fixture QA **`100.0 / S`**（`ui_kit`，0 fatal）
  - `ui-scifi-tactical-kit@amber-mech`（`ui_look: "painted"`）：Lint **`100.0`**（0 warnings）· Fixture QA **`100.0 / S`**（`ui_kit`，0 fatal）
  - `ui-fantasy-hud-screen@cyber-pop`（`ui_look: "painted"`）：Lint **`100.0`**（0 warnings）· Fixture QA **`100.0 / S`**（`ui_kit`，0 fatal）
  - `pixel-64-chibi-sprite`（`@default` / `@pixel-32` / `@pixel-128`）：Lint 全部 **`100.0`**（**0 P2 advisories**）· Fixture QA 全部 **`100.0 / S`**（`pixel_art`，0 fatal）
  - `ui-pixel-rpg-kit`（`@default` / `@dark-dungeon`）：Lint 全部 **`100.0`**（**0 P2 advisories**）· Fixture QA 全部 **`100.0 / S`**（`ui_kit`，0 fatal）

| # | 配方 ID | 中文名 | 分类 | 管线 | QA 域 | Lint | QA 得分 | 等级 | Warnings | Fatal Issues |
| :-: | --- | --- | --- | --- | --- | :-: | :-: | :-: | --- | --- |
| 01 | `anima-modern-cel` | 现代动画赛璐珞 | `anima-2d` | `anima` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 02 | `anima-theatrical-film` | 剧场版流光云景 | `anima-2d` | `anima` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 03 | `anima-retro-90s-ova` | 90年代复古 OVA | `anima-2d` | `anima` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 04 | `anima-ghibli-watercolor` | 治愈手绘水粉动画 | `anima-2d` | `anima` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 05 | `anima-gothic-dark` | 暗黑哥特二次元 | `anima-2d` | `anima` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 06 | `anima-mecha-scifi` | 机甲硬核科幻动画 | `anima-2d` | `anima` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 07 | `anima-lightnovel-cover` | 轻小说精致封面 | `anima-2d` | `anima` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 08 | `anima-game-splash` | 手游 SSR 高燃立绘 | `anima-2d` | `anima` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 09 | `concept-epic-keyframe` | 史诗奇幻概念原画 | `game-concept` | `moss+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 10 | `concept-megalithic-vista` | 巨构建筑奇观 | `game-concept` | `moss+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 11 | `concept-floating-citadel` | 浮空圣城绘景 | `game-concept` | `moss+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 12 | `concept-gothic-ashen` | 灰烬挽歌哥特美学 | `game-concept` | `moss+krea2` | `concept_style` | 100.0 | **96.0** | S | `scattered_value_focus` | — |
| 13 | `concept-cyber-neotokyo` | 新东京雨夜赛博 | `game-concept` | `krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 14 | `concept-moba-splash` | MOBA 英雄史诗美宣 | `game-concept` | `moss+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 15 | `pixel-64-chibi-sprite` | 64px 真像素 Q 版精灵 | `pixel-forge` | `krea2_pixel` | `pixel_art` | 100.0 | **100.0** | S | — | — |
| 16 | `pixel-32-game-icons` | 32px 复古游戏道具图标 | `pixel-forge` | `krea2_pixel` | `pixel_art` | 100.0 | **100.0** | S | — | — |
| 17 | `pixel-128-arcade-fighter` | 128px 街机格斗大精灵 | `pixel-forge` | `krea2_pixel` | `pixel_art` | 100.0 | **100.0** | S | — | — |
| 18 | `pixel-16-micro-icons` | 16px 超微像素图标 | `pixel-forge` | `krea2_pixel` | `pixel_art` | 100.0 | **100.0** | S | — | — |
| 19 | `pixel-sideview-platformer` | 横版卷轴像素精灵 | `pixel-forge` | `krea2_pixel` | `pixel_art` | 100.0 | **100.0** | S | — | — |
| 20 | `pixel-hd2d-diorama` | HD-2D 八方旅人微缩景 | `pixel-forge` | `moss+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 21 | `stylized-ue5-orbital` | 天穹织痕 UE5 PBR | `stylized-3d` | `moss+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 22 | `stylized-white-ceramic-3d` | 白瓷未来仿生 3D | `stylized-3d` | `moss+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 23 | `stylized-25d-glossy` | 韩系次世代 2.5D 厚涂 | `stylized-3d` | `moss+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 24 | `stylized-arcane-filigree` | 奥术鎏金风格化 3D | `stylized-3d` | `zimage+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 25 | `stylized-guoman-3d` | 次世代国漫 3D 仙侠 | `stylized-3d` | `zimage+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 26 | `stylized-lostark-3d` | 次世代奇幻 3D 角色 | `stylized-3d` | `zimage+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 27 | `photo-35mm-portra` | 35mm 柯达 Portra 胶片 | `photo-cinema` | `zimage+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 28 | `photo-anamorphic-cinema` | 变形宽银幕电影剧照 | `photo-cinema` | `zimage+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 29 | `photo-cinestill-night` | Cinestill 800T 霓虹夜景 | `photo-cinema` | `zimage+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 30 | `photo-east-asian-portrait` | 东亚清透自然人像 | `photo-cinema` | `zimage+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 31 | `photo-lowkey-rembrandt` | 低调伦勃朗雕塑肖像 | `photo-cinema` | `zimage+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 32 | `photo-smartphone-candid` | 反塑料感手机自然随拍 | `photo-cinema` | `krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 33 | `ink-sumi-darkbrush` | 写意水墨狂草飞白 | `traditional-ink` | `moss+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 34 | `ink-xianxia-gold` | 仙侠尊贵金辉画境 | `traditional-ink` | `moss+krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 35 | `ink-blue-green-shanshui` | 千里江山青绿山水 | `traditional-ink` | `moss+krea2` | `concept_style` | 100.0 | **96.0** | S | `scattered_value_focus` | — |
| 36 | `art-classical-oil` | 博物馆大师古典油画 | `traditional-ink` | `zimage` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 37 | `art-deco-watercolor` | 装饰艺术柔水彩 | `traditional-ink` | `krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 38 | `art-vintage-tarot` | 复古鎏金塔罗版画 | `traditional-ink` | `krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 39 | `ui-fantasy-bronze-kit` | 奇幻青铜九宫格 UI 套件 | `game-ui` | `ui_kit` | `ui_kit` | 100.0 | **100.0** | S | — | — |
| 40 | `ui-pixel-rpg-kit` | 复古像素九宫格 UI 套件 | `game-ui` | `ui_kit` | `ui_kit` | 100.0 | **100.0** | S | — | — |
| 41 | `ui-scifi-tactical-kit` | 科幻战术全息 UI 套件 | `game-ui` | `ui_kit` | `ui_kit` | 100.0 | **100.0** | S | — | — |
| 42 | `ui-rpg-item-icons` | RPG 精致道具图标集 | `game-ui` | `ui_icons` | `ui_kit` | 100.0 | **100.0** | S | — | — |
| 43 | `ui-fantasy-hud-screen` | 中文游戏整屏主界面 | `game-ui` | `ui_screen` | `ui_kit` | 100.0 | **100.0** | S | — | — |
| 44 | `sheet-identity-turnaround` | 图生角色四视图设定表 | `sheets-manga` | `krea2_identity_sheet` | `character_sheet` | 100.0 | **100.0** | S | — | — |
| 45 | `sheet-quadview-t2i` | 文生角色四视图设定表 | `sheets-manga` | `krea2_quadview` | `character_sheet` | 100.0 | **100.0** | S | — | — |
| 46 | `sheet-scifi-engineering` | 科幻正背工程设定表 | `sheets-manga` | `krea2_quadview` | `character_sheet` | 100.0 | **100.0** | S | — | — |
| 47 | `sheet-expression-grid` | 角色表情差分设定表 | `sheets-manga` | `krea2` | `concept_style` | 100.0 | **100.0** | S | — | — |
| 48 | `manga-monochrome-inkwork` | 纯正黑白网点漫画 | `sheets-manga` | `krea2` | `concept_style` | 100.0 | **96.0** | S | `scattered_value_focus` | — |

---

## 六、Tier 4 · 桌面端编译与 Playwright E2E 验证记录（PASS）

| 检查项 | 命令 / 范围 | 结果 | 耗时 / 备注 |
| --- | --- | :---: | --- |
| TypeScript 类型检查与 Vite 打包 | `tsc --noEmit && vite build` | **PASS（0 Errors）** | 复审修复后桌面端前端产物零类型与打包报错 |
| Playwright E2E 端到端测试 | `SILENT_CARTOGRAPHER_TEST_BACKEND=fixture` | **28 / 28 PASS** | **`1.1m`**；覆盖全部 **5** 类视口零横向溢出，含 **24** 项既有回归（`workflow.spec.mjs` + `brand.spec.mjs`：8 模式链式流转、`PixelImage` 整数倍缩放、`KitView` 九宫格 4 态、三主题与中文纯净）+ **4** 项 V2.1 新用户故事与 Calm-UI 红线套件（`calm-ui-v2.spec.mjs`：US-1/2 397 画风与 48 配方/@variant/Anima/x2 变体、US-3 5 轨积木/LoRA 效果器/4 格强度条/Civitai 令牌抽屉、US-4 画风逆向与 Keep 开关、US-6/7 底部状态条/远端 ComfyUI/历史配方还原/星标/A-B 对比/自定义预设） |

---

## 七、本机 RTX 4070 SUPER（12 GB VRAM）实机硬件与权重就绪度（透明披露）

> **诚实声明**：本报告所有自动化得分均源自 **Zero-GPU 确定性 `fixture` / CPU 后端**。实机 GPU 视觉签收尚未执行，待按下方清单补齐可选权重并连接 ComfyUI 后完成最终视觉签收。

- **GPU / 驱动**：`NVIDIA GeForce RTX 4070 SUPER`（`12,282 MiB VRAM`，驱动 `580.178.04`，推荐档位 `rtx4070s-12gb`）
- **系统内存 / 平台**：`30.5 GiB RAM` · `Linux x86_64`
- **模型目录**：`/home/winkidney/Models/shared`（附检索 `/home/winkidney/Models/jibijibi-comfyui`），已检测到 **`13`** 枚本地 LoRA 文件
- **ComfyUI 服务与托管运行时**：实机探测时 `comfy_alive = false`；`comfy-runtime-cu130` 与 `silent-cartographer-comfy` 尚未在托管目录安装（可直连本机 `127.0.0.1:8188` 或经 `runtime install` 安装）

| 模型组 ID | 中文名称 | 可选 | 缓存进度 | 体积 | 许可透明标注 | 实机状态 |
| --- | --- | :-: | :-: | :-: | --- | :---: |
| `core-krea2` | Krea 2 Turbo 核心组（INT8 + 风格参考） | 必选 | **4 / 4** | `18.11 GiB` | 商用 OK（含 `qwen_image_vae` 供 Anima 零重复复用） | **已缓存就绪** |
| `core-moss` | MOSS-Image SFT 核心组（含编辑/深度/8 步加速） | 必选 | **6 / 6** | `13.87 GiB` | Apache-2.0 全商用 | **已缓存就绪** |
| `core-zimage` | Z-Image-Base 核心组 + 8 步加速 + Union 2.1 | 可选 | **6 / 6** | `26.14 GiB` | Apache-2.0 全商用 | **已缓存就绪** |
| `pack-pixel-art` | Krea 2 真像素 LoRA 组（32/64/128） | 可选 | **3 / 3** | `0.21 GiB` | MIT 全商用 | **已缓存就绪** |
| `pack-krea2-edit` | Krea 2 身份/通用编辑 V2 + 局部重绘 | 可选 | **3 / 3** | `1.28 GiB` | 个人非商用（编辑 V2）/ 社区（局部重绘） | **已缓存就绪** |
| `pack-sr-upscalers` | 4K/6K 超分（RealESRGAN x4+）与 ToonOut 抠图 | 可选 | **2 / 2** | `0.89 GiB` | BSD-3 / MIT 全商用 | **已缓存就绪** |
| `pack-nsfw-uncensored` | NSFW 解锁可选组（Heretic + MOSS NSFW） | 可选 | **1 / 2** | `4.57 GiB` | Apache-2.0（缺 `MOSS-Image-NSFW-Uncensored-LoRA`） | 部分缓存 |
| `core-anima` | **Anima 二次元核心组（BF16 + Turbo LoRA）** | 可选 | **0 / 3** | `5.14 GiB` | **生成图可商用 · 权重非商用**（复用既有 VAE 0 MB） | **待 `kakunouko` 下载** |
| `pack-anima-lllite` | Anima LLLite 控制组（线稿/深度/姿态/局部重绘） | 可选 | **0 / 4** | `0.10 GiB` | 生成图可商用 · 权重非商用 | **待 `kakunouko` 下载** |
| `pack-style-reverse` | **GPU 画风逆向引擎组（Qwen3-VL-4B + WD-EVA02 + CSD）** | 可选 | **0 / 4** | `6.55 GiB` | Apache-2.0 / CC-BY-4.0 全商用 | **待 `kakunouko` 下载** |

### 实机 GPU 视觉终审路线图（Live GPU Sign-off Checklist）

1. **第一批（立即可跑 — 无需新下载）**：依托本地已缓存的 `core-krea2 / core-moss / core-zimage / pack-pixel-art / pack-krea2-edit / pack-sr-upscalers`，启动 ComfyUI 实测非 Anima 的 40 套精选配方、双采去塑料感（`krea2+zimage` `full_image_polish`）、64px 真像素实测 `edge_ratio`/`dirty_pct` 及 4K Tiled VAE 显存峰值（`≤ 11.5 GB`）。
2. **第二批（`kakunouko` 下载 `core-anima` `5.14 GiB` + `pack-anima-lllite` `0.10 GiB` + `pack-style-reverse` `6.55 GiB` 后执行）**：
   - 实跑 8 套 Anima 二次元配方并验证 16px 对齐、线稿纯净度与零塑料感；
   - 实跑 `qa-gate check-reverse --require-gpu --json` 验证 12 图 GPU 识图反推 `≥ 90.0` 且 `llama.cpp` 子进程销毁后 OS 级显存净残留 `= 0 MB`；
   - 导出 4 类 100% 细节无损视觉核验拼图（`detail_crops_100pct.png`、`pixel_grid_inspect.png`、`value_and_silhouette.png`、`ui_nineslice_inspect.png`）并完成 [QA_METHODOLOGY.md](file:///home/winkidney/mnt/fedora-storage/workspace/d4ctech.com/silent-cartographer/docs/QA_METHODOLOGY.md) 第七节 8 条人工视觉红线签收。
