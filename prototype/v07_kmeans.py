"""
V0.7 - KMeans 颜色量化
=====================

这一步要解决的问题：
    之前 V0.2/V0.5/V0.6 是"每个像素独立匹配"——576 个像素各自
    找最近的 MARD 色号。问题是可能产生 50+ 种相近色号，图纸杂乱。

    KMeans 先把 576 个像素聚成 K 组（比如 K=16），每组统一颜色，
    再映射到色卡。效果：颜色种类可控、图纸更干净。

通俗解释 KMeans：
    1. 随机选 K 个"代表色"
    2. 每个像素归到离它最近的代表色
    3. 每组重新算平均值作为新代表色
    4. 重复直到稳定

处理流程：
    24×24 像素（576个 RGB）
        ↓ KMeans 聚类
    K 个聚类中心颜色
        ↓ CIEDE2000 匹配
    K 个 MARD 色号
        ↓ 每个像素查自己的聚类色号
    24×24 色号矩阵（最多 K 种颜色）

使用方法：
    python prototype/v07_kmeans.py <像素图路径> [最大颜色数]
    python prototype/v07_kmeans.py prototype/output/pixelated_24x24.png 16
    python prototype/v07_kmeans.py prototype/output/pixelated_24x24.png 8
"""

import sys
import os
import json
import math
from PIL import Image
import numpy as np
from sklearn.cluster import KMeans

# ========================================
# 复用 V0.5 和 V0.6 的代码
# ========================================
sys.path.insert(0, os.path.dirname(__file__))

# 从 V0.5 导入 RGB→Lab 转换和色卡加载
from v05_lab_match import rgb_to_lab, load_palette, precompute_palette_lab

# 从 V0.6 导入 CIEDE2000 色差计算
from v06_delta_e import ciede2000

# 配置常量
from v05_lab_match import GRID_SIZE, PALETTE_PATH


# ========================================
# KMeans 颜色量化
# ========================================

def extract_pixels(image, grid_size):
    """
    从 24×24 图像中提取所有像素的 RGB 值

    输入：PIL Image 对象（24×24），grid_size
    输出：numpy 数组，形状 (576, 3)，每行是一个 [R, G, B]

    内部做了什么：
        遍历所有像素，收集 RGB 值到一个列表
    """
    pixels = []
    for y in range(grid_size):
        for x in range(grid_size):
            pixel = image.getpixel((x, y))
            pixels.append([pixel[0], pixel[1], pixel[2]])

    # 转成 numpy 数组，KMeans 需要这个格式
    return np.array(pixels, dtype=np.float32)


def run_kmeans(pixels, max_colors):
    """
    用 KMeans 对像素颜色进行聚类

    输入：
        pixels     - numpy 数组 (576, 3)，576 个像素的 RGB
        max_colors - 聚类数量 K（比如 16）
    输出：
        labels     - 每个像素属于哪个聚类，形状 (576,)
        centers    - K 个聚类中心的 RGB，形状 (K, 3)

    内部做了什么：
        调用 sklearn 的 KMeans 算法：
        1. 随机选 K 个初始中心（k-means++ 优化初始化）
        2. 每个像素归到最近中心
        3. 更新中心为该组平均值
        4. 重复直到收敛

    参数说明：
        n_clusters=max_colors   - 聚成 K 类
        random_state=42         - 固定随机种子，保证每次运行结果一样
        n_init=10               - 跑 10 次取最优（避免初始化运气差）
    """
    kmeans = KMeans(
        n_clusters=max_colors,
        random_state=42,
        n_init=10
    )

    # fit 就是执行聚类过程
    kmeans.fit(pixels)

    # labels: 每个像素属于哪个聚类（0 ~ K-1）
    labels = kmeans.labels_

    # cluster_centers_: K 个聚类中心的 RGB 值
    centers = kmeans.cluster_centers_

    return labels, centers


