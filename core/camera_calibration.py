from __future__ import annotations

import concurrent.futures
import ipaddress
import math
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from core.floor_calibration import (
    RAW_MAX,
    CalibrationError,
    CalibrationMeasurement,
    FloorCalibrationModel,
    _invert_matrix_nxn,
    _solve_linear_nxn,
    build_global_control_points,
    calibrate_fixture_global,
)
from models.fixture import Fixture
from models.venue import FixturePlacement

# Напрямую без системного прокси (локальные адреса телефона/хотспота никогда не должны идти через прокси)
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# Типовые порты и эндпоинты популярных Android-приложений веб-камеры
_ANDROID_CAMERA_PROBES: tuple[tuple[int, str, str, str], ...] = (
    (8080, "/shot.jpg", "/video", "IP Webcam"),
    (4747, "/video", "/video", "DroidCam"),
    (8081, "/video", "/video", "IP Camera"),
)


@dataclass(slots=True)
class DiscoveredCamera:
    ip: str
    port: int
    stream_url: str
    shot_url: str
    app_name: str
    latency_ms: float

    @property
    def label(self) -> str:
        if self.ip == "local":
            return self.app_name
        return f"{self.app_name} — {self.ip}:{self.port} ({self.latency_ms:.0f} мс)"


def _collect_local_ipv4_and_gateways() -> tuple[list[str], list[str]]:
    """Возвращает (gateways, local_ips) для активных локальных интерфейсов и Android-хотспота."""
    gateways: list[str] = []
    local_ips: list[str] = []

    if sys.platform == "win32":
        try:
            proc = subprocess.run(
                ["ipconfig"],
                capture_output=True,
                text=True,
                encoding="oem",
                errors="replace",
                timeout=3.0,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            txt = proc.stdout or ""
            for line in txt.splitlines():
                m_ip = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", line)
                if not m_ip:
                    continue
                ip = m_ip.group(1)
                low = line.lower()
                if "шлюз" in low or "gateway" in low:
                    if ip not in gateways and ip != "0.0.0.0":
                        gateways.append(ip)
                elif "ipv4" in low or "ip-адрес" in low or "ip address" in low:
                    if ip not in local_ips and not ip.startswith("127.") and not ip.startswith("169.254."):
                        local_ips.append(ip)
        except Exception:
            pass
    else:
        try:
            proc = subprocess.run(["ip", "route"], capture_output=True, text=True, timeout=2.0)
            for line in (proc.stdout or "").splitlines():
                m_gw = re.search(r"default via (\d{1,3}(?:\.\d{1,3}){3})", line)
                if m_gw and m_gw.group(1) not in gateways:
                    gateways.append(m_gw.group(1))
                m_src = re.search(r"src (\d{1,3}(?:\.\d{1,3}){3})", line)
                if m_src and m_src.group(1) not in local_ips and not m_src.group(1).startswith("127."):
                    local_ips.append(m_src.group(1))
        except Exception:
            pass

    # Fallback через UDP-маршрутизацию (не отправляет пакеты)
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and ip not in local_ips and not ip.startswith("127."):
                local_ips.append(ip)
        finally:
            s.close()
    except OSError:
        pass

    # Типовой шлюз Android-хотспота, если ещё не попал
    for ip in local_ips:
        parts = ip.split(".")
        if len(parts) == 4:
            gw_guess = f"{parts[0]}.{parts[1]}.{parts[2]}.1"
            if gw_guess not in gateways and gw_guess != ip:
                gateways.append(gw_guess)

    return gateways, local_ips


def probe_camera_host(ip: str, timeout_s: float = 0.35) -> DiscoveredCamera | None:
    """Проверяет один IP на наличие Android-вебкамеры (IP Webcam / DroidCam / IP Camera) без прокси."""
    for port, probe_path, stream_path, app_name in _ANDROID_CAMERA_PROBES:
        t0 = time.monotonic()
        try:
            with socket.create_connection((ip, port), timeout=timeout_s):
                pass
        except OSError:
            continue

        # Порт открыт — проверяем HTTP-ответ, чтобы не принять чужой веб-сервер за камеру
        probe_url = f"http://{ip}:{port}{probe_path}"
        stream_url = f"http://{ip}:{port}{stream_path}"
        try:
            req = urllib.request.Request(probe_url, headers={"User-Agent": "AziyaDMX-CamDiscovery/1.0"})
            with _DIRECT_OPENER.open(req, timeout=max(0.8, timeout_s * 3.0)) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                head = resp.read(256)
                is_cam = (
                    "image/jpeg" in ctype
                    or "multipart/x-mixed-replace" in ctype
                    or head.startswith(b"\xff\xd8")
                    or b"JFIF" in head
                    or b"ip webcam" in head.lower()
                )
                if is_cam:
                    lat = (time.monotonic() - t0) * 1000.0
                    shot_url = probe_url if probe_path.endswith(".jpg") else stream_url
                    return DiscoveredCamera(
                        ip=ip,
                        port=port,
                        stream_url=stream_url,
                        shot_url=shot_url,
                        app_name=app_name,
                        latency_ms=lat,
                    )
        except Exception:
            continue
    return None


def discover_phone_cameras(
    timeout_s: float = 0.32,
    max_workers: int = 64,
    extra_ips: Sequence[str] = (),
    stop_event: threading.Event | None = None,
) -> list[DiscoveredCamera]:
    """
    Многопоточный автопоиск Android-вебкамер в текущей локальной сети и хотспоте.
    Сначала мгновенно проверяет шлюзы (сам телефон при подключении к его хотспоту),
    затем сканирует локальные /24 подсети.
    """
    gateways, local_ips = _collect_local_ipv4_and_gateways()
    own_set = set(local_ips)

    priority_ips: list[str] = []
    for ip in (*extra_ips, *gateways):
        if ip and ip not in priority_ips and ip not in own_set:
            priority_ips.append(ip)

    found: list[DiscoveredCamera] = []
    seen_keys: set[tuple[str, int]] = set()

    # 1. Быстрая приоритетная проверка шлюзов (хотспот Android находится за < 200 мс)
    if priority_ips:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(16, len(priority_ips))) as ex:
            futs = [ex.submit(probe_camera_host, ip, timeout_s) for ip in priority_ips]
            for fut in concurrent.futures.as_completed(futs):
                cam = fut.result()
                if cam is not None and (cam.ip, cam.port) not in seen_keys:
                    seen_keys.add((cam.ip, cam.port))
                    found.append(cam)
    if found:
        return found

    # 2. Многопоточное сканирование локальных /24 подсетей
    candidates: list[str] = []
    visited = set(priority_ips) | own_set
    for lip in local_ips:
        try:
            addr = ipaddress.IPv4Address(lip)
            if not addr.is_private:
                continue
            net = ipaddress.IPv4Network(f"{lip}/24", strict=False)
            for host in net.hosts():
                s_ip = str(host)
                if s_ip not in visited:
                    visited.add(s_ip)
                    candidates.append(s_ip)
        except ValueError:
            continue

    if not candidates or (stop_event is not None and stop_event.is_set()):
        return found

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        fut_map = {ex.submit(probe_camera_host, ip, timeout_s): ip for ip in candidates}
        for fut in concurrent.futures.as_completed(fut_map):
            if stop_event is not None and stop_event.is_set():
                break
            cam = fut.result()
            if cam is not None and (cam.ip, cam.port) not in seen_keys:
                seen_keys.add((cam.ip, cam.port))
                found.append(cam)

    found.sort(key=lambda c: c.latency_ms)
    return found


