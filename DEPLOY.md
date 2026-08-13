# BeadCraft 免费上线部署指南

## 方案一：Hugging Face Spaces（推荐）

> 完全免费 | 不休眠 | 16GB 内存 | 不要信用卡 | 永久 URL

### 步骤

1. **注册账号**：访问 https://huggingface.co/join

2. **创建 Space**：
   - 访问 https://huggingface.co/new-space
   - Space name: `beadcraft`
   - SDK: **Docker**
   - License: MIT
   - 点击 **Create Space**

3. **获取令牌**：
   - 访问 https://huggingface.co/settings/tokens
   - 点击 **New token**
   - Name: `deploy`，Type: **Write**
   - 复制令牌保存

4. **推送代码**（在 `beadcraft/backend/` 目录下执行）：
   ```powershell
   cd c:\Users\57576\Desktop\BeadCraft\beadcraft\backend

   # 初始化 git
   git init
   git add .
   git commit -m "BeadCraft deploy"

   # 推送到 Hugging Face（替换 YOUR_USERNAME）
   git remote add space https://huggingface.co/spaces/YOUR_USERNAME/beadcraft
   git push space main
   # 输入用户名和上一步获取的令牌
   ```

5. **访问**：构建完成后（约 3~5 分钟），浏览器打开：
   ```
   https://YOUR_USERNAME-beadcraft.hf.space
   ```

### 注意事项
- 首次构建需下载 Python 镜像 + 安装依赖，约 3~5 分钟
- 之后每次 push 代码会自动重新构建
- 免费 CPU 实例，处理单张图片约 2~5 秒
- Space 如果 48 小时无访问会自动休眠，再次访问时自动唤醒（约 30 秒）

---

## 方案二：ngrok 临时隧道（最快，5 分钟搞定）

> 免费 | 无需部署 | 本机必须开着 | URL 每次变化

### 步骤

1. **下载 ngrok**：访问 https://ngrok.com/download ，下载 Windows 版

2. **启动本地服务器**：
   ```powershell
   cd c:\Users\57576\Desktop\BeadCraft\beadcraft\backend
   .\venv\Scripts\python.exe web\app.py
   ```

3. **开隧道**（新开一个终端）：
   ```powershell
   .\ngrok.exe http 8000
   ```

4. **分享 URL**：ngrok 会显示类似 `https://abc123.ngrok.io`，发给朋友即可

---

## 方案三：Render（GitHub 自动部署）

> 免费额度 | 15分钟无访问后休眠 | 512MB 内存

### 步骤

1. 推送代码到 GitHub

2. 访问 https://render.com ，注册账号

3. **New +** → **Web Service** → 连接 GitHub 仓库

4. 配置：
   - Runtime: **Docker**
   - 或者手动配置：
     - Build Command: `pip install -r requirements.txt`
     - Start Command: `python web/app.py`
   - 环境变量：`PORT=10000`

5. 部署完成后访问 Render 分配的 URL

### 注意
- 免费版 15 分钟无访问会休眠，再次访问需等待 30 秒冷启动
- 512MB 内存对于大图片可能偏紧
- 每月 750 小时免费额度

---

## 部署文件清单

以下文件已在 `beadcraft/backend/` 目录中准备好：

| 文件 | 用途 |
|------|------|
| `Dockerfile` | Docker 容器构建配置 |
| `.dockerignore` | 排除 venv/cache 等不需要的文件 |
| `requirements.txt` | Python 依赖列表（含 Web 依赖） |
| `README.md` | HF Spaces 元数据 + 项目说明 |
| `web/app.py` | 已支持环境变量端口（PORT/HOST） |

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `PORT` | 8000 | 服务端口（HF Spaces 需要 7860，Render 默认 10000） |
| `HOST` | 0.0.0.0 | 绑定地址（云端必须 0.0.0.0） |
