# 超级玛丽 · 像素冒险

使用 **Python + pygame-ce** 制作的横版平台游戏。三座世界、原创代码绘制的像素画面，以及可以随时保存的冒险。

![游戏标题画面](docs/images/title.png)

## 启动

建议使用 Python 3.10 或更新版本。Windows 在项目目录运行：

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

macOS / Linux：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

无需下载图片、音频或网盘资源。画面由 pygame 绘制，音效由程序合成；没有音频设备时仍可运行。中文字体优先使用系统微软雅黑 / 黑体，Linux 可安装 Noto Sans CJK 或文泉驿字体。

## 操作

| 按键 | 功能 |
| --- | --- |
| ← → / A D | 左右移动 |
| 空格 / W / ↑ | 跳跃，空中再次按下可二段跳 |
| Shift | 按住奔跑 |
| P / Esc | 暂停、继续；说明页返回 |
| F5 | 保存当前进度 |
| F9 | 读取存档，先暂停再继续 |
| F12 | 将当前窗口保存为 PNG |
| M | 开关音效 |
| Enter | 开始游戏、继续或前往下一关 |

菜单同时支持鼠标。窗口失去焦点时自动暂停。关闭窗口退出。

存档位于 `saves/slot1.json`，截图位于 `screenshots/`。均以项目目录为基准，与启动时的工作目录无关；这些个人数据不会提交到 Git。返回标题页不自动存档，请先按 F5 保存。

## 游戏内容

- **三个关卡**：青草原野、落日山丘、星光城堡，逐步增加坑隙与敌人。
- **存档与读档**：保存关卡、角色位置与速度、生命、金币、得分、计时、敌人、道具和检查点；支持空中存档及通关界面存档。
- **截图存档**：F12 保存当前窗口，文件名含时间和微秒，避免重复覆盖。
- **二段跳与奔跑**：空中再跳一次；离地宽限和跳跃输入缓冲改善手感。
- **检查点**：经过小旗后激活，失误会从检查点重生；关卡结束的大旗触发通关。
- **护盾道具**：拾取青色护盾后，12 秒内接触敌人可消灭它；护盾不会防止掉坑或超时。
- **金币和生命**：普通金币及问号砖块各加 100 分；每累计 30 枚金币奖励 1 条生命，生命上限 9。
- **踩踏敌人**：从上方踩中可消灭敌人并反弹，奖励 200 分；护盾击败敌人也奖励 200 分。
- **通关奖励**：剩余整秒 × 10 + 1000 分；初始 3 条生命，耗尽后可重新开始。

![第一关游戏画面](docs/images/gameplay.png)

## 项目结构

```text
main.py                启动入口与无窗口参数
mario/
  config.py            窗口、路径和物理步长
  levels.py            三关地图数据与碰撞体生成
  entities.py          Player / Enemy 运动与碰撞
  world.py             游戏规则、道具、计分和关卡推进
  storage.py           JSON 校验、读档和原子保存
  art.py               像素素材、场景、HUD 和菜单
  audio.py             合成音效和无设备降级
  app.py               窗口、输入和固定步长循环
tests/test_game.py     物理、关卡、存档与界面集成测试
docs/design.md         设计说明、算法流程与调试记录
```

## 验证

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe main.py --headless --frames 60 --screenshot tmp/smoke.png
```

测试使用 SDL 无窗口及无音频设备模式，不会弹出窗口；覆盖三关可达性、碰撞、二段跳、踩踏、护盾、计分、死亡、通关、存档往返与损坏文件、暂停及 PNG 截图。实际声音设备和真人操作手感仍需在桌面启动后体验。

## 与课程材料的关系

本项目以附件 1 的 Python、多文件、面向对象、存读档、截图及至少两项扩展功能为设计目标。仓库最初仅有 README，因此当前代码为独立实现，**未导入附件网盘中的参考源码**；若教师要求必须沿用指定参考工程，需要获得参考源码后再对照适配。未执行材料中的邮件发送、报告提交或组队操作。

`docs/design.md` 是基于实际实现的设计说明，并非已填写成员信息的最终实验报告。正式报告中的姓名、学号、分工、体会及封面请由成员按实际情况填写。
