"""
V0.6 - Delta E (CIEDE2000) 匹配
================================

这一步要解决的问题：
    V0.5 的 Lab 欧氏距离虽然比 RGB 好很多，但仍然把 L、a、b 三维
    同等对待。CIEDE2000 是目前最精确的色差公式，它加入了：
      - 亮度权重 S_L（人眼在 L≈50 最敏感）
      - 饱和度权重 S_C（高饱和度区域容忍度更大）
      - 色相权重 S_H + 旋转项 R_T（蓝色区域特殊修正）

CIEDE2000 公式：
    ΔE00 = sqrt(
        (ΔL' / (k_L · S_L))²  +   亮度项（加权）
        (ΔC' / (k_C · S_C))²  +   饱和度项（加权）
        (ΔH' / (k_H · S_H))²  +   色相项（加权）
        R_T · (ΔC'/...) · (ΔH'/...)  旋转项（蓝色区域修正）
    )

处理流程：
    1. 复用 V0.5 的 RGB→Lab 转换（代码导入，不重复写）
    2. 实现 CIEDE2000 色差计算
    3. 用 CIEDE2000 替代 Lab 欧氏距离做匹配
    4. 输出色号矩阵
    5. 同时与 V0.2 (RGB) 和 V0.5 (Lab) 三方对比

使用方法：
    python prototype/v06_delta_e.py <像素图路径>
    python prototype/v06_delta_e.py prototype/output/pixelated_24x24.png
"""

import sys
import os
import json
import math
from PIL import Image

# ========================================
# 复用 V0.5 的代码（代码导入，不重复写）
# ========================================
# 把 prototype/ 目录加入搜索路径，这样可以从 v05 导入函数
sys.path.insert(0, os.path.dirname(__file__))

# 从 V0.5 导入 RGB→Lab 转换和色卡加载函数
from v05_lab_match import rgb_to_lab, load_palette, precompute_palette_lab

# V0.5 里的配置常量也直接用
from v05_lab_match import GRID_SIZE, PALETTE_PATH


# ========================================
# CIEDE2000 色差计算（V0.6 的核心算法）
# ========================================

