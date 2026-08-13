"""
V0.5 - Lab 色彩空间匹配
======================

这一步要解决的问题：
    V0.2 用 RGB 欧氏距离做颜色匹配，但 RGB 空间不符合人眼感知。
    本版改用 Lab 色彩空间——一个为人眼感知设计的均匀色彩空间。

为什么 Lab 更好：
    - RGB 空间不均匀：同样距离=30，绿色方向人眼感觉很明显，
      蓝色方向人眼可能感觉差不多。
    - Lab 空间尽量均匀：同样距离的两个颜色，无论在哪个区域，
      人眼感知的差异大致相同。
    - Lab 三维：L=亮度(0~100), a=红绿轴, b=黄蓝轴

处理流程：
    1. 读取 mard.json 色卡 → 把 221 色的 RGB 全部转成 Lab（只算一次）
    2. 读取 V0.1 输出的 24x24 像素图 → 每个像素 RGB 转成 Lab
    3. 对每个像素，计算它与所有 MARD 颜色的 Lab 欧氏距离
    4. 找到距离最小的色号
    5. 输出 24x24 色号矩阵
    6. 与 V0.2 的 RGB 匹配结果对比

RGB → Lab 转换步骤（三步）：
    Step 1: RGB → 线性 RGB（逆 sRGB gamma 校正）
    Step 2: 线性 RGB → XYZ（矩阵乘法，用 sRGB 标准矩阵）
    Step 3: XYZ → Lab（非线性变换，用 D65 标准白点）

使用方法：
    python prototype/v05_lab_match.py <像素图路径>
    python prototype/v05_lab_match.py prototype/output/pixelated_24x24.png

预期输出：
    - 控制台打印 24x24 色号矩阵
    - 保存到 output/color_matrix_lab.json
    - 打印与 V0.2 (RGB 匹配) 的差异对比
"""

import sys
import os
import json
import math
from PIL import Image

# ========================================
# 全局配置
# ========================================

GRID_SIZE = 24

PALETTE_PATH = os.path.join(
    os.path.dirname(__file__),    # prototype/
    "..",                          # backend/
    "app", "data", "palettes",     # app/data/palettes/
    "mard.json"
)


# ========================================
# RGB → Lab 转换（V0.5 的核心知识点）
# ========================================

def srgb_to_linear(c):
    """
    Step 1 的一部分：把单个 sRGB 通道值转成线性值

    输入：0~255 的整数（一个通道的值，如 R=200）
    输出：0~1 的浮点数（线性值）

    为什么要做这一步：
        sRGB 不是线性的——显示器输入 127 的亮度，实际发光不到输入 255 的一半。
        这个公式是 sRGB 标准定义的"逆 gamma 校正"，把非线性的 0~255 转回线性的 0~1。

    公式（来自 sRGB 标准）：
        如果 c > 0.04045：线性值 = ((c + 0.055) / 1.055) ^ 2.4
        否则：             线性值 = c / 12.92
    """
    # 先归一化到 0~1
    c = c / 255.0

    if c > 0.04045:
        return ((c + 0.055) / 1.055) ** 2.4
    else:
        return c / 12.92


def rgb_to_xyz(rgb):
    """
    Step 1 + Step 2：把 RGB 转成 XYZ

    输入：[R, G, B]，每个值 0~255
    输出：[X, Y, Z]，XYZ 三刺激值

    内部做了什么：
        1. 对 R、G、B 分别做逆 gamma 校正（srgb_to_linear）
        2. 用 sRGB 标准矩阵把线性 RGB 转成 XYZ

    这个矩阵是固定的（sRGB 标准，D65 白点）：
        X = 0.4124*R + 0.3576*G + 0.1805*B
        Y = 0.2126*R + 0.7152*G + 0.0722*B
        Z = 0.0193*R + 0.1192*G + 0.9505*B
    （R、G、B 这里是线性值，不是 0~255）
    """
    # 逆 gamma 校正，得到线性 RGB
    r_linear = srgb_to_linear(rgb[0])
    g_linear = srgb_to_linear(rgb[1])
    b_linear = srgb_to_linear(rgb[2])

    # 线性 RGB → XYZ（sRGB 标准矩阵，乘以 100 是因为 XYZ 通常用 0~100 范围）
    X = (0.4124 * r_linear + 0.3576 * g_linear + 0.1805 * b_linear) * 100
    Y = (0.2126 * r_linear + 0.7152 * g_linear + 0.0722 * b_linear) * 100
    Z = (0.0193 * r_linear + 0.1192 * g_linear + 0.9505 * b_linear) * 100

    return [X, Y, Z]


