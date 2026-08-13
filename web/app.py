"""
BeadCraft Web - FastAPI 后端
=============================
把 V1.0 的 run_pipeline() 包装成 HTTP API，前端上传图片即可生成拼豆图纸。

启动：
    python web/app.py
    浏览器访问 http://127.0.0.1:8000

API：
    POST /api/process
        入参：image(文件) + method + kmeans + denoise + grid
        返回：JSON { pixelated, pattern_sheet, statistics, matrix }
"""

import os
import sys
import io
import json
import base64
import tempfile
import shutil

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# ========================================
# 路径设置：让 Python 找到 beadcraft.py
# ========================================
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)
# prototype 目录也要加（beadcraft.py 内部依赖）
PROTOTYPE_DIR = os.path.join(BACKEND_DIR, "prototype")
sys.path.insert(0, PROTOTYPE_DIR)

# 导入核心流水线
from beadcraft import run_pipeline

# ========================================
# FastAPI 应用
# ========================================
app = FastAPI(title="BeadCraft Web")

# CORS：部署到云端后允许跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def encode_image_base64(file_path):
    """读取图片文件并编码为 base64 字符串"""
    with open(file_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


@app.get("/", response_class=HTMLResponse)
async def index():
    """返回前端页面"""
    html_path = os.path.join(STATIC_DIR, "index.html")
    if not os.path.exists(html_path):
        raise HTTPException(status_code=404, detail="index.html not found")
    with open(html_path, "r", encoding="utf-8") as f:
        return f.read()


@app.post("/api/process")
async def process(
    image: UploadFile = File(...),
    method: str = Form("delta_e"),
    kmeans: int = Form(0),
    denoise: str = Form("true"),
    grid: int = Form(24),
):
    """
    上传图片 + 参数 → 运行流水线 → 返回结果

    返回 JSON：
        {
            "pixelated": "base64...",       # 24x24 像素化小图
            "pattern_sheet": "base64...",   # 正式拼豆图纸 PNG
            "statistics": { ... },          # 颜色统计
            "matrix": { ... }               # 色号矩阵
        }
    """
    # 参数校验
    if method not in ("rgb", "lab", "delta_e"):
        raise HTTPException(status_code=400, detail=f"不支持的匹配方法: {method}")
    if grid < 8 or grid > 64:
        raise HTTPException(status_code=400, detail="网格大小必须在 8~64 之间")

    denoise_bool = denoise.lower() in ("true", "1", "on", "yes")
    kmeans_k = kmeans if kmeans and kmeans > 0 else None

    # 用临时目录处理
    with tempfile.TemporaryDirectory() as tmpdir:
        # 保存上传的图片
        img_ext = os.path.splitext(image.filename or "input.jpg")[1] or ".jpg"
        img_path = os.path.join(tmpdir, f"input{img_ext}")
        with open(img_path, "wb") as f:
            shutil.copyfileobj(image.file, f)

        output_dir = os.path.join(tmpdir, "output")

        # 运行流水线
        try:
            run_pipeline(
                image_path=img_path,
                method=method,
                kmeans_k=kmeans_k,
                denoise=denoise_bool,
                grid_size=grid,
                output_dir=output_dir,
                preview_only=False,
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"处理失败: {str(e)}")

        # 收集结果
        results = {}

        # 像素化小图
        pixelated_path = os.path.join(output_dir, "pixelated.png")
        if os.path.exists(pixelated_path):
            results["pixelated"] = encode_image_base64(pixelated_path)

        # 拼豆图纸
        sheet_path = os.path.join(output_dir, "pattern_sheet.png")
        if os.path.exists(sheet_path):
            results["pattern_sheet"] = encode_image_base64(sheet_path)

        # 颜色统计 JSON
        stats_path = os.path.join(output_dir, "statistics.json")
        if os.path.exists(stats_path):
            with open(stats_path, "r", encoding="utf-8") as f:
                results["statistics"] = json.load(f)

        # 色号矩阵 JSON
        matrix_path = os.path.join(output_dir, "color_matrix.json")
        if os.path.exists(matrix_path):
            with open(matrix_path, "r", encoding="utf-8") as f:
                results["matrix"] = json.load(f)

        if not results:
            raise HTTPException(status_code=500, detail="处理完成但未生成任何输出文件")

        return JSONResponse(results)


@app.get("/api/health")
async def health():
    """健康检查"""
    return {"status": "ok", "service": "BeadCraft Web"}


# ========================================
# 启动入口
# ========================================
if __name__ == "__main__":
    # 支持环境变量指定端口（Hugging Face Spaces 需要 7860）
    port = int(os.environ.get("PORT", 8000))
    host = os.environ.get("HOST", "0.0.0.0")
    print("=" * 50)
    print("  BeadCraft Web Server")
    print(f"  http://{host}:{port}")
    print("=" * 50)
    uvicorn.run(app, host=host, port=port)
