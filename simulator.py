"""数据模拟器 —— 用连续状态模型生成水质数据并定时上报

早期实现每个采样点独立取值，异常值只出现一个采样点，于是 3 秒后数值
又跳回基线。现在改为三条现实约束：

1. **状态连续**：每个指标维护一个潜状态，按固定速率逼近目标值，
   任意两个采样点之间都不会出现阶跃；
2. **昼夜节律**：温度、溶氧、pH 按真实时刻的日变化曲线缓慢漂移，
   不再用几分钟一个周期的正弦波伪造波动；
3. **异常是事件**：异常注入后指标逐分钟逼近异常水平并保持，
   直到检测到干预（增氧机 / 水泵运行）或达到自然缓解时限才缓慢恢复。

干预联动通过轮询 ``/api/control-devices`` 实现：增氧机启动后溶氧才回升，
水泵启动后氨氮、pH 才被稀释。``--dry-run`` 不访问后端，异常只按
``--max-episode-seconds`` 自然缓解。

常用示例：
    # 1) 后端在本机
    python simulator.py

    # 2) 服务器已部署（8080 是 Nginx，8000 是后端直连，两者都可以）
    python simulator.py --base-url http://47.119.122.202:8080

    # 3) 密码不是默认值时（建议用环境变量，避免写进 shell 历史）
    python simulator.py --base-url http://47.119.122.202:8080 --password "你的密码"
    export FISHERY_PASSWORD="你的密码"        # Linux / macOS
    $env:FISHERY_PASSWORD="你的密码"          # Windows PowerShell

    # 4) 注入一次持续缺氧事件：约 4 分钟降到 2.2 并保持，
    #    直到增氧机启动后才逐步恢复
    python simulator.py --base-url http://47.119.122.202:8080 --scenario hypoxia --interval 10

    # 5) 后端没有设备状态接口（旧版本）时，只能按超时自然缓解
    python simulator.py --scenario hypoxia --device-poll 0 --max-episode-seconds 600

    # 6) 只发 100 条后退出；--dry-run 只打印不上报
    python simulator.py --base-url http://47.119.122.202:8080 --count 100 --dry-run

    # 7) HTTPS 自签证书
    python simulator.py --base-url https://fishery.example.com --insecure

环境变量（优先级低于命令行参数）：
    FISHERY_BASE_URL   后端地址，默认 http://127.0.0.1:8000
    FISHERY_USERNAME   登录用户名，默认 admin
    FISHERY_PASSWORD   登录密码，默认 admin123
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import random
import sys
import time
from dataclasses import dataclass
from datetime import datetime

import aiohttp

# ===== 接口路径 =====
LOGIN_PATH = "/api/auth/login"
DATA_PATH = "/api/sensor-data/simulator/data"
HEALTH_PATH = "/health/live"
DEVICE_PATH = "/api/control-devices"
SENSOR_PATH = "/api/sensor-data"

DEFAULT_BASE_URL = os.getenv("FISHERY_BASE_URL", "http://127.0.0.1:8000").strip().rstrip("/")
DEFAULT_USERNAME = os.getenv("FISHERY_USERNAME", "admin")
DEFAULT_PASSWORD = os.getenv("FISHERY_PASSWORD", "admin123")


# ===== 指标模型 =====
# base / diurnal_amplitude / peak_hour 决定该指标一天中的正常基线，
# inertia_seconds 是状态跟隨基线变化的惯性（越大越慢），
# noise_sigma 是传感器测量噪声，settle_epsilon 用于判断是否已到位。
@dataclass(frozen=True)
class SensorProfile:
    label: str
    base: float
    diurnal_amplitude: float
    peak_hour: float
    inertia_seconds: float
    noise_sigma: float
    minimum: float
    maximum: float
    settle_epsilon: float


# 独立脚本不能 import app 配置；这里的指标与范围和后端 SENSOR_RANGES
# 是刻意解耦的两份，改字段名/顺序时必须两边同步（scripts 里可加契约校验）。
SENSORS: dict[str, SensorProfile] = {
    "temperature": SensorProfile(
        "水温", 24.5, 2.6, 16.0, 900.0, 0.04, 2.0, 40.0, 0.12,
    ),
    "ph_value": SensorProfile(
        "pH", 7.2, 0.22, 16.0, 600.0, 0.012, 5.5, 9.5, 0.03,
    ),
    "dissolved_oxygen": SensorProfile(
        "溶解氧", 6.6, 1.1, 16.0, 420.0, 0.035, 0.2, 14.0, 0.12,
    ),
    "ammonia_nitrogen": SensorProfile(
        "氨氮", 0.12, 0.012, 14.0, 1200.0, 0.001, 0.0, 3.0, 0.01,
    ),
    "nitrite": SensorProfile(
        "亚硝酸盐", 0.045, 0.006, 15.0, 1500.0, 0.001, 0.0, 2.0, 0.006,
    ),
    "ts_value": SensorProfile(
        "TS 值", 45.0, 2.5, 14.0, 1200.0, 0.35, 5.0, 300.0, 0.5,
    ),
    "water_level": SensorProfile(
        "水位", 1.8, 0.03, 6.0, 2400.0, 0.006, 1.2, 2.4, 0.02,
    ),
}


# ===== 异常事件 =====
# onset_seconds  从当前值线性逼近异常值所需时间
# recovery_seconds 干预后恢复到基线的近似时间
# min_hold_seconds 即使干预设备已在运行，也至少保持这么久再开始恢复
@dataclass(frozen=True)
class Scenario:
    key: str
    sensor: str
    target: float
    label: str
    intervention: str
    onset_seconds: float
    recovery_seconds: float
    min_hold_seconds: float


SCENARIO_PRESETS: dict[str, Scenario] = {
    "hypoxia": Scenario(
        "hypoxia", "dissolved_oxygen", 2.2,
        "溶解氧持续下降（夜间耗氧 / 藻相失衡）", "aerator", 240.0, 180.0, 45.0,
    ),
    "hypoxia-severe": Scenario(
        "hypoxia-severe", "dissolved_oxygen", 1.45,
        "溶解氧严重不足（有翻塘风险）", "aerator", 300.0, 210.0, 45.0,
    ),
    "hypoxia-emergency": Scenario(
        "hypoxia-emergency", "dissolved_oxygen", 0.75,
        "溶解氧跌破紧急线（需要立即增氧）", "aerator", 180.0, 180.0, 30.0,
    ),
    "ammonia": Scenario(
        "ammonia", "ammonia_nitrogen", 0.62,
        "氨氮持续累积（投喂过量 / 底质恶化）", "pump", 480.0, 240.0, 90.0,
    ),
    "ph-low": Scenario(
        "ph-low", "ph_value", 6.2,
        "pH 缓慢走低（酸雨 / 底质酸化）", "pump", 420.0, 240.0, 90.0,
    ),
    "ph-high": Scenario(
        "ph-high", "ph_value", 8.9,
        "pH 偏高（藻类爆发）", "pump", 420.0, 240.0, 90.0,
    ),
    "temp-high": Scenario(
        "temp-high", "temperature", 33.2,
        "水温持续偏高（连晴高温）", "", 900.0, 300.0, 0.0,
    ),
}

# auto 模式下的异常事件权重（紧急场景只允许手动触发）
AUTO_SCENARIOS: tuple[tuple[str, int], ...] = (
    ("hypoxia", 30),
    ("hypoxia-severe", 10),
    ("ammonia", 20),
    ("ph-low", 15),
    ("ph-high", 10),
    ("temp-high", 15),
)

DEVICE_LABELS = {"aerator": "增氧机", "pump": "水泵"}


@dataclass
class Episode:
    """一次持续的异常事件：缓变进入 → 保持 → 干预/超时后恢复"""

    scenario: Scenario
    started_at: float
    onset_rate: float
    # 事件开始前干预设备是否已经在运行：
    # 已在运行说明这不是「本次干预」，事件仍会发展到目标水平再恢复
    pre_intervention: bool = False
    phase: str = "onset"          # onset / holding / recovering
    recovery_started_at: float = 0.0
    recovery_rate: float = 0.0


def normalize_base_url(raw: str) -> str:
    """补全协议并去掉末尾斜杠，例如 47.1.2.3:8080 -> http://47.1.2.3:8080"""
    url = (raw or "").strip().rstrip("/")
    if not url:
        raise ValueError("--base-url 不能为空")
    if not url.startswith(("http://", "https://")):
        url = f"http://{url}"
    return url


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _move_limited(current: float, target: float, max_step: float) -> float:
    """朝目标方向最多移动 max_step，保证两点之间连续变化"""
    if max_step <= 0:
        return current
    delta = target - current
    if abs(delta) <= max_step:
        return target
    return current + math.copysign(max_step, delta)