def _v4l2_is_video_capture(dev_path: str) -> bool:
    """Проверяет через Linux VIDIOC_QUERYCAP, что /dev/videoN поддерживает V4L2_CAP_VIDEO_CAPTURE (а не только metadata)."""
    try:
        import fcntl  # type: ignore[import-not-found]
    except ImportError:
        return True
    VIDIOC_QUERYCAP = 0x80685600
    V4L2_CAP_VIDEO_CAPTURE = 0x00000001
    V4L2_CAP_DEVICE_CAPS = 0x80000000
    fd = -1
    try:
        fd = os.open(dev_path, os.O_RDWR | os.O_NONBLOCK)
        buf = bytearray(104)
        fcntl.ioctl(fd, VIDIOC_QUERYCAP, buf, True)
        caps, dev_caps = struct.unpack_from("<II", buf, 84)
        eff = dev_caps if (caps & V4L2_CAP_DEVICE_CAPS) else caps
        return bool(eff & V4L2_CAP_VIDEO_CAPTURE)
    except OSError:
        # Если устройство занято или нет прав на querycap — оставляем в списке, чтобы пользователь видел его
        return True
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass


def discover_local_cameras(sysfs_root: str | Path = "/sys/class/video4linux") -> list[DiscoveredCamera]:
    """
    Обнаруживает локальные и виртуальные камеры (Iriun Webcam, scrcpy --v4l2-sink, DroidCam Client, OBS, USB).
    На Linux читает /sys/class/video4linux/video*/name без внешних зависимостей.
    На Windows/macOS перебирает индексы через cv2, если установлен opencv-python-headless.
    """
    cams: list[DiscoveredCamera] = []
    if sys.platform.startswith("linux") or Path(sysfs_root).is_dir():
        root = Path(sysfs_root)
        if root.is_dir():
            nodes: list[tuple[int, Path]] = []
            for entry in root.iterdir():
                m = re.fullmatch(r"video(\d+)", entry.name)
                if m:
                    nodes.append((int(m.group(1)), entry))
            nodes.sort(key=lambda item: item[0])
            for idx, entry in nodes:
                dev_path = f"/dev/video{idx}"
                if sysfs_root == "/sys/class/video4linux" and not Path(dev_path).exists():
                    continue
                if sysfs_root == "/sys/class/video4linux" and not _v4l2_is_video_capture(dev_path):
                    continue
                name_file = entry / "name"
                try:
                    raw_name = name_file.read_text(encoding="utf-8", errors="replace").strip() if name_file.is_file() else ""
                except OSError:
                    raw_name = ""
                disp_name = raw_name or f"Video {idx}"
                uri = f"v4l2://{dev_path}"
                cams.append(
                    DiscoveredCamera(
                        ip="local",
                        port=idx,
                        stream_url=uri,
                        shot_url=uri,
                        app_name=f"{disp_name} ({dev_path})",
                        latency_ms=1.0,
                    )
                )
        # Поднимаем виртуальные камеры телефона (Iriun / scrcpy / DroidCam / v4l2loopback) в начало списка
        def _priority(cam: DiscoveredCamera) -> tuple[int, int]:
            low = cam.app_name.lower()
            if any(k in low for k in ("iriun", "scrcpy", "droidcam", "loopback", "obs")):
                return (0, cam.port)
            return (1, cam.port)

        cams.sort(key=_priority)
        return cams

    # Windows / macOS: опционально через OpenCV (если установлен opencv-python-headless)
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError:
        return cams

    for idx in range(6):
        cap = None
        try:
            backend = getattr(cv2, "CAP_DSHOW", 0) if sys.platform == "win32" else 0
            cap = cv2.VideoCapture(idx, backend) if backend else cv2.VideoCapture(idx)
            if cap is not None and cap.isOpened():
                uri = f"cam://{idx}"
                cams.append(
                    DiscoveredCamera(
                        ip="local",
                        port=idx,
                        stream_url=uri,
                        shot_url=uri,
                        app_name=f"Системная камера #{idx} (Iriun / USB)",
                        latency_ms=1.0,
                    )
                )
        except Exception:
            pass
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass
    return cams