def match_centers_to_palette(centers, palette_lab):
    """
    把 K 个聚类中心匹配到 MARD 色卡

    输入：
        centers     - K 个聚类中心 RGB，形状 (K, 3)
        palette_lab - 预计算了 Lab 的色卡列表
    输出：
        center_colors - 每个聚类中心对应的 MARD 色号，长度 K
                       例如 ["H2", "F6", "M15", ...]

    内部做了什么：
        对每个聚类中心：
        1. 把 RGB 转成 Lab
        2. 用 CIEDE2000 和所有 221 色比较
        3. 取 ΔE00 最小的色号
    """
    center_colors = []

    for i in range(len(centers)):
        # centers 是 float 类型，需要转成 int 的 RGB
        center_rgb = [
            int(round(centers[i][0])),
            int(round(centers[i][1])),
            int(round(centers[i][2]))
        ]

        # 用 CIEDE2000 匹配
        center_lab = rgb_to_lab(center_rgb)

        nearest_code = None
        min_distance = float('inf')

        for color in palette_lab:
            distance = ciede2000(center_lab, color["lab"])
            if distance < min_distance:
                min_distance = distance
                nearest_code = color["code"]

        center_colors.append(nearest_code)

    return center_colors


def build_kmeans_matrix(labels, center_colors, grid_size):
    """
    根据聚类结果构建色号矩阵

    输入：
        labels        - 每个像素的聚类编号，形状 (576,)
        center_colors - 每个聚类对应的 MARD 色号，长度 K
        grid_size     - 24
    输出：
        24×24 色号矩阵

    内部做了什么：
        把一维的 labels 按行重新排成 24×24
        每个位置查 center_colors 得到色号
    """
    matrix = []
    idx = 0  # 一维索引

    for y in range(grid_size):
        row = []
        for x in range(grid_size):
            # labels[idx] 是这个像素的聚类编号
            cluster_id = labels[idx]
            # 查这个聚类对应的色号
            code = center_colors[cluster_id]
            row.append(code)
            idx += 1
        matrix.append(row)

    return matrix


# ========================================
# 对比功能
# ========================================

def compare_with_v06(kmeans_matrix, de_matrix_path, max_colors):
    """
    与 V0.6 (无 KMeans) 的结果对比

    输入：
        kmeans_matrix  - V0.7 的 KMeans 匹配结果
        de_matrix_path  - V0.6 的 color_matrix_delta_e.json 路径
        max_colors      - 本次 KMeans 的 K 值
    """
    if not os.path.exists(de_matrix_path):
        print("（未找到 V0.6 的 color_matrix_delta_e.json，跳过对比）")
        return

    with open(de_matrix_path, "r", encoding="utf-8") as f:
        de_data = json.load(f)
    de_matrix = de_data["cells"]

    # 统计 V0.6 的颜色种类
    de_colors = set()
    for row in de_matrix:
        for code in row:
            de_colors.add(code)

    # 统计 V0.7 的颜色种类
    kmeans_colors = set()
    for row in kmeans_matrix:
        for code in row:
            kmeans_colors.add(code)

    # 统计变化的格子数
    total = len(kmeans_matrix) * len(kmeans_matrix[0])
    changed = 0
    for y in range(len(kmeans_matrix)):
        for x in range(len(kmeans_matrix[0])):
            if kmeans_matrix[y][x] != de_matrix[y][x]:
                changed += 1

    print()
    print("=" * 50)
    print(f"KMeans (K={max_colors}) vs V0.6 Delta E (无量化) 对比")
    print("=" * 50)
    print(f"V0.6 颜色种类:  {len(de_colors)} 种")
    print(f"V0.7 颜色种类:  {len(kmeans_colors)} 种 (上限 {max_colors})")
    print(f"色号变化格子:   {changed} / {total} ({changed * 100 // total}%)")

    print(f"\nV0.7 使用的色号:")
    sorted_colors = sorted(kmeans_colors)
    for code in sorted_colors:
        count = sum(1 for row in kmeans_matrix for c in row if c == code)
        print(f"  {code}: {count} 颗")

    print(f"\n结论：")
    print(f"  KMeans 把颜色种类从 {len(de_colors)} 种压缩到 {len(kmeans_colors)} 种，")
    print(f"  图纸更干净，采购更方便。")
    if len(kmeans_colors) < max_colors:
        print(f"  注意：实际色号 {len(kmeans_colors)} < K={max_colors}，")
        print(f"  因为多个聚类中心匹配到了同一个 MARD 色号。")


# ========================================
# 主流程
# ========================================

