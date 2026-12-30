# Garmin Connect MCP

一个基于 [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) 的佳明手表数据服务。AI 助手（如 Kiro、Claude Desktop 等 MCP 客户端）可以通过它：

- 读取 Garmin Connect 中的手表数据：活动、睡眠、HRV、Body Battery、压力、静息心率、训练状态、VO2max、比赛预测、乳酸阈值等；
- 分析比赛和训练数据，制定训练计划（例如全程马拉松备赛）；
- 创建结构化跑步训练课程（热身 / 间歇 / 恢复 / 冷身，支持配速或心率目标），保存到训练课程库或排入日历，同步到手表。

底层使用非官方的 [`garminconnect`](https://github.com/cyberjunky/python-garminconnect) 库，以个人账号登录。支持国际区（garmin.com）和中国区（garmin.cn）账号。

> 注意：这是非官方接口，佳明可能随时调整，频繁登录可能被限流。仅供个人使用。

## 接口列表

### 读取数据

| 工具 | 说明 | 参数 |
|---|---|---|
| `get_profile_and_devices` | 用户姓名、单位制、设备列表 | 无 |
| `get_daily_summary` | 每日汇总：步数、心率、卡路里、压力、Body Battery、强度分钟 | `day` |
| `get_sleep` | 睡眠阶段、得分、时长（已去掉逐分钟序列） | `day` |
| `get_hrv` | 夜间 HRV | `day` |
| `get_body_battery` | Body Battery | `start`, `end` |
| `get_stress` | 压力数据 | `day` |
| `get_resting_heart_rate` | 静息心率 | `day` |
| `get_training_readiness` | 训练准备度 | `day` |
| `get_training_status` | 训练状态、训练负荷、急慢性负荷比、VO2max | `day` |
| `get_fitness_metrics` | VO2max、比赛预测（5K/10K/半马/全马）、耐力评分、乳酸阈值 | `day` |
| `list_activities` | 日期范围内的活动列表（精简字段） | `start`, `end`, `activity_type` |
| `get_activity_detail` | 单次活动详情：汇总、每公里分段、心率区间时间 | `activity_id` |
| `get_training_snapshot` | 制定计划用的综合快照：近 N 天跑步、每周跑量、恢复与体能指标 | `days`（默认 28） |
| `garmin_get` | 通用只读接口，可调用 `garminconnect` 中任意 `get_*` 方法（如 `get_spo2_data`、`get_weigh_ins`、`get_body_composition`） | `method`, `args_json` |

日期格式均为 `YYYY-MM-DD`，留空默认今天。距离单位为米，时长单位为秒，速度单位为 m/s。

### 训练课程

| 工具 | 说明 |
|---|---|
| `create_running_workout` | 创建跑步训练课程；可选 `schedule_date` 同时排入日历 |
| `schedule_workout` | 把已有课程排入某天的日历 |
| `list_workouts` | 列出训练课程库 |
| `get_workout` | 查看课程完整定义 |
| `list_scheduled_workouts` | 查看某月日历中已排期的课程 |
| `delete_workout` | 删除课程（不可恢复） |

`create_running_workout` 的 `steps_json` 示例（热身 3 km + 6×1 km @4:15–4:25 + 400 m 慢跑恢复）：

```json
[
  {"type": "warmup", "km": 3},
  {"repeat": 6, "steps": [
    {"type": "run", "km": 1, "pace_fast": "4:15", "pace_slow": "4:25"},
    {"type": "recovery", "km": 0.4}
  ]}
]
```

步骤字段：

- `type`：`warmup` / `run` / `recovery` / `rest` / `cooldown`
- 结束条件：`km`（距离）或 `minutes`（时间），都不写则按 Lap 键结束
- 目标（可选，二选一）：`pace_fast` + `pace_slow`（分:秒/公里），或 `hr_min` + `hr_max`（bpm）
- `note`：步骤备注
- 重复组：`{"repeat": N, "steps": [...]}`

## 初始配置

### 1. 环境要求

- Python 3.10+
- Windows / macOS / Linux

### 2. 安装依赖

```powershell
git clone https://gitlab.rosetta.ericssondevops.com/bo.a.tang/garming_mcp.git
cd garming_mcp
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

macOS / Linux 下把 `.venv\Scripts\python.exe` 换成 `.venv/bin/python`。

### 3. 配置账号

复制 `.env.example` 为 `.env`，填入 Garmin 账号：

```ini
GARMIN_EMAIL=your_email@example.com
GARMIN_PASSWORD=your_password
GARMIN_IS_CN=true      # 中国区 garmin.cn 账号填 true，国际区填 false
```

可选：`GARMIN_TOKEN_DIR` 指定令牌缓存目录，默认为项目下的 `.garmin_tokens`。

`.env` 和 `.garmin_tokens` 已在 `.gitignore` 中排除，不要提交到仓库。

### 4. 首次登录

```powershell
.venv\Scripts\python.exe login.py
```

如果账号开启了二步验证，按提示输入验证码。成功后输出姓名，令牌保存到 `.garmin_tokens`，之后 MCP 服务直接使用缓存的令牌，无需重复登录。令牌失效时重新运行一次即可。

### 5. 配置 MCP 客户端

本服务使用 stdio 传输，由客户端自动启动，不需要单独运行。

**Kiro**：编辑 `.kiro/settings/mcp.json`（仅在本项目中可用）或 `~/.kiro/settings/mcp.json`（全局可用）：

```json
{
  "mcpServers": {
    "garmin": {
      "command": "C:\\path\\to\\garming_mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\garming_mcp\\server.py"],
      "disabled": false
    }
  }
}
```

把路径改成你本机的绝对路径。仓库中的 `.kiro/settings/mcp.json` 是作者本机的路径，仅作参考。其他 MCP 客户端（如 Claude Desktop）的配置格式相同。

重启客户端后即可使用，例如：

- “分析一下我 11 月 22 日的全马比赛数据”
- “看看我最近 4 周的训练量和恢复情况”
- “帮我创建一个 6×1 km 间歇课程”

## 常见问题

**中国区登录报 `JWT_WEB cookie not set after ticket consumption`**

`garminconnect` 0.3.2 把令牌交换地址写死为 `diauth.garmin.com`，中国区的登录凭证会被拒绝（`invalid service ticket provided`）。`garmin_auth.py` 在 `GARMIN_IS_CN=true` 时会自动改为 `diauth.garmin.cn`，请确保通过 `login.py` / `server.py` 登录，而不是直接调用库。

**服务提示需要 MFA 验证码**

MCP 服务无法交互输入验证码。请在终端运行 `login.py` 完成登录后再使用。

**返回结果被截断**

单次返回超过 60000 字符会被截断，请缩小日期范围或改用更具体的工具。

## 项目结构

```
├── server.py          # MCP 服务，定义全部工具
├── garmin_auth.py     # 登录与中国区修复，login.py / server.py 共用
├── login.py           # 首次交互式登录，缓存令牌
├── requirements.txt
├── .env.example       # 账号配置模板
└── .kiro/settings/mcp.json  # Kiro MCP 配置示例
```
