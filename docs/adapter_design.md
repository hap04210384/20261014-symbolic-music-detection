# 适配层设计（Adapter Design）v1.0

**日期：2026-10-11　状态：引擎接口已实测确认，适配层实现以此为准**
约束：AnyFIM / TensorFIM 两上游仓库支撑在投论文，**审稿期间一律只读**；
一切适配、优化（含 G3.5 稠密重映射）只发生在本文档定义的适配层。

---

## 1. 引擎清单与调用协议（2026-10-11 逐字读码确认）

| 引擎 | exe 路径（相对 `src/`） | argv 协议 | 输出文件（相对 CWD） | 稠密 ID |
|---|---|---|---|---|
| TensorFIM bitmap（baseline 内核） | `engine_tensorfim/code/engine/run/CoParaCG_baseline.exe` | `<dataset> <support>` | `<dataset>-<support>=Results.txt` | **内核内置**（`buildBitmap()` 内 origToDense 重映射，输出经 `denseToOrig` 反映射） |
| TensorFIM BMMA（wave 引擎） | `engine_tensorfim/code/engine/run/CoParaCG_bmma.exe` | 同上（`RUN_MODE=1` 且 `BMMA_ENGINE=1` → `runWaveEngine()` 批量波） | 同上 | 内置，同上 |
| AnyFIM GivenThreshold | `engine_anyfim/code/AnyFIM-GivenThreshold/x64/Release/CoParaCG.exe` | `<RUN_MODE> <CPU_CORES> <dataset> <support>`（`main(argc,argv)` 支持运行时覆盖，**exe 冒烟待验**） | 同 TensorFIM 命名 | **无** → G3.5 由适配层补 |
| AnyFIM Anytime | `engine_anyfim/code/AnyFIM-Anytime/x64/Release/AnytimeMining.exe` | **无 argv**（编译期硬编码 `..\TransactionSets\accidents.txt`、`UptoStage=20`） | `<transSetFile>-20-stages=Results.txt` | **无** → G3.5 由适配层补 |

### 已确认的引擎行为（读码事实，非推测）

- 输入格式：FIMI 事务集，每行一串非负整数项 ID。
- AnyFIM anytime 主循环（`kernel.cu` main）：第 `Step` 阶段阈值 = `freqPerItem_inSort[Step-1]`
  （即第 Step 高频项的频度），逐阶段把 MFIs 写入 `MFIsPool[Step]`；
  **结果文件含每个阶段的全部 MFI 及其频度、每阶段运行时间**——E3 的 anytime 曲线
  由单次运行的事后重构获得，无需引擎支持中途停止。
- AnyFIM anytime 的 `reduceTransSet` 用 `freqPerItem_inSort[UptoStage]`（第 UptoStage+1 名
  的频度）作为幸存下界；`buildBitmap()` 按 `(itemIDmax+1) × bitmapWords` 开行（**稀疏 ID 空间，
  这正是 G3.5 的优化点**）。
- TensorFIM 两内核 `buildBitmap()` 均已在引擎内做稠密化（行数 = 幸存项数），其 gold 校验纪律
  （`scripts/run_all_configs.py`：输出 MFI 集合与 `data/gold_results/` 逐集合比对）沿用为
  G3.5 等价性验收的模板。

### 运行环境

- GPU：NVIDIA GeForce RTX 3060 Ti（Ampere，sm_86，含 Tensor Core）。
  `nvidia-smi` 报 NVML 初始化失败（驱动/虚拟化层问题，不影响 CUDA runtime）；
  以实际跑通为准，`engine_tensorfim/portable/prebuilt/smcheck.exe` 可作算力自检。

### Anytime exe 的调用技巧（不改动上游）

exe 硬编码相对路径 `..\TransactionSets\accidents.txt`，约定：

```
runs/<exp>/<cfg>/bin/AnytimeMining.exe        ← 从上游复制 exe（复制≠改动）
runs/<exp>/<cfg>/TransactionSets/accidents.txt ← 我们生成的 FIMI 数据用此文件名
CWD = runs/<exp>/<cfg>/bin
```

结果文件落在 `runs/<exp>/<cfg>/TransactionSets/accidents.txt-20-stages=Results.txt`。

---

## 2. 检测范式：查询即事务，命中即 MFI

1. **编码**：MIDI → 事件集（onset, pitch, duration, channel），网格量化
   （粒度由 E5.7 扫描决定，默认初值见 §5）→ 每个量化事件编码为一个项 ID
   （复合编码 `id = (((onset_g × P) + pitch) × D + dur_g) × C + channel` 的分桶版本，
   具体分桶函数在适配层实现并登记）。
2. **事务集**：查询片段 Q → 1 个事务；语料每首曲子 → 1 个事务；共 N+1 行 FIMI 文件。
3. **挖掘**：支持度阈值 σ = 2/(N+1)（命中 = 项集至少同时出现在 Q 与一首库曲中）。
   anytime 模式不设 σ，按阶段频度阈值跑满 UptoStage=20 档，事后按时间轴取各阶段并集。
4. **命中判定与定位**：MFI 项集 S 若 ⊆ Q 且 ⊆ 某库曲事务，则记一次命中；
   项的 onset 分量反映射回区间 → 查询端/库端片段定位（span）。