def xyz_to_lab(xyz):
    """
    Step 3：把 XYZ 转成 Lab

    输入：[X, Y, Z]
    输出：[L, a, b]

    内部做了什么：
        1. 用 D65 标准白点做归一化（除以白点的 XYZ 值）
        2. 对归一化后的值做非线性变换（立方根）
        3. 用 Lab 公式计算 L、a、b

    D65 白点（日光标准）：
        Xn=95.047, Yn=100.0, Zn=108.883

    非线性变换函数 f(t)：
        如果 t > 0.008856：f(t) = t ^ (1/3)    （立方根）
        否则：              f(t) = 7.787*t + 16/116

    Lab 公式：
        L = 116 * f(Y/Yn) - 16
        a = 500 * (f(X/Xn) - f(Y/Yn))
        b = 200 * (f(Y/Yn) - f(Z/Zn))
    """
    # D65 标准白点
    Xn = 95.047
    Yn = 100.0
    Zn = 108.883

    # 归一化：除以白点值
    x = xyz[0] / Xn
    y = xyz[1] / Yn
    z = xyz[2] / Zn

    # 非线性变换函数
    def f(t):
        if t > 0.008856:
            return t ** (1.0 / 3.0)
        else:
            return 7.787 * t + 16.0 / 116.0

    fx = f(x)
    fy = f(y)
    fz = f(z)

    # Lab 公式
    L = 116 * fy - 16
    a = 500 * (fx - fy)
    b = 200 * (fy - fz)

    return [L, a, b]


def rgb_to_lab(rgb):
    """
    完整的 RGB → Lab 转换（串联上面三步）

    输入：[R, G, B]，每个值 0~255
    输出：[L, a, b]

    这个函数是对外暴露的接口，内部依次调用：
        rgb_to_xyz → xyz_to_lab
    """
    xyz = rgb_to_xyz(rgb)
    lab = xyz_to_lab(xyz)
    return lab


# ========================================
# 色卡加载 + Lab 预计算
# ========================================