def discover_all_cameras(
    timeout_s: float = 0.32,
    max_workers: int = 64,
    extra_ips: Sequence[str] = (),
    stop_event: threading.Event | None = None,
) -> list[DiscoveredCamera]:
    """Ищет сначала локальные камеры (Iriun / scrcpy / USB V4L2), затем сетевые Android-камеры."""
    local_cams = discover_local_cameras()
    net_cams = discover_phone_cameras(
        timeout_s=timeout_s,
        max_workers=max_workers,
        extra_ips=extra_ips,
        stop_event=stop_event,
    )
    return [*local_cams, *net_cams]


class LocalCameraClient:
    """
    Клиент захвата свежих JPEG-кадров с локальных и виртуальных камер
    (Iriun Webcam, scrcpy --v4l2-sink=/dev/videoN, OBS Virtual Cam, USB-вебкамеры).
    На Linux работает нативно через cv2 или системный ffmpeg (без новых Python-зависимостей).
    """

    def __init__(self, source: str, timeout_s: float = 4.0) -> None:
        self.raw_url = source.strip()
        self.timeout_s = timeout_s
        self.stream_url = self.raw_url
        self.shot_url = self.raw_url
        self.device: str | int = self._parse_source(self.raw_url)
        self._cap = None
        self._cap_lock = threading.Lock()

    @staticmethod
    def _parse_source(source: str) -> str | int:
        s = source.strip()
        if s.startswith("v4l2://"):
            return s[len("v4l2://") :]
        if s.startswith("cam://"):
            tail = s[len("cam://") :]
            return int(tail) if tail.isdigit() else tail
        if s.isdigit():
            return int(s)
        return s

    def _grab_via_cv2(self) -> bytes | None:
        try:
            import cv2  # type: ignore[import-not-found]
        except ImportError:
            return None
        with self._cap_lock:
            if self._cap is None or not self._cap.isOpened():
                if isinstance(self.device, int) and sys.platform == "win32":
                    backend = getattr(cv2, "CAP_DSHOW", 0)
                    self._cap = cv2.VideoCapture(self.device, backend) if backend else cv2.VideoCapture(self.device)
                elif isinstance(self.device, str) and sys.platform.startswith("linux"):
                    backend = getattr(cv2, "CAP_V4L2", 0)
                    self._cap = cv2.VideoCapture(self.device, backend) if backend else cv2.VideoCapture(self.device)
                else:
                    self._cap = cv2.VideoCapture(self.device)
                if not self._cap.isOpened():
                    self._cap.release()
                    self._cap = None
                    raise RuntimeError(f"Не удалось открыть локальную камеру: {self.device}")
            # Сбрасываем буферный кадр, чтобы получить актуальную картинку после поворота пушки
            self._cap.grab()
            ok, frame = self._cap.read()
            if not ok or frame is None:
                raise RuntimeError(f"Камера {self.device} не вернула кадр.")
            ok_enc, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            if not ok_enc:
                raise RuntimeError("Не удалось закодировать кадр локальной камеры в JPEG.")
            return bytes(buf)

    def _grab_via_ffmpeg(self, timeout_s: float) -> bytes:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError(
                "Для локальных камер (/dev/video*, Iriun, scrcpy) нужен системный ffmpeg или пакет opencv-python-headless."
            )
        if not isinstance(self.device, str) or not self.device.startswith("/dev/"):
            raise RuntimeError(
                f"Источник {self.device!r} на Windows/macOS требует пакет opencv-python-headless (pip install opencv-python-headless)."
            )
        cmd = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "v4l2",
            "-i",
            self.device,
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "-",
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=max(2.0, timeout_s))
        data = proc.stdout or b""
        soi = data.find(b"\xff\xd8")
        eoi = data.rfind(b"\xff\xd9")
        if proc.returncode != 0 or soi < 0 or eoi <= soi:
            err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Ошибка чтения {self.device} через ffmpeg: {err or 'нет кадра'}")
        return data[soi : eoi + 2]

    def grab_jpeg(self, timeout_s: float | None = None) -> bytes:
        to = self.timeout_s if timeout_s is None else timeout_s
        cv_bytes = self._grab_via_cv2()
        if cv_bytes is not None:
            return cv_bytes
        return self._grab_via_ffmpeg(to)

    def close(self) -> None:
        with self._cap_lock:
            if self._cap is not None:
                try:
                    self._cap.release()
                except Exception:
                    pass
                self._cap = None


