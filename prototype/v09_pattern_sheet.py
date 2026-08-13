"""
V0.9 - 拼豆图纸生成（网格线 + 色号标注 + 统计表）
====================================================

这一步要解决的问题：
    V0.4 只是"每个格子涂上颜色"，但实际拼豆时用户需要知道：
      - 每个格子是什么色号
      - 每行每列的坐标（方便定位）
      - 总共需要多少颗每种颜色的豆子
    V0.9 把这些信息全部画到一张高分辨率 PNG 里，
    打印出来就能直接对着拼。

图纸布局：
    ┌─────────────────────────────────────────┐
    │          拼豆图纸标题                    │
    ├────┬──┬──┬──┬──┬──┬─────┬──┬──┬──┬──┤
    │    │ 0│ 1│ 2│ 3│..│     │21│22│23│  ← 列号
    ├────┼──┼──┼──┼──┼──┼─────┼──┼──┼──┼──┤
    │ 0  │H2│H2│H2│H2│..│ ... │H2│H2│H2│  ← 行0
    │ 1  │H2│H2│H2│H2│..│ ... │H2│H2│H2│
    │ .. │..│..│..│..│..│ ... │..│..│..│
    │ 23 │H2│H2│H2│H2│..│ ... │H2│H2│H2│
    ├────┴──┴──┴──┴──┴──┴─────┴──┴──┴──┴──┤
    │  统计表：色号 | 数量 | 色块              │
    │  H2   | 347  | ████                   │
    │  H14  |  27  | ███                    │
    │  ...                                    │
    └─────────────────────────────────────────┘

使用方法：
    python prototype/v09_pattern_sheet.py <输入JSON路径>
    python prototype/v09_pattern_sheet.py prototype/output/color_matrix_delta_e_denoised.json
    python prototype/v09_pattern_sheet.py prototype/output/color_matrix_kmeans_16_denoised.json
"""

import sys
import os
import json
from collections import Counter
from PIL import Image, ImageDraw, ImageFont

# ========================================
# 布局配置常量
# ========================================

GRID_SIZE = 24

# 每个格子的像素大小
CELL_SIZE = 48

# 边距
MARGIN_TOP = 60       # 顶部留白（标题）
MARGIN_BOTTOM = 40    # 底部留白
MARGIN_LEFT = 50      # 左侧留白（行号）
MARGIN_RIGHT = 40     # 右侧留白

# 行号/列号区域宽度
LABEL_SIZE = 30       # 行号列宽 = 列号行高

# 统计表配置
STATS_COL_WIDTH = 80     # 色号列宽
STATS_COUNT_WIDTH = 60   # 数量列宽
STATS_COLOR_WIDTH = 80    # 色块列宽
STATS_ROW_HEIGHT = 28     # 统计表每行高度
STATS_MARGIN = 40        # 统计表与主图的间距
STATS_HEADER_HEIGHT = 35  # 统计表标题行高度

# 颜色
COLOR_GRID_LINE = (180, 180, 180)      # 网格线颜色（浅灰）
COLOR_GRID_LINE_BOLD = (60, 60, 60)    # 加粗网格线颜色（深灰，每5格一道）
COLOR_LABEL = (80, 80, 80)             # 行号列号颜色
COLOR_TEXT_DARK = (255, 255, 255)      # 深色格子上的文字颜色（白色）
COLOR_TEXT_LIGHT = (30, 30, 30)        # 浅色格子上的文字颜色（黑色）
COLOR_BG = (255, 255, 255)             # 背景色（白色）
COLOR_TITLE = (40, 40, 40)            # 标题颜色
COLOR_STATS_BORDER = (200, 200, 200)  # 统计表边框


# ========================================
# 字体加载
# ========================================

def get_font(size):
    """
    加载 TrueType 字体

    优先尝试 Windows 自带字体，找不到就用默认。

    为什么不直接用 ImageFont.load_default()？
        默认字体太小（约 10px），在 48px 的格子里看不清色号。
        用 TrueType 字体可以精确控制大小。
    """
    font_paths = [
        "C:/Windows/Fonts/arial.ttf",           # Windows Arial
        "C:/Windows/Fonts/consola.ttf",          # Windows Consolas
        "C:/Windows/Fonts/segoeui.ttf",          # Windows Segoe UI
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",  # Linux
        "/System/Library/Fonts/Helvetica.ttc",   # macOS
    ]

    for path in font_paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)

    # 兜底：默认字体
    return ImageFont.load_default()


# ========================================
# 颜色亮度判断
# ========================================

