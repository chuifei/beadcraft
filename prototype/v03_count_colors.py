"""
V0.3 - 颜色数量统计
=============================

这一步要解决的问题：
    把 V0.2 生成的 24x24 色号矩阵里的每种颜色数一遍，
    告诉用户每种色号需要多少颗豆子。

处理流程：
    1. 读取 V0.2 输出的 color_matrix.json
    2. 读取 mard.json（用于显示颜色的 hex 信息）
    3. 遍历矩阵，统计每种色号出现次数
    4. 按数量从多到少排序
    5. 打印统计表
    6. 验证总数 = 24 x 24 = 576
    7. 保存统计结果到 JSON

使用方法：
    python prototype/v03_count_colors.py
    python prototype/v03_count_colors.py prototype/output/color_matrix.json

预期输出：
    - 控制台打印颜色统计表（色号 | HEX | 数量）
    - 保存 statistics.json
    - 验证总数 = 576
"""

import sys
import os
import json
from collections import Counter

# ========================================
# 全局配置
# ========================================

GRID_SIZE = 24
EXPECTED_TOTAL = GRID_SIZE * GRID_SIZE  # 576

# 色卡文件路径
PALETTE_PATH = os.path.join(
    os.path.dirname(__file__),    # prototype/
    "..",                          # backend/
    "app", "data", "palettes",     # app/data/palettes/
    "mard.json"
)


# ========================================
# 数据加载
# ========================================

