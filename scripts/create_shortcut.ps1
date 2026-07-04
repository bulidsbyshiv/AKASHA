$ws = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$shortcutPath = Join-Path $desktop "AKASHA.lnk"
$s = $ws.CreateShortcut($shortcutPath)
$s.TargetPath = "C:\Users\Admin\OneDrive\Documents\akasha\scripts\launch_akasha.bat"
$s.WorkingDirectory = "C:\Users\Admin\OneDrive\Documents\akasha"
$s.Description = "AKASHA - The only AI that tells you the truth"
$s.WindowStyle = 7
$s.IconLocation = "C:\Users\Admin\OneDrive\Documents\akasha\extras\akasha_v3.ico"
$s.Save()
Write-Host "Desktop shortcut created at: $shortcutPath"
