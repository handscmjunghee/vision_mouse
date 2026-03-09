# Hand Gesture Mouse Control — 技术文档

## 项目概述

通过摄像头实时追踪手部，用手势控制电脑鼠标。完全本地运行，不需要网络和 GPU。

---

## 技术栈

| 技术 | 版本 | 用途 |
|------|------|------|
| Python | 3.12.13 (pyenv) | 运行环境 |
| MediaPipe | 0.10.32 | 手部 21 点 landmark 检测 |
| OpenCV | 4.13.0 | 摄像头读取 + 图像处理 + 预览窗口 |
| PyAutoGUI | 0.9.54 | 鼠标移动、点击、拖拽控制 |
| NumPy | 2.4.3 | 数组/矩阵运算 (MediaPipe 依赖) |
| pyobjc-framework-Quartz | 12.1 | macOS 底层事件注入 (CGEvent) |
| osascript (AppleScript) | 系统自带 | 缩放快捷键发送 (Cmd+/Cmd-) |

### MediaPipe Tasks API

项目使用 MediaPipe **新版 Tasks API** (非旧版 `mp.solutions`)：

```python
from mediapipe.tasks.python.vision import HandLandmarker, HandLandmarkerOptions, RunningMode
```

- 旧 API (`mp.solutions.hands`) 在 mediapipe ≥ 0.10.19 已移除
- 新 API 需要下载模型文件 `hand_landmarker.task`
- 运行模式：`RunningMode.VIDEO`（逐帧处理，需传递递增时间戳）

### 模型文件

| 文件 | 大小 | 来源 |
|------|------|------|
| `hand_landmarker.task` | 7.5 MB | [Google MediaPipe Models](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task) |

float16 精度，M1 Pro CPU 上实时运行无压力。

---

## 手部关键点 (Landmarks)

MediaPipe 每只手检测 21 个关键点：

```
        4 (THUMB_TIP)
       /
      3 (THUMB_IP)
     /
    2
   /                    8 (INDEX_TIP)     12 (MIDDLE_TIP)   16 (RING_TIP)    20 (PINKY_TIP)
  1                     |                  |                  |                 |
  |                     7                 11                 15                19
  |                     |                  |                  |                 |
  0 (WRIST) --- 5 --- 6 (INDEX_PIP) --- 9 --- 10 (MIDDLE_PIP) --- 13 --- 14 --- 17 --- 18
```

项目使用的关键点索引：

| 常量 | 索引 | 用途 |
|------|------|------|
| `THUMB_TIP` | 4 | 拇指尖 → 捏合检测 |
| `INDEX_TIP` | 8 | 食指尖 → 鼠标位置 + 捏合检测 |
| `INDEX_PIP` | 6 | 食指第二关节 → 握拳检测 |
| `MIDDLE_TIP` | 12 | 中指尖 → 握拳检测 |
| `MIDDLE_PIP` | 10 | 中指第二关节 → 握拳检测 |
| `RING_TIP/PIP` | 16/14 | 无名指 → 握拳检测 |
| `PINKY_TIP/PIP` | 20/18 | 小指 → 握拳检测 |

---

## 手势识别逻辑

### 1. 鼠标移动 — 食指追踪

```
食指尖 (INDEX_TIP) 归一化坐标 → 活动区域映射 → 平滑滤波 → 屏幕坐标
```

- **活动区域映射**：摄像头画面中心区域对应全屏幕，边缘忽略
- **移动平均滤波**：最近 N 帧取平均，消除抖动
- **死区 (Deadzone)**：位移 < N 像素时不更新，防止静止时微抖

### 2. 左键点击/拖拽 — 拇指+食指捏合

```python
pinch_dist = distance(THUMB_TIP, INDEX_TIP)
is_pinching = pinch_dist < PINCH_THRESH  # 默认 0.045
```

- 捏合瞬间 → `mouseDown()` (按下左键)
- 捏合持续 + 手移动 → 拖拽
- 松开 → `mouseUp()` (释放)

### 3. 右键点击 — 握拳

```python
def is_fist(landmarks):
    # 四根手指 (食指/中指/无名指/小指) 指尖在 PIP 关节下方
    # + 拇指靠近手掌 (thumb_tip 到 index_pip 距离 < 0.10)
```

- 握拳触发一次右键，松开后才能再次触发
- Cooldown: 0.8 秒防连击

### 4. 缩放 — 双手捏合

```
两手都检测到 → 两手都在捏合 → 计算两手食指尖距离变化
距离增大 → Cmd+= (zoom in)
距离减小 → Cmd+- (zoom out)
```

- 通过 `osascript` (AppleScript) 发送按键，不受窗口焦点影响
- Cooldown: 0.2 秒防过快

---

## 环境搭建

### 前置要求

- macOS (Apple Silicon 或 Intel)
- Homebrew
- 摄像头 (FaceTime HD Camera 等)

### 安装步骤

