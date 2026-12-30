"""What rox plays right now, as Windows shows it on the media keys. rox tells a plugin only about
the plugin's own tracks, and this asks nothing about any other program."""

import json
import os
import subprocess

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$as = [WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and
  $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Wait-Op($op, $type) {
  $task = $as.MakeGenericMethod($type).Invoke($null, @($op))
  if (-not $task.Wait(4000)) { throw 'timeout' }
  $task.Result
}
$m = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
$p = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType = WindowsRuntime]
$s = (Wait-Op $m::RequestAsync() $m).GetSessions() | Where-Object { $_.SourceAppUserModelId -match '(^|[\\/])rox(\.exe)?$' } | Select-Object -First 1
if ($s) {
  $i = Wait-Op $s.TryGetMediaPropertiesAsync() $p
  @{ title = $i.Title; artist = $i.Artist } | ConvertTo-Json -Compress
}
"""


def now():
    """{title, artist} of the song in rox, or None when there is none."""
    if os.name != "nt":
        return None
    shell = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    done = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", SCRIPT], stdin=subprocess.DEVNULL, capture_output=True,
                          timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode:
        raise RuntimeError(done.stderr.decode("utf-8", "replace").strip()[:200] or "powershell failed")
    said = json.loads(done.stdout.decode("utf-8-sig", "replace").strip() or "{}")
    song = {k: str(said.get(k) or "").strip() for k in ("title", "artist")}
    return song if song["title"] else None
