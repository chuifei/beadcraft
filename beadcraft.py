"""
BeadCraft V1.0 - 统一命令行工具
================================

把 V0.1~V0.9 的所有功能整合成一个命令：
    图片 → 像素化 → 颜色匹配 → (可选)KMeans量化 → (可选)降噪 → 拼豆图纸

使用方法：
    # 最简单：用默认参数（Delta E 匹配 + 降噪 + 图纸）
    python beadcraft.py photo.jpg

    # 指定匹配方法
    python beadcraft.py photo.jpg --method rgb
    python beadcraft.py photo.jpg --method lab
    python beadcraft.py photo.jpg --method delta_e    # 默认

    # KMeans 颜色量化（限制颜色种类）
    python beadcraft.py photo.jpg --kmeans 16

    # 关闭降噪
    python beadcraft.py photo.jpg --no-denoise

    # 指定网格大小
    python beadcraft.py photo.jpg --grid 32

    # 完整示例
    python beadcraft.py photo.jpg --method delta_e --kmeans 16 --grid 24 --output ./my_output

参数说明：
    image_path        输入图片路径（必填）
    --method          颜色匹配方法：rgb / lab / delta_e（默认 delta_e）
    --kmeans K        KMeans 颜色量化，K=颜色种类上限（如 --kmeans 16）
    --no-denoise      关闭孤立杂色点降噪（默认开启）
    --grid N          网格大小（默认 24）
    --output DIR      输出目录（默认 ./output）
    --preview-only    只生成预览图，不生成图纸
"""

import sys
import os
import json
import argparse
from collections import Counter
from PIL import Image

# ========================================
# 导入 V0.1~V0.9 的核心函数
# ========================================

# 把 prototype/ 目录加入搜索路径
PROTOTYPE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prototype")
sys.path.insert(0, PROTOTYPE_DIR)

# V0.1: 像素化
from v01_pixelate import load_image, crop_to_square, downscale, upscale_nearest

# V0.2: RGB 匹配
from v02_color_match import find_nearest_color, build_color_matrix

# V0.5: Lab 转换 + 色卡加载
from v05_lab_match import rgb_to_lab, load_palette, precompute_palette_lab

# V0.6: CIEDE2000 色差
from v06_delta_e import ciede2000, find_nearest_color_delta_e, build_color_matrix_delta_e

# V0.7: KMeans 量化
from v07_kmeans import extract_pixels, run_kmeans, match_centers_to_palette, build_kmeans_matrix

# V0.8: 降噪
from v08_denoise import denoise_matrix_iterative

# V0.9: 图纸生成
from v09_pattern_sheet import draw_pattern_sheet


# ========================================
# 色卡路径
# ========================================

PALETTE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "app", "data", "palettes", "mard.json"
)


# ========================================
# Lab 匹配（V0.5 的匹配函数，V0.5 没有单独导出）
# ========================================

def find_nearest_color_lab(pixel_rgb, palette_lab):
    """
    用 Lab 欧氏距离找最接近的色号

    这是 V0.5 的匹配逻辑，V0.5 脚本里定义在 main() 内部，
    这里提取出来供 CLI 调用。
    """
    pixel_lab = rgb_to_lab(pixel_rgb)

    nearest_code = None
    min_distance = float('inf')

    for color in palette_lab:
        lab = color["lab"]
        distance = (
            (pixel_lab[0] - lab[0]) ** 2 +
            (pixel_lab[1] - lab[1]) ** 2 +
            (pixel_lab[2] - lab[2]) ** 2
        ) ** 0.5

        if distance < min_distance:
            min_distance = distance
            nearest_code = color["code"]

    return nearest_code


def build_color_matrix_lab(image, grid_size, palette_lab):
    """用 Lab 欧氏距离构建色号矩阵"""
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
# 统计功能（V0.3 的逻辑）
# ========================================

def count_colors(matrix, palette_dict):
    """
    统计色号矩阵中每种颜色的数量

    输入：
        matrix       - 色号矩阵
        palette_dict - 色号→RGB 字典
    输出：
        排序后的 [(code, count, hex_str), ...] 列表
    """
    counter = Counter()
    for row in matrix:
        for code in row:
            counter[code] += 1

    result = []
    for code, count in counter.most_common():
        rgb = palette_dict.get(code, (0, 0, 0))
        hex_str = "#{:02X}{:02X}{:02X}".format(rgb[0], rgb[1], rgb[2])
        result.append((code, count, hex_str))

    return result


# ========================================
# 核心流水线
# ========================================