def ciede2000(lab1, lab2):
    """
    计算 CIEDE2000 色差

    输入：两个 Lab 颜色
        lab1 = [L1, a1, b1]  （比如像素的 Lab）
        lab2 = [L2, a2, b2]  （比如色卡颜色的 Lab）
    输出：浮点数，ΔE00 值，越小表示颜色越接近

    这个函数内部按 CIEDE2000 标准分步计算：
        Step 1: 计算饱和度 C 和调整后的 a'
        Step 2: 计算调整后的色相角 h'
        Step 3: 计算 ΔL'、ΔC'、ΔH'
        Step 4: 计算权重函数 S_L、S_C、S_H
        Step 5: 计算旋转项 R_T
        Step 6: 组合成最终 ΔE00

    公式来源：CIE Technical Report 142-2004
    """
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2

    # ---- Step 1: 计算饱和度 C 和 G 因子 ----
    # 饱和度 = sqrt(a² + b²)，表示颜色离灰色有多远
    C1 = math.sqrt(a1 ** 2 + b1 ** 2)
    C2 = math.sqrt(a2 ** 2 + b2 ** 2)

    # 平均饱和度
    C_avg = (C1 + C2) / 2

    # G 因子：对 a 轴做微调（补偿 Lab 空间在蓝色区域的非线性）
    # 25^7 是经验常数
    G = 0.5 * (1 - math.sqrt(C_avg ** 7 / (C_avg ** 7 + 25 ** 7)))

    # 调整后的 a'（用 G 修正）
    a1_prime = (1 + G) * a1
    a2_prime = (1 + G) * a2

    # ---- Step 2: 计算调整后的色相角 h' ----
    # 色相角 = atan2(b, a')，转成角度（0~360）
    C1_prime = math.sqrt(a1_prime ** 2 + b1 ** 2)
    C2_prime = math.sqrt(a2_prime ** 2 + b2 ** 2)

    h1_prime = _hue_angle(a1_prime, b1)
    h2_prime = _hue_angle(a2_prime, b2)

    # ---- Step 3: 计算 ΔL'、ΔC'、ΔH' ----
    # ΔL' = 亮度差（直接相减）
    delta_L_prime = L2 - L1

    # ΔC' = 饱和度差（直接相减）
    delta_C_prime = C2_prime - C1_prime

    # Δh' = 色相差（需要处理角度环绕问题）
    delta_h_prime = _delta_hue(h1_prime, h2_prime, C1_prime, C2_prime)

    # ΔH' = 用三角函数把色相差转成距离
    delta_H_prime = 2 * math.sqrt(C1_prime * C2_prime) * math.sin(math.radians(delta_h_prime) / 2)

    # ---- Step 4: 计算平均值（用于权重函数）----
    L_avg_prime = (L1 + L2) / 2
    C_avg_prime = (C1_prime + C2_prime) / 2

    # 平均色相角（需要处理角度环绕）
    h_avg_prime = _average_hue(h1_prime, h2_prime, C1_prime, C2_prime)

    # ---- Step 5: 计算权重函数 ----
    # T：色相权重因子（不同色相区域的人眼敏感度不同）
    T = (1
         - 0.17 * math.cos(math.radians(h_avg_prime - 30))
         + 0.24 * math.cos(math.radians(2 * h_avg_prime))
         + 0.32 * math.cos(math.radians(3 * h_avg_prime + 6))
         - 0.20 * math.cos(math.radians(4 * h_avg_prime - 63)))

    # Δθ：旋转项的一部分（在蓝色区域 h'≈275° 附近有最大值）
    delta_theta = 30 * math.exp(-((h_avg_prime - 275) / 25) ** 2)

    # S_L：亮度权重（L≈50 时最小，即人眼最敏感）
    S_L = 1 + (0.015 * (L_avg_prime - 50) ** 2) / math.sqrt(20 + (L_avg_prime - 50) ** 2)

    # S_C：饱和度权重（饱和度越高，容忍度越大）
    S_C = 1 + 0.045 * C_avg_prime

    # S_H：色相权重（结合 T 和饱和度）
    S_H = 1 + 0.015 * C_avg_prime * T

    # ---- Step 6: 计算旋转项 R_T ----
    # R_C：中间变量
    R_C = -2 * math.sqrt(C_avg_prime ** 7 / (C_avg_prime ** 7 + 25 ** 7))

    # R_T：旋转项（修正饱和度和色相交点处的误差）
    R_T = R_C * math.sin(math.radians(2 * delta_theta))

    # ---- Step 7: 组合成最终 ΔE00 ----
    # k 值：参数权重，标准条件下全部为 1
    k_L = 1.0
    k_C = 1.0
    k_H = 1.0

    term_L = delta_L_prime / (k_L * S_L)
    term_C = delta_C_prime / (k_C * S_C)
    term_H = delta_H_prime / (k_H * S_H)

    delta_E00 = math.sqrt(
        term_L ** 2 +
        term_C ** 2 +
        term_H ** 2 +
        R_T * term_C * term_H
    )

    return delta_E00


def _hue_angle(a, b):
    """
    计算色相角（0~360 度）

    输入：a 和 b 值
    输出：角度（0~360）

    特殊情况：a=0 且 b=0 时色相角定义为 0
    """
    if a == 0 and b == 0:
        return 0.0

    angle = math.degrees(math.atan2(b, a))

    # atan2 返回 -180~180，转成 0~360
    if angle < 0:
        angle += 360

    return angle


def _delta_hue(h1, h2, C1, C2):
    """
    计算两个色相角的差值（处理 360° 环绕）

    输入：
        h1, h2 - 两个色相角（0~360）
        C1, C2 - 两个饱和度（如果其中一个为 0，色相差无意义，返回 0）
    输出：色相差（-180~180 度）
    """
    # 如果有一个颜色是灰色（饱和度为 0），色相差为 0
    if C1 * C2 == 0:
        return 0.0

    diff = h2 - h1

    # 处理角度环绕：取最短路径
    if diff > 180:
        diff -= 360
    elif diff < -180:
        diff += 360

    return diff


def _average_hue(h1, h2, C1, C2):
    """
    计算两个色相角的平均值（处理 360° 环绕）

    输入：
        h1, h2 - 两个色相角（0~360）
        C1, C2 - 两个饱和度
    输出：平均色相角（0~360）
    """
    if C1 * C2 == 0:
        return h1 + h2

    diff = abs(h1 - h2)

    if diff <= 180:
        return (h1 + h2) / 2
    elif h1 + h2 < 360:
        return (h1 + h2 + 360) / 2
    else:
        return (h1 + h2 - 360) / 2


