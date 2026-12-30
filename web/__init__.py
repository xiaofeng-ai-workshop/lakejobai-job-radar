"""web/ — FastAPI 调用面（架构重组 P5）。

启动：python -m web.main
包含：
- main.py：FastAPI 工厂 + 生命周期 + 静态
- deps.py：全局状态、浏览器单例、playwright executor、helper
- routers/：按域拆分的 APIRouter（jobs / apply / analyze / chat / settings / system）
- static/dashboard.html：前端单页
"""

__version__ = "0.1.0"
