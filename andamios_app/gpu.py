"""Preferencia de GPU de alto rendimiento.

- Linux con NVIDIA PRIME (portátiles híbridos): si existe `nvidia-smi`, se
  activan las variables de entorno de "render offload" para ESTE proceso.
  No cambia nada del sistema.
- Windows: a petición del usuario (menú Opciones), se guarda la preferencia en
  `HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences` para el ejecutable,
  igual que hace Configuración > Pantalla > Gráficos.
"""

from __future__ import annotations

import os
import shutil
import sys


def apply_linux_prime_offload() -> bool:
    if not sys.platform.startswith("linux"):
        return False
    if os.environ.get("ANDAMIOS_NO_PRIME"):
        return False
    if shutil.which("nvidia-smi") is None:
        return False
    os.environ.setdefault("__NV_PRIME_RENDER_OFFLOAD", "1")
    os.environ.setdefault("__GLX_VENDOR_LIBRARY_NAME", "nvidia")
    return True


def prefer_high_performance_gpu_windows(exe: str | None = None) -> str:
    import winreg
    exe = os.path.abspath(exe or sys.executable)
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\DirectX\UserGpuPreferences")
    try:
        winreg.SetValueEx(key, exe, 0, winreg.REG_SZ, "GpuPreference=2;")
    finally:
        winreg.CloseKey(key)
    return exe