def is_local_camera_source(source: str) -> bool:
    s = source.strip()
    return s.startswith("v4l2://") or s.startswith("cam://") or s.startswith("/dev/video") or s.isdigit()


def open_camera_client(source: str, timeout_s: float = 3.5) -> PhoneCameraClient | LocalCameraClient:
    """Фабрика клиента камеры: поддерживает локальные (Iriun, scrcpy, /dev/video*, cam://0) и сетевые (HTTP/MJPEG)."""
    if is_local_camera_source(source):
        return LocalCameraClient(source, timeout_s=timeout_s)
    return PhoneCameraClient(source, timeout_s=timeout_s)


class PhoneCameraClient:
    """Клиент для получения свежих JPEG-кадров с Android IP Webcam / DroidCam напрямую без прокси."""

    def __init__(self, url: str, timeout_s: float = 3.5) -> None:
        self.raw_url = url.strip()
        self.timeout_s = timeout_s
        self.shot_url, self.stream_url = self._normalize_urls(self.raw_url)

    @staticmethod
    def _normalize_urls(url: str) -> tuple[str, str]:
        u = url.strip()
        if not u:
            raise ValueError("Пустой URL камеры.")
        if not re.match(r"^https?://", u, re.IGNORECASE):
            u = f"http://{u}"
        parsed = urllib.parse.urlsplit(u)
        base = f"{parsed.scheme}://{parsed.netloc}"
        path = parsed.path or ""
        if path.endswith(".jpg") or path.endswith(".jpeg"):
            return u, f"{base}/video"
        if path in ("", "/"):
            # Порт 4747 (DroidCam) обычно отдаёт только /video; IP Webcam (8080) имеет /shot.jpg
            if parsed.port == 4747:
                return f"{base}/video", f"{base}/video"
            return f"{base}/shot.jpg", f"{base}/video"
        # Если пользователь указал .../video на порту 8080 (IP Webcam) — для одиночного кадра предпочтительнее /shot.jpg
        if path == "/video" and parsed.port == 8080:
            return f"{base}/shot.jpg", u
        return u, u

    def grab_jpeg(self, timeout_s: float | None = None) -> bytes:
        to = self.timeout_s if timeout_s is None else timeout_s
        # Сначала пробуем одиночный JPEG (нулевая буферная задержка)
        if self.shot_url.endswith(".jpg") or self.shot_url.endswith(".jpeg"):
            try:
                req = urllib.request.Request(self.shot_url, headers={"User-Agent": "AziyaDMX-Cam/1.0"})
                with _DIRECT_OPENER.open(req, timeout=to) as resp:
                    data = resp.read()
                if data.startswith(b"\xff\xd8"):
                    return data
            except Exception:
                pass
        return self._grab_one_mjpeg_frame(self.stream_url, to)

    @staticmethod
    def _grab_one_mjpeg_frame(url: str, timeout_s: float) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": "AziyaDMX-Cam/1.0"})
        with _DIRECT_OPENER.open(req, timeout=timeout_s) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "image/jpeg" in ctype:
                data = resp.read()
                if data.startswith(b"\xff\xd8"):
                    return data
            buf = bytearray()
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline and len(buf) < 4 * 1024 * 1024:
                chunk = resp.read(16384)
                if not chunk:
                    break
                buf.extend(chunk)
                soi = buf.find(b"\xff\xd8")
                if soi >= 0:
                    eoi = buf.find(b"\xff\xd9", soi + 2)
                    if eoi >= 0:
                        return bytes(buf[soi : eoi + 2])
        raise RuntimeError(f"Не удалось получить JPEG-кадр с {url}")

    def close(self) -> None:
        return None


