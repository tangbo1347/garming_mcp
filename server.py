"""Garmin Connect (garmin.cn) MCP server.

Reads watch/health/activity data and creates running workouts on the Garmin calendar.
Credentials come from .env; tokens are cached in .garmin_tokens after `python login.py`.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import date, datetime, timedelta
from typing import Any

from garminconnect import Garmin
from mcp.server.fastmcp import FastMCP

from garmin_auth import make_client

# stdout is the MCP transport, so all logging goes to stderr.
logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

MAX_CHARS = 60000

mcp = FastMCP("garmin")
_client: Garmin | None = None


def _no_mfa() -> str:
    raise RuntimeError("需要 MFA 验证码。请先在终端运行 `python login.py` 完成登录并缓存令牌。")


def client() -> Garmin:
    global _client
    if _client is None:
        _client = make_client(prompt_mfa=_no_mfa)
    return _client


def out(data: Any) -> str:
    text = json.dumps(data, ensure_ascii=False, default=str)
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + f'... [已截断，原长度 {len(text)} 字符，请缩小日期范围]'
    return text


def safe(fn):
    """Run fn and return JSON text; errors are returned as JSON instead of raised."""
    try:
        return out(fn())
    except Exception as e:  # noqa: BLE001
        return out({"error": f"{type(e).__name__}: {e}"})


def today() -> str:
    return date.today().isoformat()


def _slim_activity(a: dict) -> dict:
    keys = [
        "activityId", "activityName", "startTimeLocal", "distance", "duration",
        "movingDuration", "averageSpeed", "averageHR", "maxHR", "calories",
        "elevationGain", "aerobicTrainingEffect", "anaerobicTrainingEffect",
        "activityTrainingLoad", "vO2MaxValue", "averageRunningCadenceInStepsPerMinute",
        "avgPower", "steps",
    ]
    r = {k: a.get(k) for k in keys if a.get(k) is not None}
    r["type"] = (a.get("activityType") or {}).get("typeKey")
    return r


# ---------------------------------------------------------------- read tools

@mcp.tool()
def get_profile_and_devices() -> str:
    """用户资料、手表设备列表和单位设置。"""
    def f():
        c = client()
        return {
            "full_name": c.get_full_name(),
            "unit_system": c.get_unit_system(),
            "devices": c.get_devices(),
        }
    return safe(f)


@mcp.tool()
def get_daily_summary(day: str = "") -> str:
    """某天的日常汇总：步数、心率、静息心率、卡路里、压力、Body Battery、强度分钟等。day 格式 YYYY-MM-DD，默认今天。"""
    return safe(lambda: client().get_stats(day or today()))


@mcp.tool()
def get_sleep(day: str = "") -> str:
    """某天的睡眠数据（阶段、得分、时长）。day 格式 YYYY-MM-DD，默认今天。"""
    def f():
        d = client().get_sleep_data(day or today())
        # 去掉体积大的逐分钟序列，保留汇总
        for k in ("sleepMovement", "sleepLevels", "wellnessEpochSPO2DataDTOList",
                  "wellnessEpochRespirationDataDTOList", "sleepHeartRate", "sleepStress",
                  "sleepBodyBattery", "hrvData"):
            d.pop(k, None)
        return d
    return safe(f)


@mcp.tool()
def get_hrv(day: str = "") -> str:
    """某天的 HRV（夜间心率变异性）数据。"""
    return safe(lambda: client().get_hrv_data(day or today()))


@mcp.tool()
def get_body_battery(start: str = "", end: str = "") -> str:
    """日期范围内的 Body Battery。start/end 格式 YYYY-MM-DD，默认今天。"""
    return safe(lambda: client().get_body_battery(start or today(), end or start or today()))


@mcp.tool()
def get_stress(day: str = "") -> str:
    """某天的压力数据。"""
    return safe(lambda: client().get_stress_data(day or today()))


@mcp.tool()
def get_resting_heart_rate(day: str = "") -> str:
    """某天的静息心率。"""
    return safe(lambda: client().get_rhr_day(day or today()))


@mcp.tool()
def get_training_readiness(day: str = "") -> str:
    """某天的训练准备度（Training Readiness）。"""
    return safe(lambda: client().get_training_readiness(day or today()))


@mcp.tool()
def get_training_status(day: str = "") -> str:
    """训练状态：训练负荷、负荷比、高效/维持/过量等。"""
    return safe(lambda: client().get_training_status(day or today()))


@mcp.tool()
def get_fitness_metrics(day: str = "") -> str:
    """体能指标：VO2max、比赛预测（5K/10K/半马/全马）、耐力评分、乳酸阈值。"""
    def f():
        c, d = client(), day or today()
        res: dict[str, Any] = {}
        for name, fn in (
            ("max_metrics", lambda: c.get_max_metrics(d)),
            ("race_predictions", lambda: c.get_race_predictions()),
            ("endurance_score", lambda: c.get_endurance_score(d)),
            ("lactate_threshold", lambda: c.get_lactate_threshold()),
        ):
            try:
                res[name] = fn()
            except Exception as e:  # noqa: BLE001
                res[name] = {"error": f"{type(e).__name__}: {e}"}
        return res
    return safe(f)


@mcp.tool()
def list_activities(start: str, end: str = "", activity_type: str = "") -> str:
    """列出日期范围内的活动（精简字段）。activity_type 例如 running、cycling，留空为全部。distance 单位米，duration 单位秒，averageSpeed 单位 m/s。"""
    def f():
        acts = client().get_activities_by_date(start, end or today(), activity_type or None)
        return [_slim_activity(a) for a in acts]
    return safe(f)


@mcp.tool()
def get_activity_detail(activity_id: str) -> str:
    """单次活动详情：汇总、分段（每公里）和心率区间时间。"""
    def f():
        c = client()
        res: dict[str, Any] = {"summary": c.get_activity(activity_id)}
        for name, fn in (
            ("splits", lambda: c.get_activity_splits(activity_id)),
            ("hr_in_timezones", lambda: c.get_activity_hr_in_timezones(activity_id)),
        ):
            try:
                res[name] = fn()
            except Exception as e:  # noqa: BLE001
                res[name] = {"error": f"{type(e).__name__}: {e}"}
        return res
    return safe(f)


@mcp.tool()
def get_training_snapshot(days: int = 28) -> str:
    """为制定训练计划准备的综合快照：近 N 天跑步活动、按周汇总跑量、近期恢复指标、体能指标。"""
    def f():
        c = client()
        end = date.today()
        start = end - timedelta(days=days)
        runs = [
            _slim_activity(a)
            for a in c.get_activities_by_date(start.isoformat(), end.isoformat(), "running")
        ]
        weekly: dict[str, dict[str, float]] = {}
        for r in runs:
            d = datetime.fromisoformat(r["startTimeLocal"].replace(" ", "T")).date()
            wk = (d - timedelta(days=d.weekday())).isoformat()
            w = weekly.setdefault(wk, {"km": 0.0, "runs": 0, "hours": 0.0, "longest_km": 0.0})
            km = (r.get("distance") or 0) / 1000
            w["km"] = round(w["km"] + km, 1)
            w["runs"] += 1
            w["hours"] = round(w["hours"] + (r.get("duration") or 0) / 3600, 2)
            w["longest_km"] = round(max(w["longest_km"], km), 1)

        snap: dict[str, Any] = {"period": [start.isoformat(), end.isoformat()],
                                "weekly_running": weekly, "runs": runs}
        d = end.isoformat()
        for name, fn in (
            ("training_status", lambda: c.get_training_status(d)),
            ("training_readiness", lambda: c.get_training_readiness(d)),
            ("max_metrics", lambda: c.get_max_metrics(d)),
            ("race_predictions", lambda: c.get_race_predictions()),
            ("lactate_threshold", lambda: c.get_lactate_threshold()),
            ("resting_hr_today", lambda: c.get_rhr_day(d)),
        ):
            try:
                snap[name] = fn()
            except Exception as e:  # noqa: BLE001
                snap[name] = {"error": f"{type(e).__name__}: {e}"}
        return snap
    return safe(f)


@mcp.tool()
def garmin_get(method: str, args_json: str = "[]") -> str:
    """通用只读接口：调用 garminconnect 中任意 get_* 方法，覆盖其他所有数据（如 get_steps_data、get_spo2_data、get_weigh_ins、get_body_composition、get_hydration_data、get_intensity_minutes_data 等）。
    method 必须以 get_ 开头；args_json 是位置参数的 JSON 数组，例如 '["2026-12-01"]'。"""
    def f():
        if not method.startswith("get_") or method.startswith("_"):
            raise ValueError("只允许 get_* 方法")
        fn = getattr(client(), method, None)
        if not callable(fn):
            raise ValueError(f"不存在的方法: {method}")
        args = json.loads(args_json)
        if not isinstance(args, list):
            raise ValueError("args_json 必须是 JSON 数组")
        return fn(*args)
    return safe(f)


# ---------------------------------------------------------------- workouts

_STEP_TYPES = {
    "warmup": (1, "warmup", 1),
    "cooldown": (2, "cooldown", 2),
    "run": (3, "interval", 3),
    "interval": (3, "interval", 3),
    "recovery": (4, "recovery", 4),
    "rest": (5, "rest", 5),
}


def _pace_to_ms(p: str) -> float:
    """'5:30' (min/km) -> m/s."""
    m, s = p.split(":")
    return 1000.0 / (int(m) * 60 + int(s))


def _end_and_secs(step: dict) -> tuple[dict, float, int]:
    """Return (endCondition, endConditionValue, estimated seconds)."""
    pace = step.get("pace_slow") or step.get("pace_fast")
    sec_per_km = 360.0
    if pace:
        m, s = pace.split(":")
        sec_per_km = int(m) * 60 + int(s)
    if step.get("km") is not None:
        meters = float(step["km"]) * 1000
        return ({"conditionTypeId": 3, "conditionTypeKey": "distance", "displayOrder": 3,
                 "displayable": True}, meters, int(meters / 1000 * sec_per_km))
    if step.get("minutes") is not None:
        secs = float(step["minutes"]) * 60
        return ({"conditionTypeId": 2, "conditionTypeKey": "time", "displayOrder": 2,
                 "displayable": True}, secs, int(secs))
    return ({"conditionTypeId": 1, "conditionTypeKey": "lap.button", "displayOrder": 1,
             "displayable": True}, 0, 0)


def _target(step: dict) -> dict:
    fields: dict[str, Any] = {}
    if step.get("pace_fast") and step.get("pace_slow"):
        fields["targetType"] = {"workoutTargetTypeId": 5, "workoutTargetTypeKey": "speed.zone",
                                "displayOrder": 5}
        fields["targetValueOne"] = round(_pace_to_ms(step["pace_slow"]), 4)
        fields["targetValueTwo"] = round(_pace_to_ms(step["pace_fast"]), 4)
    elif step.get("hr_min") and step.get("hr_max"):
        fields["targetType"] = {"workoutTargetTypeId": 4, "workoutTargetTypeKey": "heart.rate.zone",
                                "displayOrder": 4}
        fields["targetValueOne"] = float(step["hr_min"])
        fields["targetValueTwo"] = float(step["hr_max"])
    else:
        fields["targetType"] = {"workoutTargetTypeId": 1, "workoutTargetTypeKey": "no.target",
                                "displayOrder": 1}
    return fields


def _build_steps(steps: list[dict], counter: list[int], parent_id: int | None = None) -> tuple[list[dict], int]:
    built, total = [], 0
    for step in steps:
        counter[0] += 1
        order = counter[0]
        if step.get("repeat"):
            n = int(step["repeat"])
            children, child_secs = _build_steps(step["steps"], counter, order)
            built.append({
                "type": "RepeatGroupDTO", "stepId": order, "stepOrder": order,
                "stepType": {"stepTypeId": 6, "stepTypeKey": "repeat", "displayOrder": 6},
                "numberOfIterations": n, "smartRepeat": False,
                "endCondition": {"conditionTypeId": 7, "conditionTypeKey": "iterations",
                                 "displayOrder": 7, "displayable": False},
                "endConditionValue": float(n), "workoutSteps": children,
                **({"childStepId": parent_id} if parent_id else {}),
            })
            total += child_secs * n
            continue
        kind = step.get("type", "run")
        if kind not in _STEP_TYPES:
            raise ValueError(f"未知步骤类型 {kind}，可选 {sorted(_STEP_TYPES)} 或使用 repeat")
        sid, skey, sorder = _STEP_TYPES[kind]
        end, value, secs = _end_and_secs(step)
        built.append({
            "type": "ExecutableStepDTO", "stepId": order, "stepOrder": order,
            "stepType": {"stepTypeId": sid, "stepTypeKey": skey, "displayOrder": sorder},
            "endCondition": end, "endConditionValue": value,
            **({"childStepId": parent_id} if parent_id else {}),
            **_target(step),
            **({"description": step["note"]} if step.get("note") else {}),
        })
        total += secs
    return built, total


@mcp.tool()
def create_running_workout(name: str, steps_json: str, description: str = "", schedule_date: str = "") -> str:
    """创建跑步训练并可选排入日历（同步到手表）。

    steps_json 是步骤数组。每个步骤：
      {"type": "warmup|run|recovery|rest|cooldown", "minutes": 10 或 "km": 1.0,
       "pace_fast": "5:00", "pace_slow": "5:15",   (配速区间 分:秒/公里，可选)
       "hr_min": 140, "hr_max": 155,               (心率区间 bpm，可选，与配速二选一)
       "note": "备注"}
    重复组：{"repeat": 6, "steps": [ ...上述步骤... ]}
    不写 minutes/km 则为按 Lap 键结束。
    例：[{"type":"warmup","minutes":10},
         {"repeat":5,"steps":[{"type":"run","km":1,"pace_fast":"4:50","pace_slow":"5:00"},
                              {"type":"recovery","minutes":2}]},
         {"type":"cooldown","minutes":10}]
    schedule_date 格式 YYYY-MM-DD，留空则只创建不排期。"""
    def f():
        steps = json.loads(steps_json)
        steps_built, secs = _build_steps(steps, [0])
        sport = {"sportTypeId": 1, "sportTypeKey": "running", "displayOrder": 1}
        payload = {
            "workoutName": name,
            "description": description,
            "sportType": sport,
            "estimatedDurationInSecs": secs,
            "workoutSegments": [{"segmentOrder": 1, "sportType": sport, "workoutSteps": steps_built}],
        }
        c = client()
        created = c.upload_workout(payload)
        res = {"workout_id": created.get("workoutId"), "created": created}
        if schedule_date:
            res["scheduled"] = c.schedule_workout(created["workoutId"], schedule_date)
        return res
    return safe(f)


@mcp.tool()
def schedule_workout(workout_id: str, day: str) -> str:
    """把已有训练排入日历。day 格式 YYYY-MM-DD。"""
    return safe(lambda: client().schedule_workout(workout_id, day))


@mcp.tool()
def list_workouts(limit: int = 50) -> str:
    """列出账号中已创建的训练。"""
    def f():
        ws = client().get_workouts(0, limit)
        return [{k: w.get(k) for k in ("workoutId", "workoutName", "sportType", "estimatedDurationInSecs",
                                       "createdDate", "description")} for w in ws]
    return safe(f)


@mcp.tool()
def get_workout(workout_id: str) -> str:
    """查看某个训练的完整定义（用于核对步骤和目标）。"""
    return safe(lambda: client().get_workout_by_id(workout_id))


@mcp.tool()
def list_scheduled_workouts(year: int, month: int) -> str:
    """某月日历中已排期的训练。"""
    return safe(lambda: client().get_scheduled_workouts(year, month))


@mcp.tool()
def delete_workout(workout_id: str) -> str:
    """删除一个训练（不可恢复）。"""
    return safe(lambda: client().delete_workout(workout_id))


if __name__ == "__main__":
    mcp.run()
