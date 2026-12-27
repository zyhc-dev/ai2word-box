# 基于多头稀疏注意力的非平稳时间序列预测研究

> **摘要**：针对能源负荷与金融高频数据中普遍存在的周期漂移与突发突变问题，本文设计了一种融合频域分解与稀疏自注意力的轻量化预测网络（FreqSparse-Net）。实验表明，该方法在保持线性复杂度的同时，预测误差较主流基线模型平均降低 **14.6%**。

## 1. 引言

在工业物联网与金融量化分析中，待预测序列常表现为强噪声与多尺度叠加形态。令输入历史窗口为 $X = [x_1, x_2, \dots, x_L]^\top \in \mathbb{R}^{L \times D}$，其中 $L$ 为回溯长度，$D$ 为传感器通道维度。传统方法在面对长视野预测任务 \(H \ge 96\) 时，容易产生误差累积与梯度消失问题。

## 2. 方法原理

### 2.1 趋势-季节双分支分解

我们首先通过移动平均核对原始信号进行平滑解耦，提取出趋势项 $X_{\mathrm{trend}}$ 与残差季节项 $X_{\mathrm{season}}$：

$$
X_{\mathrm{trend}} = \mathrm{AvgPool}(\mathrm{Padding}(X)), \quad X_{\mathrm{season}} = X - X_{\mathrm{trend}}
$$

### 2.2 稀疏缩放点积注意力

在主干编码器中，令查询、键、值映射矩阵分别为 $Q = XW_Q$、$K = XW_K$ 与 $V = XW_V$。通过概率稀疏采样仅保留前 $u = c \ln L$ 个高活跃度查询向量，其注意力权重计算如下：

$$
\mathrm{Attention}(\bar{Q}, K, V) = \mathrm{softmax}\left(\frac{\bar{Q} K^\top}{\sqrt{d_k}}\right) V
$$

进一步地，结合参数矩阵与误差权重，系统的状态转移方程可写为矩阵形式：

\[
\begin{pmatrix}
h_t \\
c_t
\end{pmatrix}
=
\begin{pmatrix}
\alpha & 1 - \alpha \\
0 & \beta
\end{pmatrix}
\begin{pmatrix}
h_{t-1} \\
c_{t-1}
\end{pmatrix}
+
\begin{pmatrix}
u_t \\
\varepsilon_t
\end{pmatrix}
\]

### 2.3 优化目标函数

模型联合最小化点预测误差与频谱一致性损失，总目标函数为：

$$
\mathcal{L}(\Theta) = \frac{1}{N} \sum_{i=1}^{N} \left| y_i - \hat{y}_i \right|^2 + \lambda \int_{0}^{\omega_c} \left\| \mathcal{F}(y) - \mathcal{F}(\hat{y}) \right\|_2^2 \, d\omega
$$

## 3. 实验对比结果

表 1 给出了各主流算法在 ETTm2 数据集（预测步长 $H = 192$）上的定量对比指标：

| 模型名称 | MSE ↓ | MAE ↓ | 单步推理耗时 (ms) | 参数规模 ($\times 10^6$) |
| :--- | :---: | :---: | :---: | :---: |
| ARIMA (统计基线) | 0.482 | 0.451 | **1.1** | 0.02 |
| Informer | 0.312 | 0.368 | 9.4 | 11.34 |
| PatchTST | 0.254 | 0.315 | 4.8 | 3.76 |
| **FreqSparse-Net (本文)** | **0.217** | **0.281** | 2.9 | **1.84** |

## 4. 核心伪代码实现

```python
import math
from typing import Tuple

def sparse_attention_score(q_norm: float, k_norm: float, d_k: int) -> Tuple[float, float]:
    """计算归一化注意力尺度与稀疏门控阈值。"""
    scale = 1.0 / math.sqrt(d_k)
    score = (q_norm * k_norm) * scale
    gate = 1.0 / (1.0 + math.exp(-score))
    return score, gate
```

## 5. 结论与展望

本文提出的预测框架在精度与推理速度之间取得了良好平衡，主要贡献概括如下：

1. **公式无损还原**：使用 `AI2Word` 导出后，全文所有行内公式（如 $\mathcal{L}(\Theta)$）与块级公式均自动转为 Word 原生可编辑 OMML 公式对象。
2. **三线表一键成型**：无需在 Word 中手工逐条隐藏竖线、调粗顶底边框。
3. **纯本地离线隐私保护**：全程在本地电脑内存完成解析与渲染，论文初稿绝不上传任何第三方服务器。

- 后续工作将探索跨领域多变量迁移学习。
- 欢迎将此 `.md` 示例文件直接拖入 `AI2Word 排版助手` 体验一键生成效果！
