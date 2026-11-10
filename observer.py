"""Windows observation is invoked only after an explicit user opt-in."""
import asyncio
import csv
import ctypes
import os
import subprocess


def titles_and_processes():
    if os.name != 'nt':
        return [], []
    from ctypes import wintypes
    titles = []
    user32 = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.EnumWindows.argtypes = [callback, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    @callback
    def visit(hwnd, lparam):
        if user32.IsWindowVisible(hwnd):
            length = min(user32.GetWindowTextLengthW(hwnd), 300)
            if length:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if buf.value.strip():
                    titles.append(buf.value.strip())
        return True
    user32.EnumWindows(visit, 0)
    exe = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'tasklist.exe')
    processes = []
    try:
        output = subprocess.run([exe, '/FO', 'CSV', '/NH'], capture_output=True, text=True,
                                errors='replace', timeout=5, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if output.returncode == 0:
            processes = sorted({row[0][:100] for row in csv.reader(output.stdout.splitlines()) if row})
    except (OSError, subprocess.SubprocessError):
        pass
    return titles[:80], processes[:150]


async def media_snapshot():
    """Windows GSMTC metadata if the optional winrt package is installed."""
    try:
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
        manager = await Manager.request_async()
        session = manager.get_current_session()
        if not session:
            return None
        props = await session.try_get_media_properties_async()
        timeline = session.get_timeline_properties()
        playback = session.get_playback_info()
        def seconds(value):
            return max(0, int(value.total_seconds())) if hasattr(value, 'total_seconds') else None
        if props is None:
            return None
        return {'title': str(props.title or '')[:200], 'artist': str(props.artist or '')[:200],
                'album': str(props.album_title or '')[:200],
                'position': seconds(timeline.position), 'duration': seconds(timeline.end_time),
                'status': str(playback.playback_status),
                'source': str(session.source_app_user_model_id or '')[:200]}
    except (ImportError, OSError, RuntimeError, AttributeError):
        return None


def snapshot():
    titles, processes = titles_and_processes()
    media = None
    if os.name == 'nt':
        try:
            media = asyncio.run(media_snapshot())
        except Exception:
            # The optional media API is not supported by every Windows build/player.
            media = None
    return {'titles': titles, 'processes': processes, 'media': media}
