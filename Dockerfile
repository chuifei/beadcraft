# ========================================
# BeadCraft Docker 部署文件
# 适用于 Hugging Face Spaces / Render / Koyeb 等
# ========================================

FROM python:3.11-slim

# 系统依赖：libgomp1 是 scikit-learn 的底层依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先装依赖（利用 Docker 缓存）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制项目文件
COPY beadcraft.py .
COPY web/ web/
COPY prototype/ prototype/
COPY app/ app/

# Hugging Face Spaces 要求端口 7860
ENV PORT=7860
ENV HOST=0.0.0.0

EXPOSE 7860

# 启动命令
CMD ["python", "web/app.py"]