class FloorHomography:
    """Проективное преобразование 3x3 между пикселями камеры (px, py) и метрами танцпола (x_m, y_m)."""

    def __init__(
        self,
        image_corners: Sequence[tuple[float, float]],
        floor_width_m: float = 20.0,
        floor_length_m: float = 9.0,
    ) -> None:
        if len(image_corners) != 4:
            raise ValueError("Для гомографии пола нужны ровно 4 угла (P1, P2, P3, P4).")
        self.image_corners = [(float(p[0]), float(p[1])) for p in image_corners]
        self.floor_width_m = float(floor_width_m)
        self.floor_length_m = float(floor_length_m)
        world_corners = [
            (0.0, 0.0),
            (self.floor_width_m, 0.0),
            (self.floor_width_m, self.floor_length_m),
            (0.0, self.floor_length_m),
        ]
        self.h_img_to_floor = self._solve_homography(self.image_corners, world_corners)
        inv = _invert_matrix_nxn(self.h_img_to_floor)
        if inv is None:
            raise ValueError("Углы танцпола на изображении вырождены (лежат на одной прямой).")
        self.h_floor_to_img = inv

    @staticmethod
    def _solve_homography(
        src: Sequence[tuple[float, float]],
        dst: Sequence[tuple[float, float]],
    ) -> list[list[float]]:
        a: list[list[float]] = []
        b: list[float] = []
        for (x, y), (u, v) in zip(src, dst):
            a.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y])
            b.append(u)
            a.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y])
            b.append(v)
        sol = _solve_linear_nxn(a, b)
        if sol is None:
            raise ValueError("Не удалось построить гомографию — проверьте, что 4 угла не совпадают и не коллинеарны.")
        return [
            [sol[0], sol[1], sol[2]],
            [sol[3], sol[4], sol[5]],
            [sol[6], sol[7], 1.0],
        ]

    @staticmethod
    def _apply(mat: list[list[float]], x: float, y: float) -> tuple[float, float] | None:
        w = mat[2][0] * x + mat[2][1] * y + mat[2][2]
        if abs(w) < 1e-9:
            return None
        ox = (mat[0][0] * x + mat[0][1] * y + mat[0][2]) / w
        oy = (mat[1][0] * x + mat[1][1] * y + mat[1][2]) / w
        if not (math.isfinite(ox) and math.isfinite(oy)):
            return None
        return (ox, oy)

    def pixel_to_floor(self, px: float, py: float) -> tuple[float, float] | None:
        return self._apply(self.h_img_to_floor, px, py)

    def floor_to_pixel(self, x_m: float, y_m: float) -> tuple[float, float] | None:
        return self._apply(self.h_floor_to_img, x_m, y_m)

    def is_inside_floor(self, x_m: float, y_m: float, margin_m: float = 0.5) -> bool:
        return (
            -margin_m <= x_m <= self.floor_width_m + margin_m
            and -margin_m <= y_m <= self.floor_length_m + margin_m
        )


@dataclass(slots=True)
class SpotDetection:
    px: float
    py: float
    floor_x: float
    floor_y: float
    peak_diff: float
    snr: float


def build_floor_roi_mask(
    width: int,
    height: int,
    homography: FloorHomography,
    margin_m: float = 0.6,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
) -> bytearray:
    """Строит маску пикселей (width*height), попадающих в область танцпола, чтобы игнорировать стены и саму ферму."""
    mask = bytearray(width * height)
    h = homography.h_img_to_floor
    h00, h01, h02 = h[0]
    h10, h11, h12 = h[1]
    h20, h21, h22 = h[2]
    x_lo, x_hi = -margin_m, homography.floor_width_m + margin_m
    y_lo, y_hi = -margin_m, homography.floor_length_m + margin_m

    for py in range(height):
        oy = py * scale_y
        row_off = py * width
        for px in range(width):
            ox = px * scale_x
            w = h20 * ox + h21 * oy + h22
            if abs(w) < 1e-9:
                continue
            fx = (h00 * ox + h01 * oy + h02) / w
            if fx < x_lo or fx > x_hi:
                continue
            fy = (h10 * ox + h11 * oy + h12) / w
            if y_lo <= fy <= y_hi:
                mask[row_off + px] = 1
    return mask


def detect_beam_spot(
    dark_gray: bytes,
    lit_gray: bytes,
    width: int,
    height: int,
    homography: FloorHomography,
    roi_mask: bytes | bytearray | None = None,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    min_diff: int = 28,
    min_snr: float = 3.2,
) -> SpotDetection | None:
    """
    Находит световое пятно пушки по разности кадров (lit - dark) внутри маски танцпола
    с субпиксельным центроидом и проекцией в метры пола.
    """
    n_pix = width * height
    if len(dark_gray) < n_pix or len(lit_gray) < n_pix:
        return None
    if roi_mask is None:
        roi_mask = build_floor_roi_mask(width, height, homography, scale_x=scale_x, scale_y=scale_y)

    best_diff = 0
    best_idx = -1
    sum_pos = 0
    cnt_roi = 0

    for idx in range(n_pix):
        if not roi_mask[idx]:
            continue
        cnt_roi += 1
        d = lit_gray[idx] - dark_gray[idx]
        if d > 0:
            sum_pos += d
            if d > best_diff:
                best_diff = d
                best_idx = idx

    if best_idx < 0 or best_diff < min_diff or cnt_roi == 0:
        return None

    mean_pos = sum_pos / cnt_roi
    snr = best_diff / max(4.0, mean_pos * 2.5)
    if snr < min_snr:
        return None

    bx = best_idx % width
    by = best_idx // width
    thresh = max(min_diff * 0.5, best_diff * 0.45)

    w_sum = 0.0
    x_sum = 0.0
    y_sum = 0.0
    rad = 4
    y0, y1 = max(0, by - rad), min(height - 1, by + rad)
    x0, x1 = max(0, bx - rad), min(width - 1, bx + rad)
    for py in range(y0, y1 + 1):
        row = py * width
        for px in range(x0, x1 + 1):
            if not roi_mask[row + px]:
                continue
            d = lit_gray[row + px] - dark_gray[row + px]
            if d >= thresh:
                wt = float(d - thresh + 1.0) ** 2
                w_sum += wt
                x_sum += wt * px
                y_sum += wt * py

    if w_sum <= 0.0:
        cx, cy = float(bx), float(by)
    else:
        cx, cy = x_sum / w_sum, y_sum / w_sum

    orig_px = cx * scale_x
    orig_py = cy * scale_y
    floor_pt = homography.pixel_to_floor(orig_px, orig_py)
    if floor_pt is None:
        return None
    return SpotDetection(
        px=orig_px,
        py=orig_py,
        floor_x=floor_pt[0],
        floor_y=floor_pt[1],
        peak_diff=float(best_diff),
        snr=snr,
    )


