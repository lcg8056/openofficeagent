# 文档静态资源

本目录存放文档站引用的截图与动图：

- `screenshots/` — 静态截图（`installer.png`、`setup-wizard.png`、`community.png`、`admin.png`）
- `demos/` — 功能演示动图（`agent-task.gif`、`rag-demo.gif`、`tools-demo.gif`、`market-demo.gif`、`memory-demo.gif`）

## 如何添加真实截图

发布前用以下方式截图后放入对应目录即可（文件名与 `docs/*.md` 中引用一致）：

1. **安装向导**：运行 Inno Setup 产物 `OpenOfficeAgent-Setup-x.x.x.exe`，依次截图各向导页 → `screenshots/installer.png`
2. **首次启动向导**：全新环境运行 `python main.py`，截取环境检测页 → `screenshots/setup-wizard.png`
3. **内嵌社区**：`python -m community.server` 后打开 `http://127.0.0.1:8767` 截图 → `screenshots/community.png`
4. **管理后台**：`python -m admin.server` 后打开 `http://127.0.0.1:8766/admin/` 截图 → `screenshots/admin.png`
5. **功能动图**：用 [ScreenToGif](https://github.com/NickeManarin/ScreenToGif)（开源）录制 → 输出 GIF 到 `demos/`

> 截图会展示在文档站首页/快速开始/功能演示页面，是仓库 README 与 Release Notes 的素材来源。
