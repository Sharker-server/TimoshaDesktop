# -*- coding: utf-8 -*-
"""
Музыка, которая играет в системе: браузер, Медиаплеер Windows, Spotify, Яндекс Музыка и т.д.

Всё читается через медиа-сессии Windows (то же, что Windows показывает в регуляторе громкости)
встроенным в Windows PowerShell — ничего доустанавливать не нужно, и в exe тоже работает.

 • выбираем ту сессию, которая СЕЙЧАС ИГРАЕТ (а не просто «текущую» — ей часто
   оказывается вкладка браузера на паузе, из-за чего локальная музыка была не видна);
 • команды (пауза, вперёд, назад, перемотка) отправляем прямо в нужную сессию;
 • обложку читаем двумя способами, второй — через DataReader, он надёжнее.
"""
import base64, json, subprocess, sys, threading, time
from i18n import _tr

PS_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
function Emit($o) { [Console]::Out.WriteLine(($o | ConvertTo-Json -Compress)); [Console]::Out.Flush() }
try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $asTaskG = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
    function Await($op, [Type]$t) {
        $task = $asTaskG.MakeGenericMethod($t).Invoke($null, @($op))
        $task.Wait(-1) | Out-Null
        $task.Result
    }
    $null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
    $null = [Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType = WindowsRuntime]
    $null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
    $mgr = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
} catch {
    Emit @{ error = ('init: ' + $_.Exception.Message) }
    exit 1
}
try { $null = [Windows.Media.MediaPlaybackAutoRepeatMode, Windows.Media, ContentType = WindowsRuntime] } catch { }

