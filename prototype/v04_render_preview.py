"""
V0.4 - 生成拼豆预览 PNG
=============================

这一步要解决的问题：
    把 V0.2 输出的色号矩阵，用色卡里真实 MARD 颜色画出来。
    这张图就是用户最终看到的"图纸颜色"。

和 V0.1 的区别：
    V0.1 的预览图是"原图的像素化"（原图是什么颜色就显示什么颜色）
    V0.4 的预览图是"拼豆颜色的像素化"（每个像素用真实拼豆色）
    例如 V0.1 显示原图的浅粉色，V0.4 会把它替换成最接近的 MARD 拼豆色

处理流程：
    1. 读取 V0.2 输出的 color_matrix.json
    2. 读取 mard.json 色卡
    3. 创建 24x24 的图像
    4. 把每个格子用对应 MARD 色卡颜色填充
    5. 用 NEAREST 放大到 480x480（保持格子边界清晰）
    6. 保存为 result.png

使用方法：
    python prototype/v04_render_preview.py

预期输出：
    - output/result.png  （480x480 拼豆预览图）
"""

import sys
import os
import json
from PIL import Image

# ========================================
# 全局配置
# ========================================

GRID_SIZE = 24
PREVIEW_SCALE = 20  # 放大倍数，480 = 24 * 20

# 文件路径
MATRIX_PATH = os.path.join(
    os.path.dirname(__file__),
    "output", "color_matrix.json"
)

PALETTE_PATH = os.path.join(
    os.path.dirname(__file__),
    "..", "app", "data", "palettes", "mard.json"
)


# ========================================
# 数据加载
# ========================================

def load_matrix(matrix_path):
    """
    读取色号矩阵 JSON

    输入：color_matrix.json 路径
    输出：二维色号列表 + grid_size
    """
    with open(matrix_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["cells"], data.get("gridSize", GRID_SIZE)


def load_palette_dict(palette_path):
    """
    读取色卡，返回"色号 → RGB 元组"的字典

    输入：mard.json 路径
    输出：字典，格式 {"A1": (250, 244, 200), "H7": (0, 0, 0), ...}

    为什么用元组而不是列表：
        PIL 的 putpixel 需要 (R, G, B) 元组格式。
        从 JSON 读出来是列表，直接转成元组更方便。
    """
    with open(palette_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    palette_dict = {}
    for color in data["colors"]:
        code = color["code"]
        rgb_list = color["rgb"]
        # 把列表转成元组，方便 PIL 使用
        palette_dict[code] = tuple(rgb_list)

    return palette_dict


# ========================================
# 渲染逻辑
# ========================================

def render_bead_pattern(matrix, palette_dict, grid_size):
    """
    用真实拼豆颜色渲染一张 24x24 的小图

    输入：
        matrix       - 24x24 色号矩阵
        palette_dict - 色号到 RGB 元组的字典
        grid_size    - 格子数量（24）
    输出：
        PIL Image 对象，尺寸 24x24，每像素是真实拼豆色

    内部做了什么：
        1. 创建一张 24x24 的 RGB 图像
        2. 遍历矩阵的每个色号
        3. 查字典找到对应的 RGB 值
        4. 用 putpixel 把 RGB 值写入图像对应位置

    为什么用 putpixel 而不一次性给数据：
        putpixel 是 Pillow 最基础的逐像素写入方法。
        虽然慢一点，但代码最直观，初学者容易理解。
        24x24 = 576 个像素，putpixel 完全够用，不会卡。
    """
    # 创建一张空白图像（默认全黑）
    # RGB 模式 = 3 通道（红、绿、蓝），无透明
    img = Image.new("RGB", (grid_size, grid_size))

    # 遍历矩阵的每一个色号，写入对应颜色
    for y in range(grid_size):
        for x in range(grid_size):
            # 从矩阵取出色号
            code = matrix[y][x]

            # 从色卡字典查 RGB 值
            rgb = palette_dict.get(code)

            if rgb is None:
                # 如果色号不存在（理论上不会发生），用灰色标记
                rgb = (128, 128, 128)

            # 写入图像
            img.putpixel((x, y), rgb)

    return img


def upscale_nearest(image, scale):
    """
    用最近邻方式放大图片

    输入：
        image - PIL Image 对象
        scale - 放大倍数
    输出：
        放大后的 PIL Image 对象

    为什么必须用 NEAREST：
        拼豆图每个格子是纯色块。
        NEAREST 放大后每个像素变成一个 20x20 的纯色方块，
        边界清晰，肉眼能数出每个格子。
        如果用 LANCZOS，相邻格子之间会产生过渡色，看起来"模糊"。
    """
    width, height = image.size
    new_size = (width * scale, height * scale)
    enlarged = image.resize(new_size, Image.NEAREST)
    return enlarged


# ========================================
# 主流程
# ========================================

def main():
    """
    主函数：串联 V0.4 流程

    执行顺序：
        加载矩阵 → 加载色卡 → 渲染 24x24 → 放大到 480x480 → 保存
    """
    print("=" * 50)
    print("V0.4 生成拼豆预览 PNG")
    print("=" * 50)

    # ---- 检查输入文件 ----
    if not os.path.exists(MATRIX_PATH):
        print(f"错误：找不到色号矩阵文件 {MATRIX_PATH}")
        print("请先运行 V0.2 生成色号矩阵")
        sys.exit(1)

    # ---- Step 1: 加载色号矩阵 ----
    matrix, grid_size = load_matrix(MATRIX_PATH)
    print(f"色号矩阵: {grid_size}x{grid_size}")

    # ---- Step 2: 加载色卡 ----
    palette_dict = load_palette_dict(PALETTE_PATH)
    print(f"色卡颜色数量: {len(palette_dict)}")

    # ---- Step 3: 渲染 24x24 小图 ----
    small_img = render_bead_pattern(matrix, palette_dict, grid_size)
    print(f"小图尺寸: {small_img.size[0]} x {small_img.size[1]}")

    # ---- Step 4: 放大到 480x480 ----
    preview_img = upscale_nearest(small_img, PREVIEW_SCALE)
    print(f"预览图尺寸: {preview_img.size[0]} x {preview_img.size[1]}")

    # ---- Step 5: 保存 ----
    output_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(output_dir, exist_ok=True)

    output_path = os.path.join(output_dir, "result.png")
    preview_img.save(output_path)
    print(f"已保存: {output_path}")

    print()
    print("Successfully generated bead pattern!")
    print(f"Grid size: {grid_size}x{grid_size}")
    print(f"Total beads: {grid_size * grid_size}")


if __name__ == "__main__":
    main()