def run_pipeline(image_path, method="delta_e", kmeans_k=None,
                 denoise=True, grid_size=24, output_dir="./output",
                 preview_only=False):
    """
    完整的图片→拼豆图纸流水线

    参数：
        image_path   - 输入图片路径
        method        - 匹配方法：rgb / lab / delta_e
        kmeans_k      - KMeans K 值，None 表示不用 KMeans
        denoise       - 是否降噪
        grid_size     - 网格大小
        output_dir    - 输出目录
        preview_only  - 只生成预览，不生成图纸

    返回：
        输出文件路径列表
    """
    output_files = []

    # ---- 创建输出目录 ----
    os.makedirs(output_dir, exist_ok=True)

    # ---- Step 1: 像素化（V0.1）----
    print("[1/6] 像素化...")
    img = load_image(image_path)
    original_size = img.size
    square_img = crop_to_square(img)
    small_img = downscale(square_img, grid_size)

    # 保存 24x24 小图
    pixelated_path = os.path.join(output_dir, "pixelated.png")
    small_img.save(pixelated_path)
    output_files.append(pixelated_path)
    print(f"  原图 {original_size[0]}x{original_size[1]} → {grid_size}x{grid_size}")

    # ---- Step 2: 加载色卡 ----
    print("[2/6] 加载色卡...")
    palette = load_palette(PALETTE_PATH)
    palette_dict = {}
    with open(PALETTE_PATH, "r", encoding="utf-8") as f:
        palette_data = json.load(f)
    for color in palette_data["colors"]:
        palette_dict[color["code"]] = tuple(color["rgb"])

    palette_lab = precompute_palette_lab(palette)

    # ---- Step 3: 颜色匹配 ----
    method_name = {"rgb": "RGB", "lab": "Lab", "delta_e": "CIEDE2000"}.get(method, method)

    if kmeans_k is not None:
        # V0.7: KMeans 量化
        print(f"[3/6] KMeans 量化 (K={kmeans_k}) + {method_name} 匹配...")
        pixels = extract_pixels(small_img, grid_size)
        labels, centers = run_kmeans(pixels, kmeans_k)

        if method == "rgb":
            # KMeans 后用 RGB 匹配聚类中心
            center_colors = []
            for i in range(len(centers)):
                center_rgb = [int(round(centers[i][j])) for j in range(3)]
                nearest = None
                min_dist = float('inf')
                for color in palette:
                    r1, g1, b1 = center_rgb
                    r2, g2, b2 = color["rgb"]
                    dist = ((r1-r2)**2 + (g1-g2)**2 + (b1-b2)**2) ** 0.5
                    if dist < min_dist:
                        min_dist = dist
                        nearest = color["code"]
                center_colors.append(nearest)
        elif method == "lab":
            # KMeans 后用 Lab 匹配聚类中心
            center_colors = []
            for i in range(len(centers)):
                center_rgb = [int(round(centers[i][j])) for j in range(3)]
                center_colors.append(find_nearest_color_lab(center_rgb, palette_lab))
        else:
            # KMeans 后用 Delta E 匹配聚类中心
            center_colors = match_centers_to_palette(centers, palette_lab)

        matrix = build_kmeans_matrix(labels, center_colors, grid_size)
        full_method = f"KMeans(K={kmeans_k})+{method_name}"
    else:
        # 不用 KMeans，直接每像素匹配
        print(f"[3/6] {method_name} 匹配...")
        if method == "rgb":
            matrix = build_color_matrix(small_img, grid_size, palette)
        elif method == "lab":
            matrix = build_color_matrix_lab(small_img, grid_size, palette_lab)
        else:
            matrix = build_color_matrix_delta_e(small_img, grid_size, palette_lab)
        full_method = method_name

    color_count = len(set(code for row in matrix for code in row))
    print(f"  匹配完成，使用 {color_count} 种颜色")

    # ---- Step 4: 降噪（V0.8）----
    if denoise:
        print("[4/6] 孤立杂色点降噪...")
        matrix, iterations, changes = denoise_matrix_iterative(
            matrix, grid_size, max_iterations=3, min_majority=5
        )
        total_changes = sum(changes)
        print(f"  迭代 {iterations} 轮，清理 {total_changes} 格")
        full_method += " + Denoise"

    # 保存色号矩阵 JSON
    matrix_data = {
        "gridSize": grid_size,
        "brand": "MARD",
        "method": full_method,
        "kmeans": kmeans_k,
        "denoise": denoise,
        "cells": matrix
    }
    matrix_path = os.path.join(output_dir, "color_matrix.json")
    with open(matrix_path, "w", encoding="utf-8") as f:
        json.dump(matrix_data, f, ensure_ascii=False, indent=2)
    output_files.append(matrix_path)
    print(f"  色号矩阵: {matrix_path}")

    # ---- Step 5: 颜色统计 ----
    print("[5/6] 颜色统计...")
    stats = count_colors(matrix, palette_dict)
    stats_data = {
        "gridSize": grid_size,
        "totalBeads": grid_size * grid_size,
        "colorCount": len(stats),
        "method": full_method,
        "colors": [
            {"code": code, "count": count, "hex": hex_str}
            for code, count, hex_str in stats
        ]
    }
    stats_path = os.path.join(output_dir, "statistics.json")
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats_data, f, ensure_ascii=False, indent=2)
    output_files.append(stats_path)

    print(f"  {'色号':>6}  {'数量':>6}  {'占比':>6}  HEX")
    print(f"  {'-' * 36}")
    for code, count, hex_str in stats:
        pct = count * 100 // (grid_size * grid_size)
        print(f"  {code:>6}  {count:>6}  {pct:>5}%  {hex_str}")

    if preview_only:
        # 只生成预览图（V0.4 风格）
        print("[6/6] 生成预览图...")
        preview_img = render_preview(small_img, matrix, palette_dict, grid_size)
        preview_path = os.path.join(output_dir, "preview.png")
        preview_img.save(preview_path)
        output_files.append(preview_path)
        print(f"  预览图: {preview_path}")
    else:
        # ---- Step 6: 生成拼豆图纸（V0.9）----
        print("[6/6] 生成拼豆图纸...")
        title = f"BeadCraft - {full_method}"
        sheet_img = draw_pattern_sheet(matrix, palette_dict, grid_size, title)
        sheet_path = os.path.join(output_dir, "pattern_sheet.png")
        sheet_img.save(sheet_path, "PNG")
        output_files.append(sheet_path)
        print(f"  图纸尺寸: {sheet_img.size[0]} x {sheet_img.size[1]} px")
        print(f"  拼豆图纸: {sheet_path}")

    # ---- 汇总 ----
    print()
    print("=" * 50)
    print("完成！输出文件：")
    for f in output_files:
        print(f"  {f}")
    print("=" * 50)

    return output_files