# ========================================
# Delta E 匹配
# ========================================

def find_nearest_color_delta_e(pixel_rgb, palette_lab):
    """
    用 CIEDE2000 找最接近的色号

    输入：
        pixel_rgb  - 像素的 RGB 值 [R, G, B]
        palette_lab - 预计算了 Lab 的色卡列表

    输出：最接近的色号（字符串）

    和 V0.5 的区别：
        V0.5: lab_distance() → Lab 欧氏距离
        V0.6: ciede2000()    → Delta E 2000（加权 + 旋转修正）
    """
    # 把像素 RGB 转成 Lab
    pixel_lab = rgb_to_lab(pixel_rgb)

    nearest_code = None
    min_distance = float('inf')

    for color in palette_lab:
        distance = ciede2000(pixel_lab, color["lab"])

        if distance < min_distance:
            min_distance = distance
            nearest_code = color["code"]

    return nearest_code


def build_color_matrix_delta_e(image, grid_size, palette_lab):
    """
    用 CIEDE2000 构建色号矩阵
    """
    matrix = []

    for y in range(grid_size):
        row = []
        for x in range(grid_size):
            pixel = image.getpixel((x, y))
            pixel_rgb = [pixel[0], pixel[1], pixel[2]]

            code = find_nearest_color_delta_e(pixel_rgb, palette_lab)
            row.append(code)

        matrix.append(row)

    return matrix


# ========================================
# 三方对比：RGB vs Lab vs Delta E
# ========================================

def compare_all_methods(de_matrix, rgb_matrix_path, lab_matrix_path):
    """
    三方对比：V0.2 (RGB) vs V0.5 (Lab) vs V0.6 (Delta E)

    输入：
        de_matrix       - V0.6 的 Delta E 匹配结果
        rgb_matrix_path  - V0.2 的 color_matrix.json 路径
        lab_matrix_path  - V0.5 的 color_matrix_lab.json 路径
    """
    # 读取 V0.2 和 V0.5 的结果
    rgb_matrix = None
    lab_matrix = None

    if os.path.exists(rgb_matrix_path):
        with open(rgb_matrix_path, "r", encoding="utf-8") as f:
            rgb_matrix = json.load(f)["cells"]

    if os.path.exists(lab_matrix_path):
        with open(lab_matrix_path, "r", encoding="utf-8") as f:
            lab_matrix = json.load(f)["cells"]

    print()
    print("=" * 50)
    print("三方对比：RGB vs Lab vs Delta E (CIEDE2000)")
    print("=" * 50)

    total = len(de_matrix) * len(de_matrix[0])

    if rgb_matrix is None and lab_matrix is None:
        print("（未找到 V0.2/V0.5 的结果文件，跳过对比）")
        return

    # Delta E vs RGB
    if rgb_matrix is not None:
        changed_vs_rgb = 0
        for y in range(len(de_matrix)):
            for x in range(len(de_matrix[0])):
                if de_matrix[y][x] != rgb_matrix[y][x]:
                    changed_vs_rgb += 1
        print(f"Delta E vs RGB:    {changed_vs_rgb} 格变化 ({changed_vs_rgb * 100 // total}%)")

    # Delta E vs Lab
    if lab_matrix is not None:
        changed_vs_lab = 0
        for y in range(len(de_matrix)):
            for x in range(len(de_matrix[0])):
                if de_matrix[y][x] != lab_matrix[y][x]:
                    changed_vs_lab += 1
        print(f"Delta E vs Lab:    {changed_vs_lab} 格变化 ({changed_vs_lab * 100 // total}%)")

    # 三者全部一致
    if rgb_matrix is not None and lab_matrix is not None:
        all_same = 0
        for y in range(len(de_matrix)):
            for x in range(len(de_matrix[0])):
                if de_matrix[y][x] == rgb_matrix[y][x] == lab_matrix[y][x]:
                    all_same += 1
        print(f"三者完全一致:       {all_same} 格 ({all_same * 100 // total}%)")

    # 显示 Delta E 相比 Lab 的具体变化
    if lab_matrix is not None:
        changes = []
        for y in range(len(de_matrix)):
            for x in range(len(de_matrix[0])):
                lab_code = lab_matrix[y][x]
                de_code = de_matrix[y][x]
                if lab_code != de_code:
                    changes.append((x, y, lab_code, de_code))

        if changes:
            print(f"\nDelta E vs Lab 变化示例（最多 20 个）:")
            print(f"  {'坐标':>8}  {'Lab匹配':>8} → {'ΔE00匹配':>8}")
            print(f"  {'-' * 40}")
            for x, y, old, new in changes[:20]:
                print(f"  ({x:2d}, {y:2d})  {old:>8} → {new:>8}")
            if len(changes) > 20:
                print(f"  ... 还有 {len(changes) - 20} 个变化")

    print("\n结论：")
    if lab_matrix is not None:
        changed_vs_lab = sum(1 for y in range(len(de_matrix)) for x in range(len(de_matrix[0])) if de_matrix[y][x] != lab_matrix[y][x])
        if changed_vs_lab == 0:
            print("  Delta E 和 Lab 匹配结果完全一致！")
            print("  说明这张测试图的颜色差异主要体现在亮度方向，")
            print("  Delta E 和 Lab 欧氏距离对此判断相同。")
        else:
            print(f"  Delta E 进一步修正了 {changed_vs_lab} 个格子的匹配，")
            print("  主要在饱和度和色相方向做了更精细的调整。")
            print("  这些修正通常在蓝色/绿色/灰色边界区域最明显。")


