"""
V0.8 - 去除孤立杂色点（降噪）
==========================

这一步要解决的问题：
    V0.6/V0.7 匹配后的色号矩阵里，可能存在"孤立杂色点"——
    一个格子的颜色和周围 8 个邻居完全不同。比如一大片白色区域里
    突然冒出一个深灰色格子，实际拼豆时这种点往往没有意义，
    反而让图纸看起来杂乱。

    V0.8 用"3×3 邻域多数滤波"来清理这些孤立点：
      - 看每个格子周围 3×3 范围内的 9 个格子（含自己）
      - 统计每种色号出现次数
      - 把当前格子改成出现次数最多的色号
      - 如果没有绝对多数（并列），保持原色不变（避免误杀轮廓）

    关键设计：保留轮廓
      - 如果一个格子虽然和邻居不同，但邻居们也是"五颜六色"（没有
        明确多数），说明这里是细节区域，不强制修改
      - 只在"邻居有明确多数色"时才修改，避免把重要细节抹掉

处理流程：
    色号矩阵（V0.6 或 V0.7）
        ↓ 3×3 邻域多数滤波
    去噪后的色号矩阵
        ↓ 对比
    显示被修改的格子

使用方法：
    python prototype/v08_denoise.py <输入JSON路径>
    python prototype/v08_denoise.py prototype/output/color_matrix_delta_e.json
    python prototype/v08_denoise.py prototype/output/color_matrix_kmeans_16.json
"""

import sys
import os
import json
from collections import Counter

# ========================================
# 3×3 邻域多数滤波（V0.8 的核心算法）
# ========================================

def denoise_matrix(matrix, grid_size, min_majority=5):
    """
    对色号矩阵做 3×3 邻域多数滤波

    输入：
        matrix      - 24×24 色号矩阵（二维列表，元素是色号字符串）
        grid_size   - 24
        min_majority - 最少需要多少票才算是"明确多数"（默认 5）
                       3×3 范围共 9 格，5 票意味着超过一半

    输出：
        new_matrix  - 去噪后的 24×24 色号矩阵

    算法原理：
        对每个格子 (x, y)：
        1. 收集它周围 3×3 范围内的所有色号（含自己）
        2. 统计每种色号出现次数
        3. 找出出现次数最多的色号
        4. 如果最多色号 >= min_majority 且和当前色号不同 → 替换
        5. 否则保持原色不变

    为什么用 min_majority=5？
        3×3 = 9 格，过半（5 票）才认为是"明确多数"。
        如果最多只有 3~4 票，说明周围颜色很混乱（细节区域），
        这时不应该强行修改，否则会抹掉重要细节。
    """
    # 深拷贝矩阵（不修改原始数据）
    new_matrix = [row[:] for row in matrix]

    for y in range(grid_size):
        for x in range(grid_size):
            current_code = matrix[y][x]

            # ---- Step 1: 收集 3×3 邻域 ----
            neighbors = []
            for dy in [-1, 0, 1]:       # 上、中、下
                for dx in [-1, 0, 1]:   # 左、中、右
                    nx, ny = x + dx, y + dy
                    # 边界检查：超出范围的跳过
                    if 0 <= nx < grid_size and 0 <= ny < grid_size:
                        neighbors.append(matrix[ny][nx])

            # ---- Step 2: 统计色号频率 ----
            counter = Counter(neighbors)

            # ---- Step 3: 找出出现最多的色号 ----
            most_common_code, most_common_count = counter.most_common(1)[0]

            # ---- Step 4: 判断是否需要修改 ----
            # 条件：多数色号和当前色号不同，且票数 >= min_majority
            if most_common_code != current_code and most_common_count >= min_majority:
                new_matrix[y][x] = most_common_code

    return new_matrix


def denoise_matrix_iterative(matrix, grid_size, max_iterations=3, min_majority=5):
    """
    迭代降噪：重复执行滤波直到不再变化，或达到最大迭代次数

    为什么要迭代？
        一次滤波可能产生新的孤立点（修改了某个格子后，它又成了新的少数派）。
        多跑几轮直到稳定。

    输入：
        matrix         - 原始色号矩阵
        grid_size      - 24
        max_iterations - 最多迭代几次（默认 3）
        min_majority   - 多数阈值（默认 5）

    输出：
        new_matrix     - 去噪后的矩阵
        iterations_used - 实际迭代了几轮
        changes_per_iter - 每轮修改了多少格
    """
    current = [row[:] for row in matrix]
    changes_per_iter = []

    for iteration in range(max_iterations):
        # 跑一轮滤波
        new_matrix = denoise_matrix(current, grid_size, min_majority)

        # 统计这轮改了多少格
        changed = 0
        for y in range(grid_size):
            for x in range(grid_size):
                if new_matrix[y][x] != current[y][x]:
                    changed += 1

        changes_per_iter.append(changed)
        current = new_matrix

        # 如果这轮没有变化，说明已经稳定了
        if changed == 0:
            break

    return current, len(changes_per_iter), changes_per_iter


# ========================================
# 对比功能
# ========================================

