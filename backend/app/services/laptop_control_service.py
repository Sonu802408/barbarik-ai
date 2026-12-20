import base64
import json
import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.exceptions import ValidationError

ALLOWED_APPS: Dict[str, List[str]] = {
    "notepad": ["notepad.exe"],
    "calc": ["calc.exe"],
    "calculator": ["calc.exe"],
    "paint": ["mspaint.exe"],
    "mspaint": ["mspaint.exe"],
    "explorer": ["explorer.exe"],
    "files": ["explorer.exe"],
    "chrome": ["cmd", "/c", "start", "", "chrome"],
    "edge": ["cmd", "/c", "start", "", "msedge"],
    "msedge": ["cmd", "/c", "start", "", "msedge"],
    "code": ["cmd", "/c", "start", "", "code"],
    "vscode": ["cmd", "/c", "start", "", "code"],
    "taskmgr": ["taskmgr.exe"],
    "task_manager": ["taskmgr.exe"],
    "settings": ["cmd", "/c", "start", "", "ms-settings:"],
    "wifi_settings": ["cmd", "/c", "start", "", "ms-settings:network-wifi"],
    "bluetooth_settings": ["cmd", "/c", "start", "", "ms-settings:bluetooth"],
    "display_settings": ["cmd", "/c", "start", "", "ms-settings:display"],
    "sound_settings": ["cmd", "/c", "start", "", "ms-settings:sound"],
    "battery_settings": ["cmd", "/c", "start", "", "ms-settings:batterysaver"],
}


def _run_powershell(script: str, timeout: int = 12) -> str:
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "PowerShell command failed").strip()
        raise ValidationError(err[:300])
    return (proc.stdout or "").strip()