@dataclass
class AutoCalFixtureResult:
    fixture_id: str
    fixture_name: str
    model: FloorCalibrationModel | None = None
    error: str = ""
    points_captured: int = 0
    detected_spots: list[tuple[float, float]] | None = None


def _select_spread_measurements(
    pool: Sequence[CalibrationMeasurement],
    count: int,
    floor_w: float,
    floor_l: float,
) -> list[CalibrationMeasurement]:
    """Выбирает `count` максимально разнесённых по танцполу измерений (жадный farthest-point + центр)."""
    if len(pool) <= count:
        return list(pool)
    cx, cy = floor_w * 0.5, floor_l * 0.5
    # Первая точка — ближайшая к центру танцпола
    first = min(pool, key=lambda m: math.hypot(m.target_x - cx, m.target_y - cy))
    chosen = [first]
    rem = [m for m in pool if m is not first]
    while len(chosen) < count and rem:
        nxt = max(
            rem,
            key=lambda m: min(math.hypot(m.target_x - c.target_x, m.target_y - c.target_y) for c in chosen),
        )
        chosen.append(nxt)
        rem.remove(nxt)
    return chosen


def run_batch_auto_calibration(
    placements: Sequence[FixturePlacement],
    fixtures_map: dict[str, Fixture],
    venue_w: float,
    venue_d: float,
    homography: FloorHomography,
    capture_gray_fn: Callable[[], tuple[int, int, bytes, float, float]],
    num_points: int = 9,
    settle_s: float = 0.35,
    dark_settle_s: float = 0.25,
    stop_event: threading.Event | None = None,
    on_progress: Callable[[str, float], None] | None = None,
    on_spot: Callable[[SpotDetection | None, str], None] | None = None,
) -> list[AutoCalFixtureResult]:
    """
    Автоматически калибрует список пушек по одной через камеру телефона на 5 или 9 точек.
    `capture_gray_fn()` возвращает `(w, h, gray_bytes, scale_x, scale_y)`.
    """
    if num_points not in (5, 9):
        raise ValueError("Поддерживаются ровно 5 или 9 точек автокалибровки.")

    ctrl_pts = build_global_control_points(venue_w, venue_d)[:num_points]
    results: list[AutoCalFixtureResult] = []
    total_fx = max(1, len(placements))

    # Сохраняем исходное состояние всех приборов
    saved_state: dict[str, tuple[int, int | None, bool, bool, float, float]] = {}
    for fid, fx in fixtures_map.items():
        saved_state[fid] = (fx.dimmer, fx.shutter, fx.blanked, fx.calibrated_raw_mode, fx.target_pan, fx.target_tilt)

    def _report(msg: str, frac: float) -> None:
        if on_progress is not None:
            on_progress(msg, max(0.0, min(1.0, frac)))

    def _sleep(sec: float) -> bool:
        if sec <= 0.0:
            return not (stop_event is not None and stop_event.is_set())
        if stop_event is not None:
            return not stop_event.wait(sec)
        time.sleep(sec)
        return True

    def _all_dark() -> None:
        for fx in fixtures_map.values():
            fx.dimmer = 0
            fx.set_shutter_closed()
            fx.blanked = True

    roi_mask_cache: tuple[int, int, bytearray] | None = None

    def _grab_and_mask() -> tuple[int, int, bytes, float, float, bytearray]:
        nonlocal roi_mask_cache
        w, h, gray, sx, sy = capture_gray_fn()
        if roi_mask_cache is None or roi_mask_cache[0] != w or roi_mask_cache[1] != h:
            roi_mask_cache = (w, h, build_floor_roi_mask(w, h, homography, margin_m=0.8, scale_x=sx, scale_y=sy))
        return w, h, gray, sx, sy, roi_mask_cache[2]

    try:
        for fx_idx, pl in enumerate(placements):
            if stop_event is not None and stop_event.is_set():
                break
            fx = fixtures_map.get(pl.id)
            if fx is None:
                results.append(AutoCalFixtureResult(pl.id, pl.name, error="Прибор не найден в движке."))
                continue

            base_frac = fx_idx / total_fx
            step_span = 1.0 / total_fx
            _report(f"[{fx_idx + 1}/{total_fx}] {pl.name}: съёмка тёмного кадра...", base_frac)

            # 1. Глушим все пушки и снимаем dark-кадр
            _all_dark()
            if not _sleep(dark_settle_s):
                break
            w, h, dark_gray, sx, sy, roi_mask = _grab_and_mask()

            # 2. Открываем только текущую пушку белым лучом
            fx.blanked = False
            fx.calibrated_raw_mode = True
            fx.dimmer = 255
            fx.set_shutter_open()
            fx.set_gobo_preset(None)
            fx.set_prism_mode(None)
            try:
                fx.set_color_name("white")
            except KeyError:
                pass

            def _measure_raw(pan_r: float, tilt_r: float, label: str) -> SpotDetection | None:
                fx.set_aim_u16(pan_r, tilt_r, snap=True)
                if not _sleep(settle_s):
                    return None
                lw, lh, lit_gray, lsx, lsy, lmask = _grab_and_mask()
                if lw != w or lh != h:
                    return None
                det = detect_beam_spot(dark_gray, lit_gray, lw, lh, homography, roi_mask=lmask, scale_x=lsx, scale_y=lsy)
                if on_spot is not None:
                    on_spot(det, label)
                return det

            # 3. Этап 1: получаем черновую модель (из существующей или быстрым сканированием сетки)
            coarse_model: FloorCalibrationModel | None = (
                pl.floor_cal if (pl.floor_cal is not None and pl.floor_cal.status != "FAILED") else None
            )
            scan_pool: list[CalibrationMeasurement] = []

            if coarse_model is None:
                p_lo, p_hi = float(pl.pan_min), float(pl.pan_max)
                t_lo, t_hi = float(pl.tilt_min), float(pl.tilt_max)
                # Шаг ~40° по Pan и ~22° по Tilt гарантированно попадает в танцпол даже на 540°x270° головах
                n_pan = max(9, int(math.ceil(fx.profile.pan_range_deg / 42.0)) + 1)
                n_tilt = max(9, int(math.ceil(fx.profile.tilt_range_deg / 22.0)) + 1)
                pan_steps = [p_lo + (p_hi - p_lo) * (i / max(1, n_pan - 1)) for i in range(n_pan)]
                tilt_steps = [t_lo + (t_hi - t_lo) * (j / max(1, n_tilt - 1)) for j in range(n_tilt)]
                total_scan = len(pan_steps) * len(tilt_steps)

                def _add_if_valid(pr: float, tr: float, lbl: str) -> bool:
                    det = _measure_raw(pr, tr, lbl)
                    if det is not None and homography.is_inside_floor(det.floor_x, det.floor_y, margin_m=0.5):
                        scan_pool.append(
                            CalibrationMeasurement(
                                point_id=f"S{len(scan_pool) + 1}",
                                target_x=det.floor_x,
                                target_y=det.floor_y,
                                pan_raw=pr,
                                tilt_raw=tr,
                                confidence=min(1.0, det.snr / 8.0),
                            )
                        )
                        return True
                    return False

                def _try_build_coarse() -> FloorCalibrationModel | None:
                    if len(scan_pool) < 5:
                        return None
                    p_sp = max(m.pan_raw for m in scan_pool) - min(m.pan_raw for m in scan_pool)
                    t_sp = max(m.tilt_raw for m in scan_pool) - min(m.tilt_raw for m in scan_pool)
                    if p_sp < 600.0 or t_sp < 300.0:
                        return None
                    seed5 = _select_spread_measurements(scan_pool, 5, venue_w, venue_d)
                    try:
                        return calibrate_fixture_global(
                            seed5,
                            known_height_m=pl.effective_height_m(),
                            floor_width_m=venue_w,
                            floor_length_m=venue_d,
                            pan_range_deg=fx.profile.pan_range_deg,
                            tilt_range_deg=fx.profile.tilt_range_deg,
                            pan_bits=fx.profile.pan_bits,
                            tilt_bits=fx.profile.tilt_bits,
                            pan_raw_min=p_lo,
                            pan_raw_max=p_hi,
                            tilt_raw_min=t_lo,
                            tilt_raw_max=t_hi,
                            mount=pl.mount,
                            solve_scales=False,
                            hint_xy=(pl.x_m, pl.y_m),
                        )
                    except CalibrationError:
                        return None

                s_done = 0
                for j, tr in enumerate(tilt_steps):
                    row_pans = pan_steps if (j % 2 == 0) else list(reversed(pan_steps))
                    for pr in row_pans:
                        if stop_event is not None and stop_event.is_set():
                            break
                        s_done += 1
                        _report(
                            f"[{fx_idx + 1}/{total_fx}] {pl.name}: поиск луча ({s_done}/{total_scan})...",
                            base_frac + step_span * (0.45 * s_done / total_scan),
                        )
                        if _add_if_valid(pr, tr, f"{pl.name} scan {s_done}"):
                            # Как только поймали луч на полу — делаем быстрый локальный веер вокруг него
                            fan_offsets_raw = (
                                (-4500.0, 0.0), (4500.0, 0.0),
                                (0.0, -2500.0), (0.0, 2500.0),
                                (-3500.0, -2000.0), (3500.0, 2000.0),
                                (-3500.0, 2000.0), (3500.0, -2000.0),
                            )
                            for dp_r, dt_r in fan_offsets_raw:
                                if stop_event is not None and stop_event.is_set():
                                    break
                                np_r = max(p_lo, min(p_hi, pr + dp_r))
                                nt_r = max(t_lo, min(t_hi, tr + dt_r))
                                _add_if_valid(np_r, nt_r, f"{pl.name} fan")
                            coarse_model = _try_build_coarse()
                            if coarse_model is not None:
                                break
                    if coarse_model is not None or (stop_event is not None and stop_event.is_set()):
                        break

                if coarse_model is None:
                    coarse_model = _try_build_coarse()

            if stop_event is not None and stop_event.is_set():
                break

            # 4. Этап 2: точное снятие выбранных 5 или 9 точек
            measurements: list[CalibrationMeasurement] = []
            if coarse_model is not None:
                prev_p, prev_t = RAW_MAX * 0.5, RAW_MAX * 0.5
                for pt_i, (pid, _lbl, tx, ty) in enumerate(ctrl_pts):
                    if stop_event is not None and stop_event.is_set():
                        break
                    _report(
                        f"[{fx_idx + 1}/{total_fx}] {pl.name}: точка {pid} ({pt_i + 1}/{num_points})...",
                        base_frac + step_span * (0.45 + 0.50 * (pt_i + 1) / num_points),
                    )
                    cand, _reason = coarse_model.solve_ik(tx, ty, prev_pan_raw=prev_p, prev_tilt_raw=prev_t)
                    if cand is None:
                        continue
                    prev_p, prev_t = cand.pan_raw, cand.tilt_raw
                    det = _measure_raw(cand.pan_raw, cand.tilt_raw, f"{pl.name} {pid}")
                    if det is not None and homography.is_inside_floor(det.floor_x, det.floor_y, margin_m=0.8):
                        measurements.append(
                            CalibrationMeasurement(
                                point_id=pid,
                                target_x=det.floor_x,
                                target_y=det.floor_y,
                                pan_raw=cand.pan_raw,
                                tilt_raw=cand.tilt_raw,
                                confidence=min(1.0, det.snr / 8.0),
                            )
                        )

            # Добираем из scan_pool, если часть контрольных точек не попала в кадр/упоры
            if len(measurements) < num_points and scan_pool:
                for sm in _select_spread_measurements(scan_pool, num_points, venue_w, venue_d):
                    if len(measurements) >= num_points:
                        break
                    if all(
                        math.hypot(sm.target_x - m.target_x, sm.target_y - m.target_y) > 0.4
                        for m in measurements
                    ):
                        measurements.append(sm)

            # Приводим к ровно 9 или 5 точкам (как требует calibrate_fixture_global)
            target_n = 9 if (num_points == 9 and len(measurements) >= 9) else 5 if len(measurements) >= 5 else 0
            if target_n == 0:
                results.append(
                    AutoCalFixtureResult(
                        pl.id,
                        pl.name,
                        error=f"Найдено слишком мало точек на полу ({len(measurements)} < 5). Проверьте видимость луча и разметку углов.",
                        points_captured=len(measurements),
                    )
                )
                continue

            final_meas = _select_spread_measurements(measurements, target_n, venue_w, venue_d)
            # Перенумеруем point_id в канонические для чистоты диагностики
            for idx_m, (pid, _lbl, _tx, _ty) in enumerate(ctrl_pts[:target_n]):
                final_meas[idx_m].point_id = pid

            try:
                model = calibrate_fixture_global(
                    final_meas,
                    known_height_m=pl.effective_height_m(),
                    floor_width_m=venue_w,
                    floor_length_m=venue_d,
                    pan_range_deg=fx.profile.pan_range_deg,
                    tilt_range_deg=fx.profile.tilt_range_deg,
                    pan_bits=fx.profile.pan_bits,
                    tilt_bits=fx.profile.tilt_bits,
                    pan_raw_min=float(pl.pan_min),
                    pan_raw_max=float(pl.pan_max),
                    tilt_raw_min=float(pl.tilt_min),
                    tilt_raw_max=float(pl.tilt_max),
                    mount=pl.mount,
                    max_pan_speed_deg_s=fx.profile.max_pan_speed_deg_s,
                    max_tilt_speed_deg_s=fx.profile.max_tilt_speed_deg_s,
                    hint_xy=(pl.x_m, pl.y_m),
                )
                results.append(
                    AutoCalFixtureResult(
                        fixture_id=pl.id,
                        fixture_name=pl.name,
                        model=model,
                        points_captured=target_n,
                        detected_spots=[(m.target_x, m.target_y) for m in final_meas],
                    )
                )
            except CalibrationError as exc:
                results.append(
                    AutoCalFixtureResult(
                        pl.id,
                        pl.name,
                        error=str(exc),
                        points_captured=len(final_meas),
                    )
                )

            _report(f"[{fx_idx + 1}/{total_fx}] {pl.name}: готово.", (fx_idx + 1) / total_fx)
    finally:
        # Восстанавливаем исходное состояние всех приборов
        for fid, (dim, sht, blk, cal_mode, tp, tt) in saved_state.items():
            fx = fixtures_map.get(fid)
            if fx is not None:
                fx.dimmer = dim
                fx.shutter = sht
                fx.blanked = blk
                fx.calibrated_raw_mode = cal_mode
                fx.set_aim_u16(tp, tt, snap=True)

    return results