def compare_denoise(original, denoised, grid_size):
    """
    对比去噪前后的差异

    输入：
        original  - 原始矩阵
        denoised  - 去噪后矩阵
        grid_size - 24
    """
    total = grid_size * grid_size
    changed = 0
    changes = []  # (x, y, old_code, new_code)

    for y in range(grid_size):
        for x in range(grid_size):
            if original[y][x] != denoised[y][x]:
                changed += 1
                changes.append((x, y, original[y][x], denoised[y][x]))

    # 统计颜色种类变化
    original_colors = set()
    denoised_colors = set()
    for row in original:
        for code in row:
            original_colors.add(code)
    for row in denoised:
        for code in row:
            denoised_colors.add(code)

    print()
    print("=" * 50)
    print("降噪对比（去噪前 vs 去噪后）")
    print("=" * 50)
    print(f"总格子数:     {total}")
    print(f"修改格子数:   {changed} ({changed * 100 // total}%)")
    print(f"颜色种类:     {len(original_colors)} 种 → {len(denoised_colors)} 种")

    # 减少了哪些色号
    removed_colors = original_colors - denoised_colors
    if removed_colors:
        print(f"被消除的色号: {', '.join(sorted(removed_colors))}")
    else:
        print(f"被消除的色号: 无（没有色号被完全消除）")

    # 显示具体变化
    if changes:
        print(f"\n修改详情（{len(changes)} 格）:")
        print(f"  {'坐标':>8}  {'原始色号':>8} → {'去噪后':>8}")
        print(f"  {'-' * 40}")
        for x, y, old, new in changes:
            print(f"  ({x:2d}, {y:2d})  {old:>8} → {new:>8}")

    print(f"\n结论:")
    if changed == 0:
        print(f"  矩阵已经很干净，没有孤立杂色点需要清理。")
    else:
        print(f"  清理了 {changed} 个孤立杂色点，")
        if removed_colors:
            print(f"  消除了 {len(removed_colors)} 种只出现少数次的杂色色号，")
            print(f"  图纸更干净，减少采购颜色种类。")
        else:
            print(f"  色号种类未减少，但图纸局部更整洁。")


# ========================================
# 可视化：打印矩阵时标记被修改的格子
# ========================================

def print_matrix_with_changes(original, denoised, grid_size, title=""):
    """
    打印矩阵，被修改的格子用方括号 [] 标记

    这样用户可以直观看到哪些格子被改了
    """
    print()
    if title:
        print(title)
    print("-" * (grid_size * 6 + 1))

    for y in range(grid_size):
        line = "|"
        for x in range(grid_size):
            code = denoised[y][x]
            if original[y][x] != denoised[y][x]:
                # 被修改的格子加方括号标记
                line += f"[{code:>4}]"
            else:
                line += f" {code:>4} "
        line += " |"
        print(line)

    print("-" * (grid_size * 6 + 1))


# ========================================
# 主流程
# ========================================

def main():
    # ---- 检查命令行参数 ----
    if len(sys.argv) < 2:
        print("使用方法：python prototype/v08_denoise.py <输入JSON路径>")
        print("例如：    python prototype/v08_denoise.py prototype/output/color_matrix_delta_e.json")
        print("          python prototype/v08_denoise.py prototype/output/color_matrix_kmeans_16.json")
        sys.exit(1)

    input_path = sys.argv[1]

    # ---- 读取输入矩阵 ----
    if not os.path.exists(input_path):
        print(f"错误：找不到文件 {input_path}")
        sys.exit(1)

    with open(input_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    original_matrix = data["cells"]
    grid_size = data["gridSize"]
    method = data.get("method", "unknown")

    # ---- 输出目录 ----
    output_dir = os.path.dirname(input_path)

    # ---- Step 1: 显示原始信息 ----
    print("=" * 50)
    print("V0.8 孤立杂色点降噪（3×3 邻域多数滤波）")
    print("=" * 50)
    print(f"输入文件: {os.path.basename(input_path)}")
    print(f"原始方法: {method}")
    print(f"矩阵尺寸: {grid_size}×{grid_size}")

    # 统计原始颜色
    original_colors = set()
    for row in original_matrix:
        for code in row:
            original_colors.add(code)
    print(f"原始颜色种类: {len(original_colors)} 种")

    # ---- Step 2: 迭代降噪 ----
    print(f"\n开始迭代降噪（最多 3 轮，每轮 3×3 滤波，多数阈值=5）...")

    denoised_matrix, iterations_used, changes_per_iter = denoise_matrix_iterative(
        original_matrix, grid_size, max_iterations=3, min_majority=5
    )

    print(f"降噪完成！实际迭代 {iterations_used} 轮")
    for i, count in enumerate(changes_per_iter):
        print(f"  第 {i+1} 轮: 修改了 {count} 格")
        if count == 0:
            print(f"  （已稳定，无需继续）")

    # ---- Step 3: 打印去噪后矩阵（标记修改的格子）----
    print_matrix_with_changes(
        original_matrix, denoised_matrix, grid_size,
        f"\n去噪后色号矩阵（[方括号] = 被修改的格子）:"
    )

    # ---- Step 4: 对比 ----
    compare_denoise(original_matrix, denoised_matrix, grid_size)

    # ---- Step 5: 保存去噪结果 ----
    # 文件名规则：在原文件名后加 _denoised
    base_name = os.path.basename(input_path)
    name_without_ext = os.path.splitext(base_name)[0]
    output_filename = f"{name_without_ext}_denoised.json"
    output_path = os.path.join(output_dir, output_filename)

    result = {
        "gridSize": grid_size,
        "brand": data.get("brand", "MARD"),
        "method": f"{method} + Denoise(3x3 majority)",
        "sourceFile": base_name,
        "iterations": iterations_used,
        "minMajority": 5,
        "cells": denoised_matrix
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n去噪矩阵已保存: {output_path}")


if __name__ == "__main__":
    main()