def get_luminance(rgb):
    """
    计算 RGB 颜色的相对亮度

    输入：(R, G, B) 元组
    输出：0~255 的亮度值

    作用：判断这个颜色是"深色"还是"浅色"，
    从而决定在上面写白色字还是黑色字。

    公式：0.299*R + 0.587*G + 0.114*B
    这是 ITU-R BT.601 标准，模拟人眼对 RGB 的不同敏感度。
    人眼对绿色最敏感（0.587），红色次之（0.299），蓝色最不敏感（0.114）。
    """
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def get_text_color(bg_rgb):
    """
    根据背景色返回适合的文字颜色

    输入：背景 RGB
    输出：白色 (255,255,255) 或 黑色 (30,30,30)

    原理：
        亮度 > 140 → 浅色背景 → 用黑色字
        亮度 <= 140 → 深色背景 → 用白色字
    """
    luminance = get_luminance(bg_rgb)
    if luminance > 140:
        return COLOR_TEXT_LIGHT
    else:
        return COLOR_TEXT_DARK


# ========================================
# 绘制主图纸
# ========================================

def draw_pattern_sheet(matrix, palette_dict, grid_size, title=""):
    """
    绘制完整拼豆图纸

    输入：
        matrix       - 24×24 色号矩阵
        palette_dict - 色号→RGB 字典
        grid_size    - 24
        title        - 图纸标题

    输出：PIL Image 对象

    内部做了什么：
        1. 计算图纸总尺寸
        2. 创建白色背景
        3. 画标题
        4. 画列号（顶部）
        5. 画行号（左侧）
        6. 画每个格子（填色 + 色号文字 + 网格线）
        7. 在右侧画统计表
    """
    # ---- Step 1: 统计颜色种类和数量 ----
    color_counter = Counter()
    for row in matrix:
        for code in row:
            color_counter[code] += 1
    # 按数量降序排列
    sorted_colors = color_counter.most_common()

    # ---- Step 2: 计算总尺寸 ----
    # 主图区域
    grid_width = grid_size * CELL_SIZE
    grid_height = grid_size * CELL_SIZE

    # 统计表区域
    stats_total_width = STATS_COL_WIDTH + STATS_COUNT_WIDTH + STATS_COLOR_WIDTH
    stats_total_height = STATS_HEADER_HEIGHT + len(sorted_colors) * STATS_ROW_HEIGHT + 10
    # 统计表和主图取较高的那个
    stats_height = max(stats_total_height, grid_height + LABEL_SIZE)

    # 总尺寸
    total_width = MARGIN_LEFT + LABEL_SIZE + grid_width + STATS_MARGIN + stats_total_width + MARGIN_RIGHT
    total_height = MARGIN_TOP + LABEL_SIZE + max(grid_height, stats_height) + MARGIN_BOTTOM

    # ---- Step 3: 创建画布 ----
    img = Image.new("RGB", (total_width, total_height), COLOR_BG)
    draw = ImageDraw.Draw(img)

    # 字体
    font_title = get_font(24)
    font_label = get_font(12)
    font_cell = get_font(10)
    font_stats = get_font(12)
    font_stats_header = get_font(13)

    # ---- Step 4: 画标题 ----
    title_y = 15
    if title:
        draw.text((MARGIN_LEFT, title_y), title, fill=COLOR_TITLE, font=font_title)
    else:
        draw.text((MARGIN_LEFT, title_y), "Bead Pattern Sheet", fill=COLOR_TITLE, font=font_title)

    # 副标题：网格大小 + 总豆数
    subtitle = f"Grid: {grid_size}x{grid_size}  Total: {grid_size * grid_size} beads  Colors: {len(sorted_colors)}"
    draw.text((MARGIN_LEFT, title_y + 28), subtitle, fill=COLOR_LABEL, font=font_label)

    # ---- Step 5: 画列号 ----
    col_start_x = MARGIN_LEFT + LABEL_SIZE
    col_start_y = MARGIN_TOP + LABEL_SIZE - 20  # 列号在网格上方

    for x in range(grid_size):
        cx = col_start_x + x * CELL_SIZE + CELL_SIZE // 2
        # 每 5 列加粗显示
        label = str(x)
        color = COLOR_GRID_LINE_BOLD if x % 5 == 0 else COLOR_LABEL
        # 居中文字
        bbox = draw.textbbox((0, 0), label, font=font_label)
        text_w = bbox[2] - bbox[0]
        draw.text((cx - text_w // 2, col_start_y), label, fill=color, font=font_label)

    # ---- Step 6: 画行号 ----
    row_start_x = MARGIN_LEFT + 5  # 行号在网格左侧
    row_start_y = MARGIN_TOP + LABEL_SIZE

    for y in range(grid_size):
        cy = row_start_y + y * CELL_SIZE + CELL_SIZE // 2
        label = str(y)
        color = COLOR_GRID_LINE_BOLD if y % 5 == 0 else COLOR_LABEL
        bbox = draw.textbbox((0, 0), label, font=font_label)
        text_h = bbox[3] - bbox[1]
        draw.text((row_start_x, cy - text_h // 2), label, fill=color, font=font_label)

    # ---- Step 7: 画每个格子 ----
    for y in range(grid_size):
        for x in range(grid_size):
            # 格子左上角坐标
            px = col_start_x + x * CELL_SIZE
            py = row_start_y + y * CELL_SIZE

            # 取色号和 RGB
            code = matrix[y][x]
            rgb = palette_dict.get(code, (128, 128, 128))

            # 填充背景色
            draw.rectangle(
                [px, py, px + CELL_SIZE, py + CELL_SIZE],
                fill=rgb
            )

            # 写色号文字（居中）
            text_color = get_text_color(rgb)
            bbox = draw.textbbox((0, 0), code, font=font_cell)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]
            tx = px + (CELL_SIZE - text_w) // 2
            ty = py + (CELL_SIZE - text_h) // 2
            draw.text((tx, ty), code, fill=text_color, font=font_cell)

            # 画网格线
            # 普通网格线（每个格子）
            draw.rectangle(
                [px, py, px + CELL_SIZE, py + CELL_SIZE],
                outline=COLOR_GRID_LINE,
                width=1
            )

            # 每 5 格画加粗线（在 x=5,10,15,20 处画竖线）
            if x > 0 and x % 5 == 0:
                draw.line(
                    [(px, py), (px, py + CELL_SIZE)],
                    fill=COLOR_GRID_LINE_BOLD, width=2
                )
            # 在 y=5,10,15,20 处画横线
            if y > 0 and y % 5 == 0:
                draw.line(
                    [(px, py), (px + CELL_SIZE, py)],
                    fill=COLOR_GRID_LINE_BOLD, width=2
                )

    # 画外边框
    draw.rectangle(
        [col_start_x, row_start_y,
         col_start_x + grid_width, row_start_y + grid_height],
        outline=COLOR_GRID_LINE_BOLD, width=2
    )

    # ---- Step 8: 画统计表 ----
    stats_x = col_start_x + grid_width + STATS_MARGIN
    stats_y = MARGIN_TOP + LABEL_SIZE

    # 统计表标题
    draw.text((stats_x, stats_y - 20), "Color Statistics", fill=COLOR_TITLE, font=font_stats_header)

    # 表头
    header_y = stats_y
    col1_x = stats_x                       # 色号列
    col2_x = stats_x + STATS_COL_WIDTH     # 数量列
    col3_x = stats_x + STATS_COL_WIDTH + STATS_COUNT_WIDTH  # 色块列

    # 画表头背景
    draw.rectangle(
        [stats_x, header_y, stats_x + stats_total_width, header_y + STATS_HEADER_HEIGHT],
        fill=(240, 240, 240), outline=COLOR_STATS_BORDER, width=1
    )

    draw.text((col1_x + 5, header_y + 8), "Code", fill=COLOR_LABEL, font=font_label)
    draw.text((col2_x + 5, header_y + 8), "Count", fill=COLOR_LABEL, font=font_label)
    draw.text((col3_x + 5, header_y + 8), "Color", fill=COLOR_LABEL, font=font_label)

    # 表头分隔线
    draw.line(
        [(stats_x, header_y + STATS_HEADER_HEIGHT),
         (stats_x + stats_total_width, header_y + STATS_HEADER_HEIGHT)],
        fill=COLOR_STATS_BORDER, width=1
    )

    # 每行数据
    row_y = header_y + STATS_HEADER_HEIGHT
    for code, count in sorted_colors:
        rgb = palette_dict.get(code, (128, 128, 128))

        # 画色块
        draw.rectangle(
            [col3_x + 5, row_y + 3, col3_x + STATS_COLOR_WIDTH - 5, row_y + STATS_ROW_HEIGHT - 3],
            fill=rgb, outline=COLOR_STATS_BORDER, width=1
        )

        # 写色号
        text_color = get_text_color(rgb)
        draw.text((col1_x + 10, row_y + 6), code, fill=COLOR_LABEL, font=font_stats)

        # 写数量
        count_text = str(count)
        bbox = draw.textbbox((0, 0), count_text, font=font_stats)
        text_w = bbox[2] - bbox[0]
        draw.text((col2_x + (STATS_COUNT_WIDTH - text_w) // 2, row_y + 6),
                  count_text, fill=COLOR_LABEL, font=font_stats)

        # 行分隔线
        draw.line(
            [(stats_x, row_y + STATS_ROW_HEIGHT),
             (stats_x + stats_total_width, row_y + STATS_ROW_HEIGHT)],
            fill=COLOR_STATS_BORDER, width=1
        )

        row_y += STATS_ROW_HEIGHT

    # 统计表外边框
    draw.rectangle(
        [stats_x, header_y, stats_x + stats_total_width, row_y],
        outline=COLOR_GRID_LINE_BOLD, width=1
    )

    # 合计行
    draw.text((col1_x + 10, row_y + 6), "Total", fill=COLOR_GRID_LINE_BOLD, font=font_stats)
    total_text = str(grid_size * grid_size)
    bbox = draw.textbbox((0, 0), total_text, font=font_stats)
    text_w = bbox[2] - bbox[0]
    draw.text((col2_x + (STATS_COUNT_WIDTH - text_w) // 2, row_y + 6),
              total_text, fill=COLOR_GRID_LINE_BOLD, font=font_stats)
    draw.line(
        [(stats_x, row_y), (stats_x + stats_total_width, row_y)],
        fill=COLOR_GRID_LINE_BOLD, width=1
    )
    draw.rectangle(
        [stats_x, row_y, stats_x + stats_total_width, row_y + STATS_ROW_HEIGHT],
        outline=COLOR_GRID_LINE_BOLD, width=1
    )

    return img


# ========================================
# 主流程
# ========================================

def main():
    # ---- 检查命令行参数 ----
    if len(sys.argv) < 2:
        print("使用方法：python prototype/v09_pattern_sheet.py <输入JSON路径>")
        print("例如：    python prototype/v09_pattern_sheet.py prototype/output/color_matrix_delta_e_denoised.json")
        print("          python prototype/v09_pattern_sheet.py prototype/output/color_matrix_kmeans_16_denoised.json")
        sys.exit(1)

    input_path = sys.argv[1]

    # ---- 读取输入矩阵 ----
    if not os.path.exists(input_path):
        print(f"错误：找不到文件 {input_path}")
        sys.exit(1)

    with open(input_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    matrix = data["cells"]
    grid_size = data["gridSize"]
    method = data.get("method", "unknown")

    # ---- 加载色卡 ----
    palette_path = os.path.join(
        os.path.dirname(__file__), "..", "app", "data", "palettes", "mard.json"
    )
    with open(palette_path, "r", encoding="utf-8") as f:
        palette_data = json.load(f)

    palette_dict = {}
    for color in palette_data["colors"]:
        palette_dict[color["code"]] = tuple(color["rgb"])

    # ---- 生成标题 ----
    base_name = os.path.basename(input_path)
    title = f"Bead Pattern - {method}"

    # ---- 绘制图纸 ----
    print("=" * 50)
    print("V0.9 拼豆图纸生成")
    print("=" * 50)
    print(f"输入文件: {base_name}")
    print(f"方法: {method}")
    print(f"矩阵尺寸: {grid_size}x{grid_size}")

    # 统计颜色
    color_counter = Counter()
    for row in matrix:
        for code in row:
            color_counter[code] += 1
    print(f"颜色种类: {len(color_counter)} 种")
    print(f"总豆数: {grid_size * grid_size}")

    print(f"\n正在绘制图纸...")

    img = draw_pattern_sheet(matrix, palette_dict, grid_size, title)

    print(f"图纸尺寸: {img.size[0]} x {img.size[1]} px")

    # ---- 保存 ----
    output_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(output_dir, exist_ok=True)

    name_without_ext = os.path.splitext(base_name)[0]
    output_path = os.path.join(output_dir, f"pattern_sheet_{name_without_ext}.png")

    img.save(output_path, "PNG")
    print(f"\n图纸已保存: {output_path}")

    # ---- 打印统计表 ----
    print(f"\n颜色统计表:")
    print(f"  {'色号':>6}  {'数量':>6}  {'占比':>6}")
    print(f"  {'-' * 24}")
    for code, count in color_counter.most_common():
        pct = count * 100 // (grid_size * grid_size)
        rgb = palette_dict.get(code, (0, 0, 0))
        print(f"  {code:>6}  {count:>6}  {pct:>5}%")


if __name__ == "__main__":
    main()
