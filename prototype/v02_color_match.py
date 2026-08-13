"""
V0.2 - MARD 色卡 RGB 匹配
=============================

这一步要解决的问题：
    把 V0.1 生成的 24x24 像素图中的每个像素，
    匹配到最接近的 MARD 拼豆色号。

处理流程：
    1. 读取 mard.json 色卡
    2. 读取 V0.1 输出的 24x24 像素图
    3. 对每个像素，计算它与所有 MARD 颜色的 RGB 欧氏距离
    4. 找到距离最小的色号
    5. 输出 24x24 色号矩阵

使用方法：
    python prototype/v02_color_match.py <像素图路径>
    python prototype/v02_color_match.py prototype/output/pixelated_24x24.png

预期输出：
    - 控制台打印 24x24 色号矩阵
    - 保存色号矩阵到 output/color_matrix.json
"""

import sys
import os
import json
import math
from PIL import Image

# ========================================
# 全局配置
# ========================================

# 格子数量，和 V0.1 保持一致
GRID_SIZE = 24

# 色卡文件路径
PALETTE_PATH = os.path.join(
    os.path.dirname(__file__),    # prototype/
    "..",                          # backend/
    "app", "data", "palettes",     # app/data/palettes/
    "mard.json"
)


# ========================================
# 色卡加载
# ========================================

