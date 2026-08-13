---
title: BeadCraft
emoji: 🎨
colorFrom: purple
colorTo: pink
sdk: docker
app_port: 7860
pinned: false
license: mit
---

# BeadCraft - 图片转拼豆图纸

上传任意图片，一键生成可打印的拼豆色号图纸。

## 功能
- 图片像素化（24×24 可配置）
- MARD 221 色卡精准匹配（CIEDE2000 色差公式）
- KMeans 颜色量化（控制颜色种类）
- 孤立杂色点降噪（3×3 邻域多数滤波）
- 正式拼豆图纸生成（网格线 + 色号标注 + 统计表）
- 颜色统计与色号矩阵导出

## 技术栈
- Python + Pillow（图像处理）
- NumPy + scikit-learn（数学运算与聚类）
- FastAPI + uvicorn（Web 后端）
