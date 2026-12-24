# Auto Scroll Screenshot (`MemoTool`)

轻量级 Windows 桌面自动滚动截屏工具，基于 Python (`tkinter` + `Pillow` + Win32 API) 编写，支持区域两点定位、多种滚动方式自动翻页截图、自动判底停止、可选合并 PDF 以及指定目录异步备份。

## 功能特性

- **静音无遮罩两点定位**：使用 `F8` 快速记录目标区域左上角与右下角坐标，并生成 `last_preview.png` 预览图便于核对边界。
- **多种滚动方式**：支持 `滚轮(SendInput)`、`PageDown键`、`方向键↓`、`滚轮(WM_MOUSEWHEEL)` 四种模式，内置「测试滚动1次」验证。
- **自动判底与防误操作**：截图后自动比对画面变化判底停止；运行期间检测前台窗口切换并自动中止；支持 `F9` 热键或鼠标移至主屏左上角急停。
- **单文件便携运行**：所有配置（`scroll_config.json`）、预览图、截图目录（`captures/`）和备份目录（`saved_exam_files/`）均保存在程序同级目录下。

## 直接下载使用

前往本仓库的 **Releases** 页面下载编译好的单文件可执行程序 `MemoTool.exe`（Windows 64 位），双击即可运行，无需安装 Python 环境。

> 若目标窗口以管理员权限运行，请右键 `MemoTool.exe` 选择「以管理员身份运行」。

## 从源码运行与打包

```powershell
# 1. 创建并激活虚拟环境
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. 安装依赖
pip install -r requirements.txt

# 3. 直接运行源码
python memo_tool.py

# 4. 打包为单文件 exe（可选）
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name MemoTool memo_tool.py
```