def load_palette(palette_path):
    """从 JSON 读取色卡（和 V0.2 一样）"""
    with open(palette_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    colors = data["colors"]
    print(f"已加载色卡: {data['brand']} {data['version']} 色")
    return colors


def precompute_palette_lab(palette):
    """
    把色卡里 221 种颜色的 RGB 全部转成 Lab

    输入：色卡列表 [{"code": "A1", "rgb": [250, 244, 200]}, ...]
    输出：带 Lab 的色卡列表 [{"code": "A1", "rgb": [...], "lab": [L, a, b]}, ...]

    为什么要预计算：
        色卡只有 221 种颜色，转换一次后可以反复用。
        如果不预计算，每个像素匹配时都要对 221 种颜色各转一次 Lab，
        576 像素 × 221 色 × 3 步转换 = 大量重复计算。
    """
    palette_lab = []
    for color in palette:
        lab = rgb_to_lab(color["rgb"])
        palette_lab.append({
            "code": color["code"],
            "rgb": color["rgb"],
            "lab": lab
        })
    return palette_lab


# ========================================
# Lab 距离匹配
# ========================================

def lab_distance(lab1, lab2):
    """
    计算两个 Lab 颜色之间的欧氏距离

    输入：两个 Lab 值 [L1, a1, b1] 和 [L2, a2, b2]
    输出：浮点数，距离越小颜色越接近

    公式和 RGB 欧氏距离一样：
        distance = sqrt((L1-L2)^2 + (a1-a2)^2 + (b1-b2)^2)

    区别在于：
        - RGB 距离在 RGB 空间里算，空间不均匀
        - Lab 距离在 Lab 空间里算，空间接近均匀
        - 同样的距离值，Lab 更接近人眼感知差异
    """
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    distance = math.sqrt(
        (L1 - L2) ** 2 +
        (a1 - a2) ** 2 +
        (b1 - b2) ** 2
    )
    return distance


def find_nearest_color_lab(pixel_rgb, palette_lab):
    """
    用 Lab 距离找最接近的色号

    输入：
        pixel_rgb  - 像素的 RGB 值 [R, G, B]
        palette_lab - 预计算了 Lab 的色卡列表

    输出：最接近的色号（字符串）

    和 V0.2 的区别：
        V0.2: 直接用 RGB 算距离
        V0.5: 先把像素 RGB 转成 Lab，再用 Lab 算距离
    """
    # 把像素 RGB 转成 Lab
    pixel_lab = rgb_to_lab(pixel_rgb)

    nearest_code = None
    min_distance = float('inf')

    for color in palette_lab:
        distance = lab_distance(pixel_lab, color["lab"])

        if distance < min_distance:
            min_distance = distance
            nearest_code = color["code"]

    return nearest_code


def build_color_matrix_lab(image, grid_size, palette_lab):
    """
    用 Lab 距离构建色号矩阵（和 V0.2 结构一样，只是匹配函数不同）
    """
    matrix = []

    for y in range(grid_size):
        row = []
        for x in range(grid_size):
            pixel = image.getpixel((x, y))
            pixel_rgb = [pixel[0], pixel[1], pixel[2]]

            code = find_nearest_color_lab(pixel_rgb, palette_lab)
            row.append(code)

        matrix.append(row)

    return matrix


# ========================================
# 对比功能：V0.2 (RGB) vs V0.5 (Lab)
# ========================================

def compare_with_rgb_matrix(lab_matrix, rgb_matrix_path):
    """
    对比 Lab 匹配结果和 V0.2 RGB 匹配结果的差异

    输入：
        lab_matrix     - V0.5 的 Lab 匹配色号矩阵
        rgb_matrix_path - V0.2 保存的 color_matrix.json 路径

    输出：打印差异统计
    """
    # 读取 V0.2 的结果
    if not os.path.exists(rgb_matrix_path):
        print("（未找到 V0.2 的 color_matrix.json，跳过对比）")
        return

    with open(rgb_matrix_path, "r", encoding="utf-8") as f:
        rgb_data = json.load(f)

    rgb_matrix = rgb_data["cells"]

    # 逐格对比
    total = len(lab_matrix) * len(lab_matrix[0])
    changed = 0
    changes = []  # 记录具体变化

    for y in range(len(lab_matrix)):
        for x in range(len(lab_matrix[0])):
            rgb_code = rgb_matrix[y][x]
            lab_code = lab_matrix[y][x]

            if rgb_code != lab_code:
                changed += 1
                changes.append((x, y, rgb_code, lab_code))

    print()
    print("=" * 50)
    print("Lab vs RGB 匹配对比")
    print("=" * 50)
    print(f"总格子数: {total}")
    print(f"色号变化的格子: {changed} ({changed * 100 // total}%)")
    print(f"色号不变的格子: {total - changed} ({(total - changed) * 100 // total}%)")

    if changes:
        print(f"\n变化示例（最多显示 20 个）:")
        print(f"  {'坐标':>8}  {'RGB匹配':>8} → {'Lab匹配':>8}")
        print(f"  {'-' * 40}")
        for x, y, old, new in changes[:20]:
            print(f"  ({x:2d}, {y:2d})  {old:>8} → {new:>8}")
        if len(changes) > 20:
            print(f"  ... 还有 {len(changes) - 20} 个变化")

    print("\n结论：")
    if changed == 0:
        print("  Lab 和 RGB 匹配结果完全一致——说明这张测试图的")
        print("  颜色都比较明确，两种方法都能找到相同色号。")
    elif changed < total * 0.1:
        print("  变化较少——大部分格子两种方法结果相同，")
        print("  只有少数边界色号不同。这是正常的。")
    else:
        print("  变化较多——Lab 匹配修正了 RGB 的感知偏差，")
        print("  后续 V0.4 风格预览图能看出颜色差异。")


# ========================================
# 主流程
# ========================================

def main():
    # ---- 检查命令行参数 ----
    if len(sys.argv) < 2:
        print("使用方法：python prototype/v05_lab_match.py <像素图路径>")
        print("例如：    python prototype/v05_lab_match.py prototype/output/pixelated_24x24.png")
        sys.exit(1)

    image_path = sys.argv[1]

    # ---- 创建输出目录 ----
    output_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(output_dir, exist_ok=True)

    # ---- Step 1: 加载色卡并预计算 Lab ----
    print("=" * 50)
    print("V0.5 MARD 色卡 Lab 匹配")
    print("=" * 50)

    palette = load_palette(PALETTE_PATH)
    print(f"色卡颜色数量: {len(palette)}")

    print("正在预计算色卡 Lab 值...")
    palette_lab = precompute_palette_lab(palette)
    print(f"Lab 预计算完成（{len(palette_lab)} 种颜色）")

    # 验证一下转换是否正确（纯白色应该是 L≈100, a≈0, b≈0）
    # H2 是近白色 (254, 255, 255)
    test_lab = rgb_to_lab([254, 255, 255])
    print(f"验证：白色(254,255,255) → Lab({test_lab[0]:.1f}, {test_lab[1]:.1f}, {test_lab[2]:.1f})")
    print(f"  （L 应接近 100，a 和 b 应接近 0）")

    # ---- Step 2: 读取像素图 ----
    if not os.path.exists(image_path):
        print(f"错误：找不到图片文件 {image_path}")
        sys.exit(1)

    img = Image.open(image_path)
    img = img.convert("RGB")
    print(f"像素图尺寸: {img.size[0]} x {img.size[1]}")

    # ---- Step 3: 用 Lab 距离构建色号矩阵 ----
    print(f"开始匹配（Lab 欧氏距离）...")

    matrix = build_color_matrix_lab(img, GRID_SIZE, palette_lab)

    print(f"匹配完成！共 {GRID_SIZE}x{GRID_SIZE} = {GRID_SIZE * GRID_SIZE} 个格子")

    # ---- Step 4: 打印矩阵 ----
    print()
    print("色号矩阵 (24x24) - Lab 匹配:")
    print("-" * (24 * 4 + 1))

    for row in matrix:
        line = "|"
        for code in row:
            line += f"{code:>4}"
        line += "  |"
        print(line)

    print("-" * (24 * 4 + 1))

    # ---- Step 5: 保存矩阵到 JSON ----
    matrix_path = os.path.join(output_dir, "color_matrix_lab.json")
    result = {
        "gridSize": GRID_SIZE,
        "brand": "MARD",
        "method": "Lab",
        "cells": matrix
    }
    with open(matrix_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\nLab 色号矩阵已保存: {matrix_path}")

    # ---- Step 6: 与 V0.2 (RGB) 对比 ----
    rgb_matrix_path = os.path.join(output_dir, "color_matrix.json")
    compare_with_rgb_matrix(matrix, rgb_matrix_path)


if __name__ == "__main__":
    main()