def _follow(current: float, target: float, dt: float, inertia: float) -> float:
    """一阶惯性跟随：基线的缓慢漂移不会造成阶跃"""
    if inertia <= 0:
        return target
    alpha = 1.0 - math.exp(-max(dt, 0.0) / inertia)
    return current + (target - current) * alpha


def _now_text() -> str:
    return datetime.now().strftime("%H:%M:%S")


class WaterQualitySimulator:
    """水质数据模拟器：连续状态生成 → 登录 → 上报到后端 API"""

    def __init__(
        self,
        pond_id: str,
        device_id: str,
        base_url: str,
        interval: float = 3.0,
        anomaly_rate: float = 0.005,
        scenario: str = "auto",
        username: str = DEFAULT_USERNAME,
        password: str = DEFAULT_PASSWORD,
        timeout: float = 10.0,
        insecure: bool = False,
        dry_run: bool = False,
        verbose: bool = False,
        device_poll: float = 10.0,
        max_episode_seconds: float = 1800.0,
        seed_latest: bool = True,
        quiet_seconds: float = 120.0,
    ):
        self.pond_id = pond_id
        self.device_id = device_id
        self.base_url = normalize_base_url(base_url)
        self.interval = interval
        self.anomaly_rate = anomaly_rate
        self.scenario = scenario
        self.username = username
        self.password = password
        self.timeout = timeout
        self.insecure = insecure
        self.dry_run = dry_run
        self.verbose = verbose
        self.device_poll = device_poll
        self.max_episode_seconds = max_episode_seconds
        self.seed_latest = seed_latest
        self.quiet_seconds = quiet_seconds

        self.token = ""
        self.tick = 0
        self.attempts = 0
        self.sent = 0
        self.failed = 0
        self.episodes = 0
        self.session: aiohttp.ClientSession | None = None

        # 模拟状态
        self.values: dict[str, float] = {}
        self.episode: Episode | None = None
        self.device_status: dict[str, str] = {}
        self._pending = SCENARIO_PRESETS.get(scenario)
        self._last_advance = 0.0
        self._last_device_poll = 0.0
        self._device_poll_warned = False
        self._quiet_until = 0.0

    # ---------------- HTTP ----------------

    def _client_timeout(self) -> aiohttp.ClientTimeout:
        return aiohttp.ClientTimeout(total=self.timeout)

    async def _ensure_session(self) -> None:
        if self.session is None or self.session.closed:
            connector = aiohttp.TCPConnector(ssl=False) if self.insecure else None
            self.session = aiohttp.ClientSession(connector=connector)

    async def close(self) -> None:
        if self.session and not self.session.closed:
            await self.session.close()

    async def _get(self, path: str, params: dict | None = None,
                   timeout: float = 5.0) -> tuple[int, str]:
        url = f"{self.base_url}{path}"
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        async with self.session.get(
            url, params=params, headers=headers,
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as resp:
            return resp.status, await resp.text()

    async def check_server(self) -> bool:
        """探测 /health/live，尽早暴露地址、端口或防火墙问题"""
        url = f"{self.base_url}{HEALTH_PATH}"
        try:
            async with self.session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    return True
                print(f"[模拟器] 健康检查返回 HTTP {resp.status}: {url}")
                return False
        except asyncio.TimeoutError:
            print(f"[模拟器] 健康检查超时: {url}")
        except aiohttp.ClientError as exc:
            print(f"[模拟器] 健康检查失败: {exc}")
        return False

    async def login(self, attempts: int = 3) -> bool:
        """登录并获取 Bearer Token；网络异常会重试，4xx 直接返回失败"""
        await self._ensure_session()
        url = f"{self.base_url}{LOGIN_PATH}"
        payload = {"username": self.username, "password": self.password}

        for attempt in range(1, attempts + 1):
            try:
                async with self.session.post(
                    url, json=payload, timeout=self._client_timeout()
                ) as resp:
                    text = await resp.text()
                    if resp.status == 200:
                        try:
                            body = json.loads(text)
                        except ValueError:
                            print(f"[模拟器] 登录响应不是 JSON: {text[:200]}")
                            return False
                        token = body.get("token") or body.get("access_token") or ""
                        if token:
                            self.token = token
                            print(f"[模拟器] 登录成功: {self.username}")
                            return True
                        print(f"[模拟器] 登录响应缺少 token: {text[:200]}")
                        return False

                    print(f"[模拟器] 登录失败 HTTP {resp.status}: {text[:200]}")
                    if 400 <= resp.status < 500:
                        print("       请检查用户名/密码。容器部署默认 admin / admin123；")
                        print("       改过密码请加 --password 或设置环境变量 FISHERY_PASSWORD。")
                        return False
            except asyncio.TimeoutError:
                print(f"[模拟器] 登录超时（第 {attempt}/{attempts} 次）")
            except aiohttp.ClientError as exc:
                print(f"[模拟器] 登录网络错误（第 {attempt}/{attempts} 次）: {exc}")

            if attempt < attempts:
                await asyncio.sleep(min(2 ** attempt, 10))

        return False

    async def _post_data(self, data: dict) -> tuple[int, str]:
        url = f"{self.base_url}{DATA_PATH}"
        headers = {"Authorization": f"Bearer {self.token}"}
        async with self.session.post(
            url, json=data, headers=headers, timeout=self._client_timeout()
        ) as resp:
            return resp.status, await resp.text()

    async def _seed_from_latest(self) -> None:
        """读取后端最近一条采样作为初始状态，避免重启时出现阶跃"""
        if not self.seed_latest or self.dry_run:
            return
        params = {"pond_id": self.pond_id, "device_id": self.device_id}
        try:
            status, text = await self._get(SENSOR_PATH, params)
            if status == 401:
                self.token = ""
                if not await self.login():
                    return
                status, text = await self._get(SENSOR_PATH, params)
            if status != 200:
                print(f"[模拟器] 读取最近数据失败 HTTP {status}，使用默认初始值")
                return

            rows = (json.loads(text) or {}).get("data") or []
            if not rows:
                return

            latest = rows[0]
            seeded = 0
            for key, profile in SENSORS.items():
                value = latest.get(key)
                if isinstance(value, (int, float)):
                    self.values[key] = _clamp(float(value), profile.minimum, profile.maximum)
                    seeded += 1
            if seeded:
                print(f"[模拟器] 已续接后端最近一条数据（{seeded} 项），避免启动阶跃")
        except Exception as exc:  # noqa: BLE001 - 续接失败不影响正常模拟
            print(f"[模拟器] 读取最近数据失败: {exc}")

    async def _refresh_devices(self, now: float, force: bool = False) -> None:
        """轮询设备状态，用于判断干预是否发生"""
        if self.dry_run or self.device_poll <= 0:
            return
        if not force and now - self._last_device_poll < self.device_poll:
            return
        self._last_device_poll = now

        params = {"pond_id": self.pond_id}
        try:
            status, text = await self._get(DEVICE_PATH, params)
            if status == 401:
                self.token = ""
                if not await self.login():
                    return
                status, text = await self._get(DEVICE_PATH, params)
            if status == 404:
                self.device_poll = 0
                print("[模拟器] 后端没有设备状态接口，干预检测已关闭；异常只按超时自然缓解")
                return
            if status != 200:
                self._warn_device_poll(f"HTTP {status}")
                return

            rows = (json.loads(text) or {}).get("data") or []
            statuses = {
                str(row.get("device_type")): str(row.get("status") or "")
                for row in rows
                if isinstance(row, dict) and row.get("device_type")
            }
            if not statuses:
                return

            for device, value in statuses.items():
                old = self.device_status.get(device)
                if old is not None and old != value:
                    label = DEVICE_LABELS.get(device, device)
                    print(f"[模拟器] {_now_text()} | 设备状态变化: {label}={value}")
            self.device_status = statuses
        except Exception as exc:  # noqa: BLE001 - 轮询失败沿用上次状态
            self._warn_device_poll(str(exc))

    def _warn_device_poll(self, message: str) -> None:
        if not self._device_poll_warned:
            print(f"[模拟器] 设备状态查询失败: {message}，将沿用上一次状态")
            self._device_poll_warned = True

    # ---------------- 状态模型 ----------------

    def _baselines(self, now: datetime) -> dict[str, float]:
        """按本地时刻计算各指标的正常基线（日变化曲线）"""
        hour = now.hour + now.minute / 60.0 + now.second / 3600.0
        targets: dict[str, float] = {}
        for key, profile in SENSORS.items():
            phase = 2 * math.pi * (hour - profile.peak_hour + 6.0) / 24.0
            targets[key] = profile.base + profile.diurnal_amplitude * math.sin(phase)

        # 水温偏高时溶解氧饱和度下降，让两个指标的相关性符合常识
        targets["dissolved_oxygen"] -= 0.05 * max(0.0, targets["temperature"] - 26.0)
        return targets

    def _initial_values(self) -> dict[str, float]:
        targets = self._baselines(datetime.now())
        return {
            key: _clamp(targets[key], profile.minimum, profile.maximum)
            for key, profile in SENSORS.items()
        }

    def _ensure_values(self) -> None:
        if not self.values:
            self.values = self._initial_values()
            return
        for key, value in self._initial_values().items():
            self.values.setdefault(key, value)

    def _intervention_running(self, scenario: Scenario) -> bool:
        device = scenario.intervention
        return bool(device) and self.device_status.get(device) == "running"

    def _start_episode(self, scenario: Scenario, now: float, source: str) -> None:
        profile = SENSORS[scenario.sensor]
        current = self.values.get(scenario.sensor, profile.base)
        distance = abs(scenario.target - current)
        rate = max(distance / max(scenario.onset_seconds, 1.0), 1e-5)
        already_running = self._intervention_running(scenario)

        self.episode = Episode(
            scenario=scenario,
            started_at=now,
            onset_rate=rate,
            pre_intervention=already_running,
        )
        self.episodes += 1

        print(
            f"[模拟器] {_now_text()} | [场景] {source}: {scenario.label} | "
            f"{profile.label} {current:.2f} → {scenario.target:.2f} "
            f"（约 {int(scenario.onset_seconds)}s）"
        )
        if already_running:
            label = DEVICE_LABELS.get(scenario.intervention, scenario.intervention)
            print(
                f"[模拟器] {label}在事件发生前已在运行，不算本次干预："
                f"指标会先发展到目标水平，再逐步恢复"
            )

    def _begin_recovery(self, episode: Episode, now: float, reason: str) -> None:
        profile = SENSORS[episode.scenario.sensor]
        baseline = self._baselines(datetime.now())[episode.scenario.sensor]
        current = self.values.get(episode.scenario.sensor, baseline)
        distance = abs(current - baseline)

        episode.phase = "recovering"
        episode.recovery_started_at = now
        episode.recovery_rate = max(
            distance / max(episode.scenario.recovery_seconds, 1.0), 1e-5
        )
        print(
            f"[模拟器] {_now_text()} | [场景] {reason}，"
            f"{profile.label}开始恢复（约 {int(episode.scenario.recovery_seconds)}s）"
        )

    def _finish_episode(self, now: float) -> None:
        episode = self.episode
        if not episode:
            return
        profile = SENSORS[episode.scenario.sensor]
        value = self.values.get(episode.scenario.sensor)
        self.episode = None
        self._quiet_until = now + self.quiet_seconds
        print(
            f"[模拟器] {_now_text()} | [场景] {profile.label}已回到正常范围"
            f"（当前 {value:.2f}），事件结束"
        )

    def _check_episode(self, episode: Episode, now: float) -> None:
        """判断事件是否进入恢复阶段：干预优先，其次是自然缓解时限"""
        profile = SENSORS[episode.scenario.sensor]
        target = episode.scenario.target
        value = self.values.get(episode.scenario.sensor, target)

        if episode.phase == "onset" and abs(value - target) <= profile.settle_epsilon:
            episode.phase = "holding"
            print(
                f"[模拟器] {_now_text()} | [场景] {profile.label}已稳定在 "
                f"{target:.2f}，等待干预"
            )

        if now - episode.started_at < episode.scenario.min_hold_seconds:
            return

        if self._intervention_running(episode.scenario):
            # 事件发生前设备就在运行，说明它不是本次干预；等指标发展到
            # 目标水平（holding）后再恢复，避免「一启动就自动好转」
            if not (episode.pre_intervention and episode.phase != "holding"):
                label = DEVICE_LABELS.get(episode.scenario.intervention,
                                          episode.scenario.intervention)
                if episode.pre_intervention:
                    reason = f"{label}持续运行，指标已过峰值"
                else:
                    reason = f"检测到{label}运行"
                self._begin_recovery(episode, now, reason)
                return

        if self.max_episode_seconds and now - episode.started_at >= self.max_episode_seconds:
            held = int(now - episode.started_at)
            self._begin_recovery(episode, now, f"异常已持续 {held}s，按自然缓解处理")

    def _maybe_start_auto(self, now: float) -> None:
        """auto 模式：空闲一段时间后按概率开启一次异常事件"""
        if now < self._quiet_until or random.random() >= self.anomaly_rate:
            return

        candidates = [
            (name, weight)
            for name, weight in AUTO_SCENARIOS
            if not self._intervention_running(SCENARIO_PRESETS[name])
        ]
        if not candidates:
            return

        total = sum(weight for _, weight in candidates)
        roll = random.uniform(0.0, total)
        cumulative = 0.0
        for name, weight in candidates:
            cumulative += weight
            if roll <= cumulative:
                self._start_episode(SCENARIO_PRESETS[name], now, "随机事件")
                return

    def _advance(self, dt: float, now: float) -> None:
        """推进潜状态：事件优先于基线，所有变化都按时间连续发生"""
        self._ensure_values()

        if self.episode is None and self._pending is not None:
            self._start_episode(self._pending, now, "指定场景")
            self._pending = None
        elif self.episode is None and self.scenario == "auto":
            self._maybe_start_auto(now)

        baselines = self._baselines(datetime.now())
        episode = self.episode

        if episode is not None and episode.phase != "recovering":
            self._check_episode(episode, now)

        for key, profile in SENSORS.items():
            current = self.values[key]
            if episode is not None and key == episode.scenario.sensor:
                if episode.phase == "recovering":
                    current = _move_limited(
                        current, baselines[key], episode.recovery_rate * dt
                    )
                else:
                    current = _move_limited(
                        current, episode.scenario.target, episode.onset_rate * dt
                    )
            else:
                current = _follow(current, baselines[key], dt, profile.inertia_seconds)
            self.values[key] = _clamp(current, profile.minimum, profile.maximum)

        if episode is not None and episode.phase == "recovering":
            profile = SENSORS[episode.scenario.sensor]
            key = episode.scenario.sensor
            if (abs(self.values[key] - baselines[key]) <= profile.settle_epsilon
                    or now - episode.recovery_started_at >= max(
                        episode.scenario.recovery_seconds * 3.0, 300.0)):
                self._finish_episode(now)

    # ---------------- 数据生成 ----------------

    def generate_data(self) -> dict:
        """推进一次状态并生成一组上报数据（字段与 SimulatorData 对齐）"""
        now = time.monotonic()
        if self._last_advance <= 0:
            dt = min(self.interval, 3.0)
        else:
            # 单次请求阻塞或进程挂起后，不能一次性补几个小时的演化
            dt = min(now - self._last_advance, max(self.interval * 4.0, 30.0))
        self._last_advance = now

        self._advance(max(dt, 0.0), now)

        data = {
            "device_id": self.device_id,
            "product_id": "simulator",
        }
        for key, profile in SENSORS.items():
            value = self.values.get(key, profile.base)
            value += random.gauss(0.0, profile.noise_sigma)
            data[key] = round(_clamp(value, profile.minimum, profile.maximum), 2)

        self.tick += 1
        return data

    # ---------------- 上报 ----------------

    async def report(self) -> None:
        self.attempts += 1

        if not self.dry_run:
            await self._refresh_devices(time.monotonic())

        data = self.generate_data()

        if self.dry_run:
            print(f"[模拟器] [dry-run] {json.dumps(data, ensure_ascii=False)}")
            self.sent += 1
            return

        if not self.token and not await self.login():
            self.failed += 1
            return

        try:
            status, text = await self._post_data(data)

            # 令牌过期：重新登录后立即重试一次
            if status == 401:
                print("[模拟器] 令牌失效，重新登录 ...")
                self.token = ""
                if await self.login():
                    status, text = await self._post_data(data)

            now = datetime.now().strftime("%H:%M:%S")
            if status == 200:
                self.sent += 1
                print(
                    f"[模拟器] {now} | 上报成功 #{self.attempts} | "
                    f"DO={data.get('dissolved_oxygen')} T={data.get('temperature')} "
                    f"pH={data.get('ph_value')} NH3={data.get('ammonia_nitrogen')}"
                )
            else:
                self.failed += 1
                print(f"[模拟器] {now} | 上报失败 HTTP {status}: {text[:200]}")
                if self.verbose:
                    print(f"[模拟器] 请求体: {json.dumps(data, ensure_ascii=False)}")

        except asyncio.TimeoutError:
            self.failed += 1
            print(f"[模拟器] {datetime.now():%H:%M:%S} | 上报超时（{self.timeout}s）")
        except aiohttp.ClientError as exc:
            self.failed += 1
            print(f"[模拟器] {datetime.now():%H:%M:%S} | 网络错误: {exc}")
        except Exception as exc:  # noqa: BLE001 - 单次失败不退出循环
            self.failed += 1
            print(f"[模拟器] {datetime.now():%H:%M:%S} | 异常: {exc}")

    # ---------------- 主循环 ----------------

    def _print_banner(self, count: int, duration: float) -> None:
        if count:
            mode = f"共 {count} 次"
        elif duration:
            mode = f"持续 {duration:.0f} 秒"
        else:
            mode = "持续运行（Ctrl+C 停止）"

        strategy = self.scenario
        if self.scenario == "auto":
            strategy += f"（每 tick {self.anomaly_rate:.1%} 概率开启新事件）"
        elif self.scenario in SCENARIO_PRESETS:
            strategy += f"（{SCENARIO_PRESETS[self.scenario].label}）"

        print("=" * 68)
        print(f"[模拟器] 目标地址 : {self.base_url}")
        print(f"[模拟器] 鱼塘/设备: {self.pond_id} / {self.device_id}")
        print(f"[模拟器] 上报间隔 : {self.interval}s（{mode}）")
        print("[模拟器] 水质模型 : 一阶惯性 + 昼夜节律，指标连续变化")
        print(f"[模拟器] 异常策略 : {strategy}")
        if self.device_poll > 0:
            print(f"[模拟器] 干预检测 : 每 {self.device_poll:g}s 轮询设备状态")
        else:
            print("[模拟器] 干预检测 : 关闭（只按超时自然缓解）")
        if self.max_episode_seconds > 0:
            print(f"[模拟器] 最长保持 : {self.max_episode_seconds:g}s，之后自然缓解")
        else:
            print("[模拟器] 最长保持 : 无限制（必须出现干预才会恢复）")
        if self.dry_run:
            print("[模拟器] 当前为 dry-run：只打印数据，不写入后端")
        print("=" * 68)

    def _print_summary(self) -> None:
        print(
            f"[模拟器] 结束 | 尝试 {self.attempts} 次，成功 {self.sent}，"
            f"失败 {self.failed}，异常事件 {self.episodes} 次"
        )

    async def run(self, count: int = 0, duration: float = 0) -> int:
        self._print_banner(count, duration)
        await self._ensure_session()

        started = time.monotonic()
        try:
            # dry-run 只做本地数据预览，不访问后端
            if not self.dry_run:
                if not await self.check_server():
                    print("[模拟器] 无法连接后端，请依次确认：")
                    print("         1) 服务已启动：docker compose ps")
                    print("         2) 地址/端口正确：Nginx 8080，后端直连 8000")
                    print("         3) 云服务器安全组已放行对应端口")
                    return 2

                if not await self.login():
                    return 2

                await self._seed_from_latest()
                await self._refresh_devices(time.monotonic(), force=True)

            self._ensure_values()
            self._last_advance = time.monotonic()

            while True:
                if count and self.attempts >= count:
                    break
                if duration and (time.monotonic() - started) >= duration:
                    break

                await self.report()

                if count and self.attempts >= count:
                    break
                if duration and (time.monotonic() - started) >= duration:
                    break

                await asyncio.sleep(self.interval)

            return 0 if self.failed == 0 else 1
        finally:
            await self.close()
            self._print_summary()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="向本地或远程渔业服务上报模拟水质数据（连续状态模型）",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--base-url", default=DEFAULT_BASE_URL,
        help="服务地址，支持 http://IP:8080（Nginx）或 http://IP:8000（后端），可省略 http://",
    )
    parser.add_argument("--username", default=DEFAULT_USERNAME, help="登录用户名")
    parser.add_argument("--password", default=DEFAULT_PASSWORD, help="登录密码（建议用环境变量 FISHERY_PASSWORD）")
    parser.add_argument("--pond-id", default="pond1", help="鱼塘 ID")
    parser.add_argument("--device-id", default="sim_dev_001", help="设备 ID")
    parser.add_argument("--interval", type=float, default=3.0, help="上报间隔（秒）")
    parser.add_argument(
        "--anomaly-rate", type=float, default=0.005,
        help="auto 模式下每个上报周期开启新异常事件的概率（0~1）",
    )
    parser.add_argument(
        "--scenario", default="auto",
        choices=["auto", "none", *SCENARIO_PRESETS.keys()],
        help="异常策略：auto 随机事件 / none 全正常 / 或指定场景（启动后注入一次）",
    )
    parser.add_argument("--count", type=int, default=0, help="上报次数，0 表示一直运行")
    parser.add_argument("--duration", type=float, default=0, help="持续秒数，0 表示不限制")
    parser.add_argument("--timeout", type=float, default=10.0, help="单次请求超时（秒）")
    parser.add_argument("--insecure", action="store_true", help="跳过 HTTPS 证书校验（自签证书时使用）")
    parser.add_argument("--dry-run", action="store_true", help="只生成并打印数据，不写入后端")
    parser.add_argument("--verbose", action="store_true", help="失败时打印请求体")
    parser.add_argument(
        "--device-poll", type=float, default=10.0,
        help="设备状态轮询间隔（秒），0 表示不检测干预",
    )
    parser.add_argument(
        "--max-episode-seconds", type=float, default=1800.0,
        help="异常事件最长保持时间，超过后按自然缓解恢复；0 表示只能靠干预恢复",
    )
    parser.add_argument(
        "--seed", action=argparse.BooleanOptionalAction, default=True,
        help="启动时读取后端最近一条采样作为初始状态",
    )
    parser.add_argument(
        "--quiet-seconds", type=float, default=120.0,
        help="两次 auto 异常事件之间的最短空闲时间（秒）",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.interval <= 0:
        parser.error("--interval 必须大于 0")
    if not 0 <= args.anomaly_rate <= 1:
        parser.error("--anomaly-rate 取值范围为 0~1")
    if args.count < 0 or args.duration < 0:
        parser.error("--count / --duration 不能为负数")
    if args.device_poll < 0:
        parser.error("--device-poll 不能为负数")
    if args.max_episode_seconds < 0:
        parser.error("--max-episode-seconds 不能为负数")
    if args.quiet_seconds < 0:
        parser.error("--quiet-seconds 不能为负数")

    try:
        base_url = normalize_base_url(args.base_url)
    except ValueError as exc:
        parser.error(str(exc))

    simulator = WaterQualitySimulator(
        pond_id=args.pond_id,
        device_id=args.device_id,
        base_url=base_url,
        interval=args.interval,
        anomaly_rate=args.anomaly_rate,
        scenario=args.scenario,
        username=args.username,
        password=args.password,
        timeout=args.timeout,
        insecure=args.insecure,
        dry_run=args.dry_run,
        verbose=args.verbose,
        device_poll=args.device_poll,
        max_episode_seconds=args.max_episode_seconds,
        seed_latest=args.seed,
        quiet_seconds=args.quiet_seconds,
    )

    try:
        return asyncio.run(simulator.run(count=args.count, duration=args.duration))
    except KeyboardInterrupt:
        print("\n[模拟器] 已停止")
        return 130


if __name__ == "__main__":
    sys.exit(main())