5. **容噪**（E5.5 的 k-容噪）在编码层实现：查询端事件带容噪键（如音高 ±k 桶并集），
   引擎本身无感。

> 完备性说明（写进论文理论部分，非适配层职责）：MFI 集合由数据与阈值唯一决定，
> 与挖掘顺序无关；适配层不改变数据语义，故引擎侧"可证明召回"不受适配影响。

---

## 3. G3.5 稠密 ID 重映射（适配层实现方案）

**插入点**：FIMI 文件写入之前。

**步骤**：
1. 适配层扫一遍事务集统计项频（与引擎 `getItemsFrequ()` 相同的口径：行内去重后计数）。
2. 按引擎同款规则推导幸存项：
   - GivenThreshold / TensorFIM：`freq(x) ≥ ⌈σ·N⌉`（引擎 `frequencyThreshold = transNum × supportThreshold`）；
   - Anytime：幸存下界 = 频度第 UptoStage+1 名的频度（引擎 `reduceTransSet` 用 `freqPerItem_inSort[UptoStage]`）。
3. 幸存项按**原引擎稳定排序口径**（频度降序、 ties 按 ID 升序的 stable 序）编稠密 ID 0…m−1，
   写 `orig→dense`、`dense→orig` 两张表（JSON 入库）。
4. 事务集按映射重写为 FIMI 文件喂引擎；引擎输出项集经 `dense→orig` 反映射后进入命中判定。

**行为等价性论证**（要点，全文见论文附录）：
- 引擎内部依赖的只是项的频度序、集合成员关系与阈值比较；ID 数值仅用作位图行号
  与数组下标。位图行数从 `itemIDmax+1` 降为幸存项数 m，内存与 GPU 传输量同比下降，
  挖掘语义不变。
- little-endian 扩展的循环顺序虽随 ID 改变，但 MFI 集合是数据在给定阈值下的不变量，
  顺序只影响遍历路径，不影响集合内容。

**硬验收协议**（沿用 TensorFIM gold 纪律）：
- 同一事务集、同一阈值，分别以 (a) 原生稠密 ID 直喂、
  (b) 人为打散到稀疏大 ID + 适配层重映射，两种方式运行；
  输出 MFI 集合（反映射后，无序比较）与频度必须逐集合一致。
- 随机合成事务集 ≥20 组（不同密度/维度/种子）全部通过才算 G3.5 完成。
- E4/E5 默认配置 = 开重映射；off 对照组数据另存，用于消融表。

---

## 4. 运行目录与溯源约定

```
runs/<实验号>/<配置名>/
    bin/                  # 仅 anytime 需要：复制的 exe
    TransactionSets/      # 仅 anytime 需要：accidents.txt（我们的 FIMI 数据）
    input.fimi            # 直调类引擎的输入（登记 sha256，大文件不入 git）
    <dataset>-<thr>=Results.txt
    manifest.json         # 输入/exe 的 sha256、阈值、seed、超时、墙钟时间、
                          # 适配层版本(git commit)、引擎版本(SOURCES.txt 登记号)
    stdout.log
```

- 引擎 exe 一律只读引用上游路径直接调用（anytime exe 例外，见 §1）。
- 每篇论文数字登记到 `docs/paper_number_lineage.md`（脚本 + commit + manifest 指针）。

---

## 5. 适配层 API（Python，`src/adapter/`）

```python
adapter = FIMEngineAdapter(
    engine="tensorfim_bmma" | "tensorfim_bitmap" | "anyfim_gt" | "anyfim_anytime",
    dense=True,                 # G3.5 开关（消融 off 对照）
    quantization={"tpb": 8, "pitch_bins": 1, "dur_bins": ...},  # E5.7 扫描参数
)
adapter.build_corpus(corpus_midi_paths)          # 编码 + 事务集缓存（data/processed/）
hits = adapter.detect(query_midi, support=2/(N+1), timeout=None) -> list[Hit]
```

- `Hit`：`{corpus_id, query_span, corpus_span, itemset, frequency, stage?, engine_meta}`。
- anytime 模式：`detect(..., budget_secs=t)` 以 per-stage 输出重构 t 时刻的命中并集
  （阶段墙钟时间取 `runtimePerStage` 前缀和）。
- 所有公开入口接受 `--seed`；随机性只出现在 planted-copy 数据生成侧，引擎调用本身确定。

## 6. G3.4 sanity check 协议（进入 G1 前的门禁）

1. **冒烟**：TensorFIM 两 exe 在自带 FIMI 数据（mushrooms/chess）上与
   `data/gold_results/` 集合比对通过（复用 `run_all_configs.py` 的比对器）。
2. **AnyFIM 互证**：AnyFIM-GivenThreshold 与 AnytimeMining 在相同小数据上运行，
   与 TensorFIM 输出互证（AnyFIM 无 gold 文件）。
3. **planted**：合成 50 曲、10 对 verbatim 复制 → 召回 = 100%。
4. **G3.5 等价性**：§3 协议 ≥20 组随机合成集全部通过。

四门全过 → G3 完成，进入 G1/G2。
