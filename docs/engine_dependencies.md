# 引擎依赖登记（Engine Dependencies）

B 论文复用 A 论文的两台引擎。仓库链接来自两篇在投论文的 CODE AND DATA AVAILABILITY 节。

## 来源论文

| 引擎 | 论文 | 本地 PDF |
|---|---|---|
| AnyFIM | *Anytime Frequent Itemset Mining: A Threshold-Free Progressive Item-Activation Framework with CPU–GPU Heterogeneous Collaboration* | `E:\20261010-paper-Musician meets AI character-02\607dc03d-88fe-4965-ac5f-194fef6c85ee.pdf` |
| TensorFIM | *TensorFIM: Exact Maximal Frequent Itemset Mining on Tensor Cores*（TKDE 在投） | `E:\20261010-paper-Musician meets AI character-02\a52451c4-952a-47e0-ba11-1891bc48246b.pdf` |
| A 论文（已投 EAAI） | *Certified-Exact Anytime Mining of Maximal Frequent Patterns on Million-Transaction Symbolic Music…* | `E:\20261010-paper-Musician meets AI character-02\EAAI-26-31892.pdf`（代码 acceptance 后公开，现为匿名 artifact） |

## 仓库

| 引擎 | URL | 本地位置 | 状态 |
|---|---|---|---|
| AnyFIM | https://github.com/hap04210384/Anytime-Frequent-Itemset-Mining | `kimi_work/src/engine_anyfim/` | ⏳ 待克隆（本环境无法直连 GitHub，见下） |
| TensorFIM | https://github.com/hap04210384/TensorFIM | `kimi_work/src/engine_tensorfim/` | ⏳ 待克隆 |

**已核实（2026-10-11）**：两个仓库均为公开可访问，README 完整。
TensorFIM 含预编译 Windows x64 引擎与 gold 校验集；AnyFIM 含 CUDA/VS2022 工程与基线。

## 手动克隆步骤（作者执行）

在可访问 GitHub 的网络下运行：

```bash
cd "E:\20261010-paper-Musician meets AI character-02\kimi_work"
git clone https://github.com/hap04210384/Anytime-Frequent-Itemset-Mining src/engine_anyfim
git clone https://github.com/hap04210384/TensorFIM src/engine_tensorfim
```

或用浏览器在仓库页 Code → Download ZIP，解压后改名为上述目录名放入 `src/`。
完成后告知，G3 引擎移植随即开始。

## 许可证注意

- AnyFIM 代码：MIT（仓库 LICENSE），B 可放心复用，需保留版权头。
- TensorFIM：复现包性质，复用前确认其 LICENSE 文件条款。
- 两篇论文均在审：B 中引用为 "under review"，代码注释注明来源，B 仓库不把引擎源码重新公开发布（避免在审稿期造成双投稿混淆），仅保留接口层。
