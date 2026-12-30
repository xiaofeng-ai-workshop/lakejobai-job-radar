"""routers/ — 按域拆分的 FastAPI APIRouter（架构重组 §4.5 P5）。

每个 router 文件导出 `router = APIRouter(...)`，main.py 统一 include_router。
所有 `/api/*` 路径保持不变，终端用户无感知。
"""