def render_preview(small_img, matrix, palette_dict, grid_size):
    """
    生成简单预览图（V0.4 风格：纯色块放大）
    """
    preview = Image.new("RGB", (grid_size, grid_size))
    for y in range(grid_size):
        for x in range(grid_size):
            code = matrix[y][x]
            rgb = palette_dict.get(code, (128, 128, 128))
            preview.putpixel((x, y), rgb)
    return upscale_nearest(preview, 20)


# ========================================
# 命令行参数解析
# ========================================

def parse_args():
    """
    解析命令行参数

    使用 argparse 模块，支持：
        位置参数：image_path（必填）
        可选参数：--method, --kmeans, --no-denoise, --grid, --output, --preview-only
    """
    parser = argparse.ArgumentParser(
        description="BeadCraft - 图片转拼豆图纸工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  %(prog)s photo.jpg                           # 默认：Delta E + 降噪 + 图纸
  %(prog)s photo.jpg --method rgb              # 用 RGB 匹配
  %(prog)s photo.jpg --kmeans 16              # KMeans 量化到 16 色
  %(prog)s photo.jpg --no-denoise              # 关闭降噪
  %(prog)s photo.jpg --grid 32 --kmeans 24    # 32x32 网格，24 色
  %(prog)s photo.jpg --preview-only           # 只生成预览图
        """
    )

    parser.add_argument(
        "image_path",
        help="输入图片路径（JPG/PNG）"
    )

    parser.add_argument(
        "--method", "-m",
        choices=["rgb", "lab", "delta_e"],
        default="delta_e",
        help="颜色匹配方法（默认：delta_e）"
    )

    parser.add_argument(
        "--kmeans", "-k",
        type=int,
        default=None,
        metavar="K",
        help="KMeans 颜色量化，K=颜色种类上限（如 --kmeans 16）"
    )

    parser.add_argument(
        "--no-denoise",
        action="store_true",
        help="关闭孤立杂色点降噪"
    )

    parser.add_argument(
        "--grid", "-g",
        type=int,
        default=24,
        metavar="N",
        help="网格大小（默认：24）"
    )

    parser.add_argument(
        "--output", "-o",
        default=None,
        metavar="DIR",
        help="输出目录（默认：./output）"
    )

    parser.add_argument(
        "--preview-only",
        action="store_true",
        help="只生成预览图，不生成完整图纸"
    )

    return parser.parse_args()


# ========================================
# 主入口
# ========================================

def main():
    """
    CLI 主入口

    执行流程：
        解析参数 → 调用 run_pipeline → 输出结果
    """
    args = parse_args()

    # 确定输出目录
    if args.output:
        output_dir = args.output
    else:
        # 默认放在脚本同级的 output/ 目录
        output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")

    # 打印配置
    print()
    print("╔══════════════════════════════════════════╗")
    print("║         BeadCraft V1.0 CLI               ║")
    print("╠══════════════════════════════════════════╣")
    print(f"║  输入图片:   {args.image_path:<28}║")
    print(f"║  匹配方法:   {args.method:<28}║")
    print(f"║  KMeans:     {str(args.kmeans) if args.kmeans else '关闭':<28}║")
    print(f"║  降噪:       {'关闭' if args.no_denoise else '开启':<28}║")
    print(f"║  网格大小:   {args.grid:<28}║")
    print(f"║  输出目录:   {output_dir:<28}║")
    print("╚══════════════════════════════════════════╝")
    print()

    # 运行流水线
    run_pipeline(
        image_path=args.image_path,
        method=args.method,
        kmeans_k=args.kmeans,
        denoise=not args.no_denoise,
        grid_size=args.grid,
        output_dir=output_dir,
        preview_only=args.preview_only
    )


if __name__ == "__main__":
    main()
