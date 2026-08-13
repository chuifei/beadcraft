"""
V0.1 - 图片像素化原型
=============================

这一步要解决的问题：
    把一张任意尺寸的图片，变成 24x24 的小图。
    这是整个拼豆平台的最底层基石。

处理流程：
    1. 读取图片
    2. 裁剪成正方形（取中心区域）
    3. 缩小到 24x24（降采样）
    4. 保存 24x24 原始小图
    5. 放大到 480x480（最近邻，不产生颜色插值）方便观察

使用方法：
    python prototype/v01_pixelate.py <图片路径>
    python prototype/v01_pixelate.py test.jpg

预期输出：
    - output/pixelated_24x24.png   （24x24 小图）
    - output/preview_480x480.png   （480x480 放大预览图）
    - 控制台打印图片信息
"""

import sys
import os
from PIL import Image

# ========================================
# 全局配置
# ========================================

# 拼豆图纸的格子数量
# 以后可以改成 16, 32, 48, 64 等
# 这里只定义一次，整个脚本都用这个变量，不把 24 写死在其他地方
GRID_SIZE = 24

# 预览图的放大倍数
# 480 = 24 * 20，每个格子放大成 20x20 像素的方块
PREVIEW_SCALE = 20


def load_image(image_path):
    """
    读取图片文件

    输入：图片文件的路径（字符串），例如 "test.jpg"
    输出：PIL Image 对象

    内部做了什么：
        1. 检查文件是否存在
        2. 用 Pillow 打开图片
        3. 转成 RGB 模式（有些 PNG 是 RGBA 带透明通道，有些是灰度图，
           统一转成 RGB 方便后续处理）
    """
    if not os.path.exists(image_path):
        print(f"错误：找不到图片文件 {image_path}")
        sys.exit(1)

    img = Image.open(image_path)
    img = img.convert("RGB")
    return img


def crop_to_square(image):
    """
    把图片裁剪成正方形

    输入：PIL Image 对象（任意尺寸）
    输出：PIL Image 对象（正方形，边长 = 原图较短的一边）

    内部做了什么：
        1. 获取图片的宽和高
        2. 取较短的一边作为正方形的边长
        3. 计算裁剪的起始坐标（居中裁剪）
        4. 用 crop 方法裁剪

    为什么这样设计：
        拼豆图纸是正方形的（24x24），所以输入图片也必须是正方形。
        居中裁剪是最简单的方式，能保留图片的主要部分。
    """
    width, height = image.size

    # 取较短的边作为正方形边长
    side = min(width, height)

    # 计算裁剪的左上角坐标，让裁剪区域居中
    left = (width - side) // 2
    top = (height - side) // 2

    # 右下角坐标 = 左上角 + 边长
    right = left + side
    bottom = top + side

    # crop 方法的参数是 (左, 上, 右, 下)
    cropped = image.crop((left, top, right, bottom))
    return cropped


def downscale(image, grid_size):
    """
    把图片缩小到 grid_size x grid_size

    输入：
        image     - PIL Image 对象
        grid_size - 目标尺寸（例如 24）
    输出：
        PIL Image 对象，尺寸为 grid_size x grid_size

    内部做了什么：
        用 Pillow 的 resize 方法，把图片缩到指定大小。
        使用 LANCZOS 重采样滤镜，这种算法适合缩小图片，
        能比较好地保留原图的颜色信息。

    为什么用 LANCZOS：
        缩小图片时，多个像素合并成一个像素。
        LANCZOS 是一种高质量的插值算法，能减少锯齿和失真。
        后续 V0.2 会把每个像素匹配到拼豆颜色，所以这里需要尽量准确的色彩。
    """
    target_size = (grid_size, grid_size)
    small = image.resize(target_size, Image.LANCZOS)
    return small


def upscale_nearest(image, scale):
    """
    用最近邻方式放大图片

    输入：
        image - PIL Image 对象（小图）
        scale - 放大倍数（整数）
    输出：
        PIL Image 对象（放大后的图）

    内部做了什么：
        用 NEAREST（最近邻）方式放大。
        这种方式不会产生颜色插值——每个像素直接变成一个大的纯色方块。

    为什么必须用 NEAREST 而不是其他：
        如果用 LANCZOS 或 BILINEAR 放大，相邻像素之间会产生过渡色，
        看起来"模糊"了。而拼豆图的特点就是每个格子是纯色的，
        所以必须用 NEAREST 保持每个格子的颜色边界清晰。
    """
    width, height = image.size
    new_size = (width * scale, height * scale)
    enlarged = image.resize(new_size, Image.NEAREST)
    return enlarged


def main():
    """
    主函数：串联整个处理流程

    执行顺序：
        读取图片 → 裁剪正方形 → 缩小到 24x24 → 保存小图 → 放大预览 → 保存预览
    """
    # ---- 检查命令行参数 ----
    if len(sys.argv) < 2:
        print("使用方法：python prototype/v01_pixelate.py <图片路径>")
        print("例如：    python prototype/v01_pixelate.py test.jpg")
        sys.exit(1)

    image_path = sys.argv[1]

    # ---- 创建输出目录 ----
    # 输出文件统一放在 prototype/output/ 目录下
    output_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(output_dir, exist_ok=True)

    # ---- Step 1: 读取图片 ----
    print("=" * 40)
    print("V0.1 图片像素化原型")
    print("=" * 40)
    print(f"输入图片: {image_path}")

    img = load_image(image_path)
    print(f"原始尺寸: {img.size[0]} x {img.size[1]}")

    # ---- Step 2: 裁剪成正方形 ----
    square_img = crop_to_square(img)
    print(f"裁剪后尺寸: {square_img.size[0]} x {square_img.size[1]} (正方形)")

    # ---- Step 3: 缩小到 GRID_SIZE x GRID_SIZE ----
    small_img = downscale(square_img, GRID_SIZE)
    print(f"缩小后尺寸: {small_img.size[0]} x {small_img.size[1]}")

    # ---- Step 4: 保存 24x24 小图 ----
    small_path = os.path.join(output_dir, "pixelated_24x24.png")
    small_img.save(small_path)
    print(f"已保存小图: {small_path}")

    # ---- Step 5: 放大预览 ----
    preview_img = upscale_nearest(small_img, PREVIEW_SCALE)
    preview_path = os.path.join(output_dir, "preview_480x480.png")
    preview_img.save(preview_path)
    print(f"已保存预览图: {preview_path}")

    # ---- 汇总信息 ----
    print()
    print("Successfully generated pixelated image!")
    print(f"Grid size: {GRID_SIZE}x{GRID_SIZE}")
    print(f"Total beads: {GRID_SIZE * GRID_SIZE}")
    print(f"Preview size: {preview_img.size[0]}x{preview_img.size[1]}")


if __name__ == "__main__":
    main()