function Status($s) { try { $s.GetPlaybackInfo().PlaybackStatus.ToString() } catch { '' } }
function Find($app) { @($mgr.GetSessions()) | Where-Object { $_.SourceAppUserModelId -eq $app } | Select-Object -First 1 }
function Pick() {
    $all = @($mgr.GetSessions())
    $playing = @($all | Where-Object { (Status $_) -eq 'Playing' })
    if ($playing.Count -gt 0) {
        $p = $playing | Where-Object { $_.SourceAppUserModelId -eq $script:sel } | Select-Object -First 1
        if ($p) { return $p }
        return $playing[0]
    }
    $p = $all | Where-Object { $_.SourceAppUserModelId -eq $script:sel } | Select-Object -First 1
    if ($p) { return $p }
    return $mgr.GetCurrentSession()
}
function ReadThumb($ref) {
    $rs = Await ($ref.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
    try {
        $ns = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($rs)
        $ms = New-Object System.IO.MemoryStream
        $ns.CopyTo($ms)
        $len = $ms.Length
        $b64 = $null
        if ($len -gt 0) { $b64 = [Convert]::ToBase64String($ms.ToArray()) }
        $ms.Dispose()
        if ($b64) { try { $ns.Dispose(); $rs.Dispose() } catch { }; return $b64 }
    } catch { }
    try {
        $size = [uint32]$rs.Size
        if ($size -eq 0) { return $null }
        $dr = [Windows.Storage.Streams.DataReader]::new($rs.GetInputStreamAt(0))
        $null = Await ($dr.LoadAsync($size)) ([uint32])
        $bytes = New-Object byte[] $size
        $dr.ReadBytes($bytes)
        try { $dr.Dispose() } catch { }
        return [Convert]::ToBase64String($bytes)
    } finally { try { $rs.Dispose() } catch { } }
}

$script:sel = ''
$stdin = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), [System.Text.Encoding]::UTF8)
$cmdTask = $stdin.ReadLineAsync()
$last = ''
$thumbTries = 0
$tick = 0
$gcTick = 0
while ($true) {
    # ---- команды от Тимоши ----
    while ($cmdTask.IsCompleted) {
        $line = $cmdTask.Result
        if ($null -eq $line) { exit 0 }
        $cmdTask = $stdin.ReadLineAsync()
        try {
            $parts = $line.Split("`t")
            $s = $null
            if ($parts.Count -gt 1 -and $parts[1]) { $s = Find $parts[1] }
            if ($null -eq $s) { $s = Pick }
            if ($null -ne $s) {
                $ok = $false
                switch ($parts[0]) {
                    'toggle' { $ok = Await ($s.TryTogglePlayPauseAsync()) ([bool]) }
                    'next'   { $ok = Await ($s.TrySkipNextAsync()) ([bool]) }
                    'prev'   { $ok = Await ($s.TrySkipPreviousAsync()) ([bool]) }
                    'seek'   { $ok = Await ($s.TryChangePlaybackPositionAsync([long]([double]$parts[2] * 10000000))) ([bool]) }
                    'shuffle' { $ok = Await ($s.TryChangeShuffleActiveAsync($parts[2] -eq '1')) ([bool]) }
                    'repeat' { $ok = Await ($s.TryChangeAutoRepeatModeAsync([Windows.Media.MediaPlaybackAutoRepeatMode]$parts[2])) ([bool]) }
                }
                Emit @{ ack = $parts[0]; ok = $ok }
                $tick = 99
            } else {
                Emit @{ ack = $parts[0]; ok = $false }
            }
        } catch { Emit @{ ack = 'error'; ok = $false; cmd_error = $_.Exception.Message } }
    }
    # ---- состояние (примерно раз в 0.7 с, сразу после команды — тут же) ----
    $tick++
    if ($tick -ge 7) {
        $tick = 0
        try {
            $s = Pick
            if ($null -eq $s) {
                Emit @{ title = ''; artist = ''; app = ''; app_id = ''; playing = $false; sessions = 0 }
                $last = ''
            } else {
                $script:sel = $s.SourceAppUserModelId
                $p = Await ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
                $o = @{ title = [string]$p.Title; artist = [string]$p.Artist; album = [string]$p.AlbumTitle;
                        app = [string]$s.SourceAppUserModelId; app_id = [string]$s.SourceAppUserModelId;
                        playing = ((Status $s) -eq 'Playing'); sessions = @($mgr.GetSessions()).Count }
                try {
                    $tl = $s.GetTimelineProperties()
                    $o.pos = [double]$tl.Position.TotalSeconds
                    $o.end = [double]$tl.EndTime.TotalSeconds
                    $o.upd = [double]$tl.LastUpdatedTime.ToUnixTimeMilliseconds()
                    $o.seekable = $s.GetPlaybackInfo().Controls.IsPlaybackPositionEnabled
                } catch { }
                try {
                    $pi = $s.GetPlaybackInfo()
                    $o.can_shuffle = [bool]$pi.Controls.IsShuffleEnabled
                    $o.can_repeat = [bool]$pi.Controls.IsRepeatEnabled
                    if ($null -ne $pi.IsShuffleActive) { $o.shuffle = [bool]$pi.IsShuffleActive }
                    if ($null -ne $pi.AutoRepeatMode) { $o.repeat = $pi.AutoRepeatMode.ToString() }
                } catch { }
                $key = $o.app_id + '|' + $o.title + '|' + $o.artist
                if ($key -ne $last) { $thumbTries = 12; $last = $key; $o.new_track = $true }
                if ($thumbTries -gt 0 -and $null -ne $p.Thumbnail) {
                    try {
                        $b = ReadThumb $p.Thumbnail
                        if ($b) { $o.thumb = $b; $thumbTries = 0 } else { $thumbTries-- }
                    } catch { $thumbTries--; $o.thumb_error = $_.Exception.Message }
                } elseif ($thumbTries -gt 0) { $thumbTries-- }
                Emit $o
            }
        } catch {
            Emit @{ error = $_.Exception.Message }
        }
    }
    # 2.24.1: объекты Windows (сессии, свойства песни) копятся, пока их не соберёт сборщик мусора —
    # раз в ~30 с просим его об этом, чтобы фоновый PowerShell не разрастался часами
    $gcTick++
    if ($gcTick -ge 300) {
        $gcTick = 0
        [System.GC]::Collect(); [System.GC]::WaitForPendingFinalizers(); [System.GC]::Collect()
    }
    Start-Sleep -Milliseconds 100
}
'''

APP_NAMES = {
    "chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "opera": "Opera",
    "yandex": _tr("Яндекс"), "browser": _tr("Браузер"), "spotify": "Spotify", "vlc": "VLC",
    "aimp": "AIMP", "foobar": "foobar2000", "zunemusic": _tr("Медиаплеер"), "zunevideo": _tr("Кино и ТВ"),
    "mediaplayer": _tr("Медиаплеер"), "wmplayer": "Windows Media Player", "music": _tr("Музыка"),
    "telegram": "Telegram", "vk": "VK",
}

VK_NEXT, VK_PREV, VK_PLAY = 0xB0, 0xB1, 0xB3


def nice_app_name(app_id):
    low = (app_id or "").lower()
    for key, name in APP_NAMES.items():
        if key in low:
            return name
    return (app_id or "").split("!")[0].split("\\")[-1].replace(".exe", "")


def _media_key(vk):
    if sys.platform != "win32":
        return
    import ctypes
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, 2, 0)


class Media:
    def __init__(self):
        self.info = {"ready": False, "title": "", "artist": "", "app": "", "app_id": "", "playing": False,
                     "thumb": None, "error": "", "seekable": False}
        self._tl = (0.0, 0.0, 0.0)          # позиция, длина, когда (по нашим часам)
        self._raw_pos = None
        self._hold_until = 0.0              # после перемотки чуть-чуть не верим старой позиции
        self._opt, self._opt_hold = {}, 0.0  # перемешивание/повтор, которые мы только что переключили
        self.proc = None
        self.lock = threading.Lock()

    # ---- запуск чтения (один раз, дальше процесс живёт в фоне) ----
    def ensure_running(self):
        if sys.platform != "win32":
            self.info.update(ready=True, error=_tr("работает только в Windows"))
            return
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                return
            cmd = base64.b64encode(PS_SCRIPT.encode("utf-16-le")).decode()
            try:
                self.proc = subprocess.Popen(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                     "-EncodedCommand", cmd],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.PIPE,
                    creationflags=0x08000000)          # CREATE_NO_WINDOW
            except Exception as e:
                self.info.update(ready=True, error=_tr("не запустился PowerShell: %s") % e)
                return
            threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
            threading.Thread(target=self._read_err, args=(self.proc,), daemon=True).start()

    def _read(self, proc):
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").strip().lstrip("﻿")
            if not line.startswith("{"):
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            if "ack" in d:
                continue
            if "error" in d and "title" not in d:
                self.info.update(ready=True, error=d["error"])
                continue
            thumb = self.info.get("thumb")
            if d.get("new_track"):
                thumb = None
            if d.get("thumb"):
                try:
                    thumb = base64.b64decode(d["thumb"])
                except Exception:
                    pass
            self.info = {"ready": True, "error": "", "title": d.get("title", ""), "artist": d.get("artist", ""),
                         "album": d.get("album", ""), "app": nice_app_name(d.get("app", "")),
                         "app_id": d.get("app_id", ""), "playing": bool(d.get("playing")),
                         "thumb": thumb, "seekable": bool(d.get("seekable", True)),
                         "can_shuffle": bool(d.get("can_shuffle")), "can_repeat": bool(d.get("can_repeat")),
                         "shuffle": bool(d.get("shuffle")),
                         "repeat": {"Track": "one", "List": "all"}.get(d.get("repeat"), "off")}
            if time.time() < self._opt_hold:              # только что переключили — не верим старому
                self.info.update(self._opt)
            self._timeline(d)
        if not self.info.get("ready") or not self.info.get("error"):
            self.info.update(ready=True, error=self.info.get("error") or _tr("чтение песни остановилось"))

    def _timeline(self, d):
        if time.time() < self._hold_until:
            return
        end = float(d.get("end") or 0)
        pos = float(d.get("pos") or 0)
        now = time.time()
        if end <= 1:
            self._tl = (0.0, 0.0, now)
            return
        upd = float(d.get("upd") or 0) / 1000.0
        age = now - upd
        if 0 <= age < end + 5:
            # плеер сообщил, когда обновил позицию — досчитываем от того момента
            self._tl = (pos, end, upd)
        elif pos != self._raw_pos:
            self._tl = (pos, end, now)
        self._raw_pos = pos

    def position(self):
        """(текущая позиция, длина трека) в секундах; длина 0 — плеер время не сообщает."""
        pos, end, at = self._tl
        if end <= 1:
            return 0.0, 0.0
        if self.info.get("playing"):
            pos += time.time() - at
        return min(pos, end), end

    def _read_err(self, proc):
        err = proc.stderr.read().decode("utf-8", "replace").strip()
        if err:
            self.info.update(ready=True, error=err.splitlines()[-1][:160])

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()

    # ---- команды ----
    def _send(self, *parts):
        p = self.proc
        if p is None or p.poll() is not None or p.stdin is None:
            return False
        try:
            p.stdin.write(("\t".join(str(x) for x in parts) + "\n").encode("utf-8"))
            p.stdin.flush()
            return True
        except OSError:
            return False

    def play_pause(self):
        if not self._send("toggle", self.info.get("app_id", "")):
            _media_key(VK_PLAY)
        self.info["playing"] = not self.info.get("playing")
        pos, end = self.position()
        self._tl = (pos, end, time.time())

    def next(self):
        if not self._send("next", self.info.get("app_id", "")):
            _media_key(VK_NEXT)

    def prev(self):
        if not self._send("prev", self.info.get("app_id", "")):
            _media_key(VK_PREV)

    def seek(self, sec):
        pos, end = self.position()
        if end <= 1:
            return
        sec = max(0.0, min(end - 0.5, sec))
        if self._send("seek", self.info.get("app_id", ""), "%.2f" % sec):
            self._tl = (sec, end, time.time())          # сразу показываем новую позицию
            self._hold_until = time.time() + 1.5

    def set_shuffle(self, on):
        if self._send("shuffle", self.info.get("app_id", ""), "1" if on else "0"):
            self.info["shuffle"] = bool(on)
            self._opt, self._opt_hold = {"shuffle": bool(on)}, time.time() + 2.0

    def cycle_repeat(self):
        mode = {"off": "all", "all": "one", "one": "off"}[self.info.get("repeat", "off")]
        win = {"off": "None", "all": "List", "one": "Track"}[mode]
        if self._send("repeat", self.info.get("app_id", ""), win):
            self.info["repeat"] = mode
            self._opt, self._opt_hold = {"repeat": mode}, time.time() + 2.0
        return mode