```bash
# 1. 安装 pyenv
brew install pyenv

# 2. 安装 Python 3.12
pyenv install 3.12.13

# 3. 创建虚拟环境
cd /Users/i/vision
~/.pyenv/versions/3.12.13/bin/python3 -m venv venv

# 4. 激活虚拟环境
source venv/bin/activate

# 5. 安装依赖
pip install mediapipe opencv-python pyautogui

# 6. 下载模型
curl -sL -o hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
```

### macOS 权限

首次运行需要授权：

| 权限 | 位置 | 说明 |
|------|------|------|
| 摄像头 | 系统设置 → 隐私与安全性 → 摄像头 | 允许 Terminal/iTerm 访问 |
| 辅助功能 | 系统设置 → 隐私与安全性 → 辅助功能 | PyAutoGUI 控制鼠标必需 |

---

## 运行命令

### 基础运行

```bash
cd /Users/i/vision
./run.sh
```

### 命令行参数

| 参数 | 值 | 默认 | 说明 |
|------|-----|------|------|
| `--sensitivity` | `low` / `medium` / `high` | `medium` | 灵敏度预设 |
| `--headless` | (flag) | 关 | 无摄像头预览窗口，焦点不被抢 |
| `--smooth` | 整数 | 按预设 | 平滑帧数 (越大越稳) |
| `--deadzone` | 整数 | 按预设 | 死区像素 (越大越不抖) |
| `--zone` | 0.0 - 0.4 | 按预设 | 活动区域边距 (越大越灵敏) |
| `--pinch` | 浮点数 | 0.045 | 捏合判定阈值 |

### 灵敏度预设对照

| 预设 | 平滑帧数 | 死区 | 活动区域 | 手感 |
|------|----------|------|----------|------|
| `low` | 12 | 12px | 80% | 稳定，适合初次使用 |
| `medium` | 8 | 6px | 60% | 平衡 |
| `high` | 5 | 3px | 40% | 灵敏，需要稳定的手 |

### 使用示例

```bash
# 稳定模式 (推荐入门)
./run.sh --sensitivity low

# 无窗口模式 (zoom 正常工作)
./run.sh --headless --sensitivity low

# 自定义参数
./run.sh --smooth 10 --deadzone 8 --zone 0.15

# 调整捏合灵敏度 (越大越容易触发)
./run.sh --pinch 0.06
```

### 退出方式

| 模式 | 退出方式 |
|------|----------|
| 预览模式 (默认) | 在摄像头窗口按 `q` |
| 无窗口模式 (`--headless`) | `Ctrl + C` |
| 紧急退出 | 鼠标移到屏幕角落 (PyAutoGUI failsafe) |

---

## 项目文件结构

```
/Users/i/vision/
├── hand_mouse.py          # 主程序
├── hand_landmarker.task   # MediaPipe 手部模型 (7.5MB)
├── run.sh                 # 启动脚本
├── README.md              # 本文档
└── venv/                  # Python 3.12 虚拟环境
    ├── bin/
    ├── lib/
    └── ...
```

---

## Python 依赖 (完整列表)

| 包 | 版本 | 说明 |
|----|------|------|
| mediapipe | 0.10.32 | 手部检测核心 |
| opencv-python | 4.13.0.92 | 摄像头 + 图像处理 |
| opencv-contrib-python | 4.13.0.92 | OpenCV 扩展模块 |
| PyAutoGUI | 0.9.54 | 鼠标/键盘控制 |
| numpy | 2.4.3 | 数值计算 |
| pillow | 12.1.1 | 图像处理 (PyAutoGUI 依赖) |
| matplotlib | 3.10.8 | 绘图 (MediaPipe 依赖) |
| pyobjc-core | 12.1 | macOS Objective-C 桥接 |
| pyobjc-framework-Cocoa | 12.1 | macOS Cocoa 框架 |
| pyobjc-framework-Quartz | 12.1 | macOS Quartz/CGEvent |
| flatbuffers | 25.12.19 | 序列化 (MediaPipe 依赖) |
| absl-py | 2.4.0 | Google 工具库 (MediaPipe 依赖) |
| sounddevice | 0.5.5 | 音频 (MediaPipe 依赖) |

---

## 已知问题与限制

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| Zoom 在预览模式下不生效 | OpenCV 窗口抢焦点，按键发给了 OpenCV | 使用 `--headless` 模式 |
| Python 3.14 不兼容 | MediaPipe 最高支持 ~3.12 | 通过 pyenv 安装 Python 3.12 |
| 光线不好时检测不稳定 | 视觉模型依赖光线条件 | 改善环境光照 |
| 手太靠近/太远摄像头 | 超出模型最佳检测距离 | 保持 50-80cm 距离 |

---

## 核心算法参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `min_hand_detection_confidence` | 0.7 | 手部检测最低置信度 |
| `min_tracking_confidence` | 0.6 | 手部追踪最低置信度 |
| `PINCH_THRESH` | 0.045 | 捏合判定距离阈值 (归一化) |
| `RIGHT_CLICK_COOLDOWN` | 0.8s | 右键防连击间隔 |
| `ZOOM_COOLDOWN` | 0.2s | 缩放事件最小间隔 |
| `CAM_WIDTH × CAM_HEIGHT` | 640 × 480 | 摄像头分辨率 |