class LaptopControlService:
    """Safe Windows laptop inspection, settings adjustment, app launcher, and screen capture."""

    @staticmethod
    def _is_windows() -> bool:
        return os.name == "nt"

    @staticmethod
    def execute(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        act = (action or "").strip().lower()
        cfg = dict(params or {})

        if not act:
            raise ValidationError("laptop_control action is required.")

        if not LaptopControlService._is_windows():
            return {
                "bridge_required": True,
                "command": {"action": act, "params": cfg},
                "host_platform": platform.system(),
                "message": "Queued for Boss's Windows Local PC Agent bridge (127.0.0.1:8765).",
            }

        if act == "system_info":
            return LaptopControlService._get_system_info()
        if act == "list_processes":
            return LaptopControlService._list_processes(int(cfg.get("limit") or 15))
        if act == "list_directory":
            return LaptopControlService._list_directory(str(cfg.get("path") or ""))
        if act == "open_app":
            return LaptopControlService._open_app(str(cfg.get("target") or cfg.get("app") or ""))
        if act == "set_volume":
            return LaptopControlService._set_volume(
                level=cfg.get("level"),
                mute=cfg.get("mute"),
            )
        if act == "set_brightness":
            return LaptopControlService._set_brightness(int(cfg.get("level") if cfg.get("level") is not None else 70))
        if act == "screenshot":
            return LaptopControlService._take_screenshot()
        if act == "lock_screen":
            subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
            return {"action": "lock_screen", "ok": True, "message": "Laptop screen locked."}

        raise ValidationError(
            "Unsupported laptop_control action. Use: system_info, list_processes, list_directory, open_app, set_volume, set_brightness, screenshot, lock_screen."
        )

    @staticmethod
    def _get_system_info() -> Dict[str, Any]:
        import ctypes
        import getpass
        import string

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [
                ("ACLineStatus", ctypes.c_byte),
                ("BatteryFlag", ctypes.c_byte),
                ("BatteryLifePercent", ctypes.c_byte),
                ("SystemStatusFlag", ctypes.c_byte),
                ("BatteryLifeTime", ctypes.c_ulong),
                ("BatteryFullLifeTime", ctypes.c_ulong),
            ]

        mem = MEMORYSTATUSEX()
        mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))  # type: ignore[attr-defined]
        ram_total_gb = round(mem.ullTotalPhys / (1024 ** 3), 2)
        ram_used_gb = round((mem.ullTotalPhys - mem.ullAvailPhys) / (1024 ** 3), 2)

        pwr = SYSTEM_POWER_STATUS()
        ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(pwr))  # type: ignore[attr-defined]
        battery_pct = None if pwr.BatteryLifePercent == 255 else int(pwr.BatteryLifePercent)
        battery_charging = None if pwr.ACLineStatus == 255 else bool(pwr.ACLineStatus == 1)

        disks: List[Dict[str, Any]] = []
        for letter in string.ascii_uppercase:
            drive_path = f"{letter}:\\"
            if os.path.exists(drive_path):
                try:
                    usage = shutil.disk_usage(drive_path)
                    if usage.total > 0:
                        disks.append(
                            {
                                "drive": f"{letter}:",
                                "free_gb": round(usage.free / (1024 ** 3), 2),
                                "total_gb": round(usage.total / (1024 ** 3), 2),
                            }
                        )
                except OSError:
                    pass

        cpu_load = None
        wifi_ssid = None
        try:
            ps = (
                "$cpu = (Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue | Select-Object -First 1); "
                "$wifi = (netsh wlan show interfaces 2>$null | Select-String '^\\s*SSID\\s*:' | ForEach-Object { ($_ -split ':', 2)[1].Trim() } | Select-Object -First 1); "
                "@{ cpu_load_percent = if ($cpu) { $cpu.LoadPercentage } else { $null }; wifi_ssid = if ($wifi) { [string]$wifi } else { $null } } | ConvertTo-Json -Compress"
            )
            raw = _run_powershell(ps, timeout=6)
            if raw:
                extra = json.loads(raw)
                cpu_load = extra.get("cpu_load_percent")
                wifi_ssid = extra.get("wifi_ssid") if isinstance(extra.get("wifi_ssid"), str) else None
        except Exception:
            pass

        return {
            "action": "system_info",
            "ok": True,
            "hostname": platform.node(),
            "username": getpass.getuser(),
            "os": f"{platform.system()} {platform.release()}",
            "cpu_load_percent": cpu_load,
            "ram_total_gb": ram_total_gb,
            "ram_used_gb": ram_used_gb,
            "ram_load_percent": int(mem.dwMemoryLoad),
            "battery_percent": battery_pct,
            "battery_charging": battery_charging,
            "wifi_ssid": wifi_ssid,
            "disks": disks,
        }

    @staticmethod
    def _list_processes(limit: int = 15) -> Dict[str, Any]:
        lim = max(1, min(limit, 30))
        ps = (
            f"Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First {lim} "
            "| ForEach-Object { @{ name = $_.ProcessName; pid = $_.Id; memory_mb = [math]::Round($_.WorkingSet64 / 1MB, 1) } } "
            "| ConvertTo-Json -Compress"
        )
        raw = _run_powershell(ps, timeout=10)
        parsed = json.loads(raw) if raw else []
        if isinstance(parsed, dict):
            parsed = [parsed]
        return {"action": "list_processes", "ok": True, "processes": parsed}

    @staticmethod
    def _list_directory(raw_path: str) -> Dict[str, Any]:
        home = Path.home()
        aliases = {
            "": home / "Desktop",
            "desktop": home / "Desktop",
            "documents": home / "Documents",
            "downloads": home / "Downloads",
            "pictures": home / "Pictures",
            "home": home,
        }
        cleaned = raw_path.strip()
        target = aliases.get(cleaned.lower(), Path(cleaned))
        resolved = target.resolve()
        lower_str = str(resolved).lower()
        if lower_str.startswith(("c:\\windows", "c:\\programdata\\microsoft")):
            raise ValidationError("Protected Windows system directory cannot be modified.")
        if not resolved.exists() or not resolved.is_dir():
            raise ValidationError(f"Folder not found: {resolved}")

        entries: List[Dict[str, Any]] = []
        for item in sorted(resolved.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:60]:
            entries.append(
                {
                    "name": item.name,
                    "type": "dir" if item.is_dir() else "file",
                    "size_bytes": item.stat().st_size if item.is_file() else 0,
                }
            )
        return {"action": "list_directory", "ok": True, "path": str(resolved), "entries": entries}

    @staticmethod
    def _open_app(target: str) -> Dict[str, Any]:
        cleaned = target.strip()
        if not cleaned:
            raise ValidationError("Specify an app name, settings page, or https:// URL to open.")
        key = cleaned.lower()
        if key in ALLOWED_APPS:
            subprocess.Popen(ALLOWED_APPS[key])
            return {"action": "open_app", "ok": True, "launched": key}
        if key.startswith(("http://", "https://")):
            subprocess.Popen(["cmd", "/c", "start", "", cleaned])
            return {"action": "open_app", "ok": True, "launched": cleaned}
        p = Path(cleaned)
        if p.exists():
            os.startfile(str(p))  # type: ignore[attr-defined]
            return {"action": "open_app", "ok": True, "launched": str(p)}
        raise ValidationError(
            f"Unsupported or unknown app '{cleaned}'. Allowed apps: {', '.join(sorted(ALLOWED_APPS.keys()))}, existing local path, or http/https URL."
        )

    @staticmethod
    def _set_volume(level: Any = None, mute: Any = None) -> Dict[str, Any]:
        target_level = None
        if level is not None:
            target_level = max(0, min(100, int(level)))
        mute_cmd = ""
        if mute is not None:
            mute_cmd = f"[Audio]::Mute = ${'true' if bool(mute) else 'false'};"
        vol_cmd = f"[Audio]::Volume = {target_level / 100.0:.2f};" if target_level is not None else ""
        ps = f"""
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IAudioEndpointVolume {{
  int _0(); int _1(); int _2(); int _3();
  int SetMasterVolumeLevelScalar(float fLevel, Guid pguidEventContext);
  int _5();
  int GetMasterVolumeLevelScalar(out float pfLevel);
  int _7(); int _8(); int _9(); int _10();
  int SetMute([MarshalAs(UnmanagedType.Bool)] bool bMute, Guid pguidEventContext);
  int GetMute(out bool pbMute);
}}
[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDevice {{ int Activate(ref Guid iid, int dwClsCtx, IntPtr pActivationParams, [MarshalAs(UnmanagedType.IUnknown)] out object ppInterface); }}
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDeviceEnumerator {{ int _0(); int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice ppEndpoint); }}
[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class MMDeviceEnumeratorComObject {{}}
public class Audio {{
  static IAudioEndpointVolume Vol() {{
    var enumerator = new MMDeviceEnumeratorComObject() as IMMDeviceEnumerator;
    IMMDevice dev; enumerator.GetDefaultAudioEndpoint(0, 1, out dev);
    Guid iid = typeof(IAudioEndpointVolume).GUID; object epv;
    dev.Activate(ref iid, 23, IntPtr.Zero, out epv);
    return (IAudioEndpointVolume)epv;
  }}
  public static float Volume {{
    get {{ float v; Vol().GetMasterVolumeLevelScalar(out v); return v; }}
    set {{ Vol().SetMasterVolumeLevelScalar(value, Guid.Empty); }}
  }}
  public static bool Mute {{
    get {{ bool m; Vol().GetMute(out m); return m; }}
    set {{ Vol().SetMute(value, Guid.Empty); }}
  }}
}}
'@
{vol_cmd}
{mute_cmd}
@{{ volume_percent = [math]::Round([Audio]::Volume * 100); muted = [Audio]::Mute }} | ConvertTo-Json -Compress
"""
        raw = _run_powershell(ps, timeout=12)
        res = json.loads(raw) if raw else {}
        return {"action": "set_volume", "ok": True, **res}

    @staticmethod
    def _set_brightness(level: int) -> Dict[str, Any]:
        clamped = max(5, min(100, int(level)))
        ps = (
            f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {clamped}); "
            f"@{{ brightness_percent = {clamped} }} | ConvertTo-Json -Compress"
        )
        raw = _run_powershell(ps, timeout=10)
        res = json.loads(raw) if raw else {"brightness_percent": clamped}
        return {"action": "set_brightness", "ok": True, **res}

    @staticmethod
    def _take_screenshot() -> Dict[str, Any]:
        tmp = Path(tempfile.gettempdir()) / "barbarik_screen_capture.png"
        ps = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
$bmp.Save('{str(tmp).replace("'", "''")}', [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose()
$bmp.Dispose()
@{{ width = $bounds.Width; height = $bounds.Height }} | ConvertTo-Json -Compress
"""
        raw = _run_powershell(ps, timeout=12)
        meta = json.loads(raw) if raw else {}
        b64 = base64.b64encode(tmp.read_bytes()).decode("ascii")
        return {
            "action": "screenshot",
            "ok": True,
            "width": meta.get("width"),
            "height": meta.get("height"),
            "image_base64": b64,
            "mime_type": "image/png",
        }