# ========================================
# 主流程
# ========================================

def main():
    # ---- 检查命令行参数 ----
    if len(sys.argv) < 2:
        print("使用方法：python prototype/v06_delta_e.py <像素图路径>")
        print("例如：    python prototype/v06_delta_e.py prototype/output/pixelated_24x24.png")
        sys.exit(1)

    image_path = sys.argv[1]

    # ---- 创建输出目录 ----
    output_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(output_dir, exist_ok=True)

    # ---- Step 1: 加载色卡并预计算 Lab ----
    print("=" * 50)
    print("V0.6 MARD 色卡 Delta E (CIEDE2000) 匹配")
    print("=" * 50)

    palette = load_palette(PALETTE_PATH)
    print(f"色卡颜色数量: {len(palette)}")

    print("正在预计算色卡 Lab 值（复用 V0.5 代码）...")
    palette_lab = precompute_palette_lab(palette)
    print(f"Lab 预计算完成（{len(palette_lab)} 种颜色）")

    # ---- Step 2: 读取像素图 ----
    if not os.path.exists(image_path):
        print(f"错误：找不到图片文件 {image_path}")
        sys.exit(1)

    img = Image.open(image_path)
    img = img.convert("RGB")
    print(f"像素图尺寸: {img.size[0]} x {img.size[1]}")

    # ---- Step 3: 用 CIEDE2000 构建色号矩阵 ----
    print("开始匹配（CIEDE2000 Delta E）...")

    matrix = build_color_matrix_delta_e(img, GRID_SIZE, palette_lab)

    print(f"匹配完成！共 {GRID_SIZE}x{GRID_SIZE} = {GRID_SIZE * GRID_SIZE} 个格子")

    # ---- Step 4: 打印矩阵 ----
    print()
    print("色号矩阵 (24x24) - Delta E 匹配:")
    print("-" * (24 * 4 + 1))

    for row in matrix:
        line = "|"
        for code in row:
            line += f"{code:>4}"
        line += "  |"
        print(line)

    print("-" * (24 * 4 + 1))

    # ---- Step 5: 保存矩阵到 JSON ----
    matrix_path = os.path.join(output_dir, "color_matrix_delta_e.json")
    result = {
        "gridSize": GRID_SIZE,
        "brand": "MARD",
        "method": "CIEDE2000",
        "cells": matrix
    }
    with open(matrix_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\nDelta E 色号矩阵已保存: {matrix_path}")

    # ---- Step 6: 三方对比 ----
    rgb_matrix_path = os.path.join(output_dir, "color_matrix.json")
    lab_matrix_path = os.path.join(output_dir, "color_matrix_lab.json")
    compare_all_methods(matrix, rgb_matrix_path, lab_matrix_path)


if __name__ == "__main__":
    main()