def load_palette(palette_path):
    """
    从 JSON 文件读取色卡

    输入：JSON 文件路径
    输出：颜色列表，格式为 [{"code": "A1", "rgb": [250, 244, 200]}, ...]

    内部做了什么：
        1. 打开 JSON 文件
        2. 解析 JSON
        3. 返回 colors 列表

    为什么这样设计：
        色卡从 JSON 读取，不写死在代码里。
        以后换品牌（Perler、Hama）只需要换 JSON 文件。
    """
    with open(palette_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    colors = data["colors"]
    print(f"已加载色卡: {data['brand']} {data['version']} 色")
    return colors


# ========================================
# 颜色匹配
# ========================================

def rgb_distance(rgb1, rgb2):
    """
    计算两个 RGB 颜色之间的欧氏距离

    输入：
        rgb1 - 第一个颜色，格式 [R, G, B]，例如 [250, 244, 200]
        rgb2 - 第二个颜色，格式 [R, G, B]，例如 [255, 255, 255]
    输出：
        浮点数，表示两个颜色之间的距离
        距离越小，两个颜色越接近

    内部做了什么：
        使用 RGB 欧氏距离公式：
        distance = sqrt((R1-R2)^2 + (G1-G2)^2 + (B1-B2)^2)

    为什么这样设计：
        这是最直观的颜色距离计算方法。
        后续 V0.5 会改用 Lab 色彩空间，V0.6 会用 Delta E，
        但第一版先用最简单的 RGB 距离，方便理解原理。
    """
    r1, g1, b1 = rgb1
    r2, g2, b2 = rgb2
    distance = math.sqrt(
        (r1 - r2) ** 2 +
        (g1 - g2) ** 2 +
        (b1 - b2) ** 2
    )
    return distance


def find_nearest_color(pixel_rgb, palette):
    """
    在色卡中找到最接近指定像素颜色的色号

    输入：
        pixel_rgb - 像素的 RGB 值，格式 [R, G, B]
        palette   - 色卡列表，格式 [{"code": "A1", "rgb": [...]}, ...]
    输出：
        最接近的色号（字符串），例如 "A1"

    内部做了什么：
        1. 遍历色卡中的每一种颜色
        2. 计算像素颜色与该色卡颜色的 RGB 距离
        3. 记录距离最小的色号
        4. 返回该色号

    为什么这样设计：
        这是最简单的"暴力搜索"方法——把每个像素和所有 221 种颜色比较，
        取距离最小的。对于 24x24=576 个像素 × 221 种颜色 = 127,296 次计算，
        对现代电脑来说瞬间完成，不需要优化。
    """
    nearest_code = None       # 最接近的色号
    min_distance = float('inf')  # 最小距离，初始设为无穷大

    for color in palette:
        # 计算像素颜色与当前色卡颜色的距离
        distance = rgb_distance(pixel_rgb, color["rgb"])

        # 如果比之前的最小距离还小，就更新
        if distance < min_distance:
            min_distance = distance
            nearest_code = color["code"]

    return nearest_code


# ========================================
# 主流程
# ========================================

def build_color_matrix(image, grid_size, palette):
    """
    把整张图片转成色号矩阵

    输入：
        image     - PIL Image 对象（24x24）
        grid_size - 格子数量（24）
        palette   - 色卡列表
    输出：
        二维列表，格式 [["A1", "B3", ...], ["H7", "A1", ...], ...]

    内部做了什么：
        1. 遍历图片的每一个像素
        2. 获取像素的 RGB 值
        3. 调用 find_nearest_color 找到最接近的色号
        4. 把色号存入矩阵
    """
    matrix = []

    for y in range(grid_size):
        # 每一行的色号列表
        row = []
        for x in range(grid_size):
            # 获取像素的 RGB 值
            # getpixel 返回 (R, G, B) 元组
            pixel = image.getpixel((x, y))

            # 转成列表格式，方便和色卡数据比较
            pixel_rgb = [pixel[0], pixel[1], pixel[2]]

            # 找到最接近的 MARD 色号
            code = find_nearest_color(pixel_rgb, palette)

            row.append(code)

        matrix.append(row)

    return matrix


def print_matrix(matrix):
    """
    打印色号矩阵到控制台

    输入：二维色号列表
    输出：无（直接打印）

    内部做了什么：
        每行打印，色号之间用空格分隔
        为了对齐，色号固定占 4 个字符宽度
    """
    print()
    print("色号矩阵 (24x24):")
    print("-" * (24 * 4 + 1))

    for row in matrix:
        line = "|"
        for code in row:
            # 每个色号占 4 个字符，右对齐
            line += f"{code:>4}"
        line += "  |"
        print(line)

    print("-" * (24 * 4 + 1))


def main():
    """
    主函数：串联整个 V0.2 流程

    执行顺序：
        加载色卡 → 读取像素图 → 逐像素匹配 → 打印矩阵 → 保存 JSON
    """
    # ---- 检查命令行参数 ----
    if len(sys.argv) < 2:
        print("使用方法：python prototype/v02_color_match.py <像素图路径>")
        print("例如：    python prototype/v02_color_match.py prototype/output/pixelated_24x24.png")
        sys.exit(1)

    image_path = sys.argv[1]

    # ---- 创建输出目录 ----
    output_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(output_dir, exist_ok=True)

    # ---- Step 1: 加载色卡 ----
    print("=" * 50)
    print("V0.2 MARD 色卡 RGB 匹配")
    print("=" * 50)

    palette = load_palette(PALETTE_PATH)
    print(f"色卡颜色数量: {len(palette)}")

    # ---- Step 2: 读取像素图 ----
    if not os.path.exists(image_path):
        print(f"错误：找不到图片文件 {image_path}")
        sys.exit(1)

    img = Image.open(image_path)
    img = img.convert("RGB")
    print(f"像素图尺寸: {img.size[0]} x {img.size[1]}")

    # 检查图片尺寸是否正确
    if img.size[0] != GRID_SIZE or img.size[1] != GRID_SIZE:
        print(f"警告：图片尺寸不是 {GRID_SIZE}x{GRID_SIZE}，结果可能不正确")

    # ---- Step 3: 构建色号矩阵 ----
    print(f"开始匹配（每个像素 vs {len(palette)} 种颜色）...")

    matrix = build_color_matrix(img, GRID_SIZE, palette)

    print(f"匹配完成！共 {GRID_SIZE}x{GRID_SIZE} = {GRID_SIZE * GRID_SIZE} 个格子")

    # ---- Step 4: 打印矩阵 ----
    print_matrix(matrix)

    # ---- Step 5: 保存矩阵到 JSON ----
    matrix_path = os.path.join(output_dir, "color_matrix.json")
    result = {
        "gridSize": GRID_SIZE,
        "brand": "MARD",
        "cells": matrix
    }
    with open(matrix_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n色号矩阵已保存: {matrix_path}")


if __name__ == "__main__":
    main()
