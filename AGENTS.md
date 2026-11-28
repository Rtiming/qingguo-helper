# 学习强国自动化代理入口

## 仓库与协作

- `origin`是本项目自己的仓库；`upstream`是第三方上游`TechXueXi/TechXueXi`，只用于选择性接收更新，不直接推送。
- 发布主线为`main`。新任务从最新`origin/main`建立`codex/<任务>`分支，各设备使用独立克隆，通过`fetch`、`pull --ff-only`和`push`交接；不在同一分支并行编辑，不强推。
- 代码工作树不进Syncthing。活动目录仅保存项目入口，账号Cookie、`state/`、`.venv/`、日志及运行产物留在各设备，不进Git。
- 部署检出放在服务器上的独立目录，和开发克隆分开；运行数据只留在部署机。

## 修改与验证

- 先读`docs/operations.md`了解运行状态；上游更新用`tools/upstream_sync.py`检查和选择性接收，不把上游变更直接合入主线。
- 新任务执行器注册到`learning_tasks.py`，学习预检归`control_service.py`，会话续期归`session_manager.py`。前端布局只改HTML/CSS，按钮动作通过`data-action`接入`console/actions.js`，不把界面改动扩散到自动化脚本。
- Python回归运行`python -X utf8 -m unittest discover -s tests -v`；Windows使用`.venv\Scripts\python.exe`。Compose修改后运行`docker compose -f deploy/rtime/compose.yaml config --quiet`。
- 部署按`deploy/rtime/README.md`执行。源码推送、容器重建、真实扫码、平台接口和计分验收分别报告，未实测不得写成已完成。