def load_matrix(matrix_path):
    """
    读取 V0.2 输出的色号矩阵 JSON

    输入：color_matrix.json 的路径
    输出：二维色号列表，例如 [["H2", "H2", ...], ...]

    内部做了什么：
        1. 打开 JSON 文件
        2. 解析 JSON
        3. 返回 cells 字段（就是色号矩阵）
    """
    with open(matrix_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    matrix = data["cells"]
    grid_size = data.get("gridSize", GRID_SIZE)
    print(f"已加载色号矩阵: {grid_size}x{grid_size}")
    return matrix


def load_palette_map(palette_path):
    """
    读取色卡，返回"色号 → 颜色信息"的字典

    输入：mard.json 的路径
    输出：字典，格式 {"A1": {"hex": "#FAF4C8", "rgb": [250, 244, 200]}, ...}

    内部做了什么：
        1. 读取 JSON
        2. 把列表转成字典，方便按色号查找

    为什么这样设计：
        V0.2 里色卡是列表格式（遍历用）。
        这里需要按色号查找 hex 值，所以转成字典更方便。
        字典查找是 O(1)，比遍历列表快。
    """
    with open(palette_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    palette_map = {}
    for color in data["colors"]:
        code = color["code"]
        palette_map[code] = {
            "hex": color["hex"],
            "rgb": color["rgb"]
        }

    return palette_map


# ========================================
# 统计逻辑
# ========================================

def count_colors(matrix):
    """
    统计色号矩阵中每种色号出现的次数

    输入：二维色号列表
    输出：Counter 对象，格式 {"H2": 380, "F6": 3, ...}

    内部做了什么：
        1. 把二维矩阵"拍平"成一维列表
           （就是把每一行接在一起，变成一个长列表）
        2. 用 Counter 统计每个元素出现次数

    为什么用 Counter：
        Counter 是 Python 内置模块 collections 提供的工具，
        专门用来计数。比手写循环统计更简洁、更不容易出错。

    举例：
        matrix = [["A1", "A1"], ["A1", "B3"]]
        flat    = ["A1", "A1", "A1", "B3"]
        counter = {"A1": 3, "B3": 1}
    """
    # 把二维列表拍平成一维
    flat_list = []
    for row in matrix:
        for code in row:
            flat_list.append(code)

    # 用 Counter 统计
    counter = Counter(flat_list)
    return counter


def sort_by_count(counter):
    """
    把统计结果按数量从多到少排序

    输入：Counter 对象
    输出：列表，格式 [(色号, 数量), ...]，按数量降序排列

    内部做了什么：
        Counter 的 most_common() 方法直接返回排序后的列表
    """
    return counter.most_common()


# ========================================
# 输出与验证
# ========================================

def print_statistics(sorted_counts, palette_map):
    """
    打印颜色统计表

    输入：
        sorted_counts - 排序后的 [(色号, 数量), ...] 列表
        palette_map   - 色号到颜色信息的字典

    输出：无（直接打印）

    内部做了什么：
        打印一个表格，每行显示：色号、HEX、数量
        最后打印总数
    """
    print()
    print("颜色统计表")
    print("=" * 45)
    print(f"{'色号':<8} {'HEX':<12} {'数量':>6}")
    print("-" * 45)

    total = 0
    for code, count in sorted_counts:
        hex_value = palette_map.get(code, {}).get("hex", "未知")
        print(f"{code:<8} {hex_value:<12} {count:>6}")
        total += count

    print("-" * 45)
    print(f"{'总计':<8} {'':<12} {total:>6}")
    print("=" * 45)

    return total


def verify_total(total, expected):
    """
    验证统计总数是否正确

    输入：
        total    - 实际统计总数
        expected - 期望总数（576）

    输出：布尔值，是否验证通过
    """
    print()
    if total == expected:
        print(f"[验证通过] 总数 {total} = {expected} (正确)")
        return True
    else:
        print(f"[验证失败] 总数 {total} != {expected} (应为 {expected})")
        return False


# ========================================
# 主流程
# ========================================

def main():
    """
    主函数：串联整个 V0.3 流程

    执行顺序：
        加载矩阵 → 加载色卡 → 统计 → 排序 → 打印 → 验证 → 保存
    """
    # ---- 确定输入文件路径 ----
    if len(sys.argv) >= 2:
        matrix_path = sys.argv[1]
    else:
        # 默认读取 V0.2 的输出
        matrix_path = os.path.join(
            os.path.dirname(__file__),
            "output", "color_matrix.json"
        )

    # ---- 创建输出目录 ----
    output_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(output_dir, exist_ok=True)

    # ---- Step 1: 加载色号矩阵 ----
    print("=" * 50)
    print("V0.3 颜色数量统计")
    print("=" * 50)

    if not os.path.exists(matrix_path):
        print(f"错误：找不到色号矩阵文件 {matrix_path}")
        print("请先运行 V0.2 生成色号矩阵")
        sys.exit(1)

    matrix = load_matrix(matrix_path)
    print(f"矩阵行数: {len(matrix)}")
    print(f"矩阵列数: {len(matrix[0])}")

    # ---- Step 2: 加载色卡（用于显示 hex 信息）----
    palette_map = load_palette_map(PALETTE_PATH)
    print(f"色卡颜色数量: {len(palette_map)}")

    # ---- Step 3: 统计每种颜色数量 ----
    counter = count_colors(matrix)
    print(f"使用的不同色号数量: {len(counter)}")

    # ---- Step 4: 按数量排序 ----
    sorted_counts = sort_by_count(counter)

    # ---- Step 5: 打印统计表 ----
    total = print_statistics(sorted_counts, palette_map)

    # ---- Step 6: 验证总数 ----
    verify_total(total, EXPECTED_TOTAL)

    # ---- Step 7: 保存统计结果到 JSON ----
    stats_path = os.path.join(output_dir, "statistics.json")

    # 构建保存的数据结构
    stats_data = {
        "gridSize": GRID_SIZE,
        "totalBeads": total,
        "colorCount": len(sorted_counts),
        "colors": [
            {
                "code": code,
                "hex": palette_map.get(code, {}).get("hex", "未知"),
                "count": count
            }
            for code, count in sorted_counts
        ]
    }

    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats_data, f, ensure_ascii=False, indent=2)

    print(f"\n统计结果已保存: {stats_path}")


if __name__ == "__main__":
    main()