def main():
    # ---- 检查命令行参数 ----
    if len(sys.argv) < 2:
        print("使用方法：python prototype/v07_kmeans.py <像素图路径> [最大颜色数]")
        print("例如：    python prototype/v07_kmeans.py prototype/output/pixelated_24x24.png 16")
        sys.exit(1)

    image_path = sys.argv[1]

    # 最大颜色数，默认 16
    if len(sys.argv) >= 3:
        max_colors = int(sys.argv[2])
    else:
        max_colors = 16

    # 限制范围
    if max_colors < 2:
        print("错误：最大颜色数至少为 2")
        sys.exit(1)
    if max_colors > 24:
        print("提示：最大颜色数建议不超过 24")

    # ---- 创建输出目录 ----
    output_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(output_dir, exist_ok=True)

    # ---- Step 1: 加载色卡 ----
    print("=" * 50)
    print(f"V0.7 KMeans 颜色量化 (K={max_colors})")
    print("=" * 50)

    palette = load_palette(PALETTE_PATH)
    print(f"色卡颜色数量: {len(palette)}")

    palette_lab = precompute_palette_lab(palette)
    print(f"Lab 预计算完成")

    # ---- Step 2: 读取像素图 ----
    if not os.path.exists(image_path):
        print(f"错误：找不到图片文件 {image_path}")
        sys.exit(1)

    img = Image.open(image_path)
    img = img.convert("RGB")
    print(f"像素图尺寸: {img.size[0]} x {img.size[1]}")

    # ---- Step 3: 提取所有像素 ----
    pixels = extract_pixels(img, GRID_SIZE)
    print(f"提取像素: {len(pixels)} 个")

    # ---- Step 4: KMeans 聚类 ----
    print(f"正在执行 KMeans 聚类 (K={max_colors})...")

    labels, centers = run_kmeans(pixels, max_colors)

    print(f"聚类完成！得到 {len(centers)} 个聚类中心")

    # 打印聚类中心颜色
    print(f"\n聚类中心颜色（量化后的 K 种颜色）:")
    for i in range(len(centers)):
        r, g, b = int(round(centers[i][0])), int(round(centers[i][1])), int(round(centers[i][2]))
        count = np.sum(labels == i)
        print(f"  聚类{i+1}: RGB({r:3d}, {g:3d}, {b:3d})  包含 {count} 个像素")

    # ---- Step 5: 匹配聚类中心到 MARD 色卡 ----
    print(f"\n正在匹配聚类中心到 MARD 色卡（CIEDE2000）...")

    center_colors = match_centers_to_palette(centers, palette_lab)

    print(f"匹配完成！")
    print(f"\n聚类中心 → MARD 色号映射:")
    for i in range(len(centers)):
        r, g, b = int(round(centers[i][0])), int(round(centers[i][1])), int(round(centers[i][2]))
        count = np.sum(labels == i)
        print(f"  聚类{i+1}: RGB({r:3d},{g:3d},{b:3d}) → {center_colors[i]}  ({count} 颗)")

    # ---- Step 6: 构建色号矩阵 ----
    matrix = build_kmeans_matrix(labels, center_colors, GRID_SIZE)

    print(f"\n匹配完成！共 {GRID_SIZE}x{GRID_SIZE} = {GRID_SIZE * GRID_SIZE} 个格子")

    # ---- Step 7: 打印矩阵 ----
    print()
    print(f"色号矩阵 (24x24) - KMeans K={max_colors}:")
    print("-" * (24 * 4 + 1))

    for row in matrix:
        line = "|"
        for code in row:
            line += f"{code:>4}"
        line += "  |"
        print(line)

    print("-" * (24 * 4 + 1))

    # ---- Step 8: 保存矩阵到 JSON ----
    matrix_path = os.path.join(output_dir, f"color_matrix_kmeans_{max_colors}.json")
    result = {
        "gridSize": GRID_SIZE,
        "brand": "MARD",
        "method": "KMeans+CIEDE2000",
        "maxColors": max_colors,
        "cells": matrix
    }
    with open(matrix_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\nKMeans 色号矩阵已保存: {matrix_path}")

    # ---- Step 9: 与 V0.6 对比 ----
    de_matrix_path = os.path.join(output_dir, "color_matrix_delta_e.json")
    compare_with_v06(matrix, de_matrix_path, max_colors)


if __name__ == "__main__":
    main()
