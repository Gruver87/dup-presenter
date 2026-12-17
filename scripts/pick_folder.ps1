# Native Windows folder picker (FALLBACK only).
# Prefer the in-dashboard /api/browse-projects modal — this WinForms dialog is owned by
# PowerShell and steals focus away from the Presenter console browser window.
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = "Выбери папку проекта (системный диалог — лучше пользоваться кнопкой в консоли)"
$dialog.ShowNewFolderButton = $false
# Keep dialog above other windows so it does not "vanish" behind the browser / desktop.
$form = New-Object System.Windows.Forms.Form
$form.TopMost = $true
$form.Opacity = 0
$form.ShowInTaskbar = $false
$form.StartPosition = "Manual"
$form.Location = New-Object System.Drawing.Point(-2000, -2000)
$form.Size = New-Object System.Drawing.Size(1, 1)
[void]$form.Show()
$form.Activate()
$result = $dialog.ShowDialog($form)
$form.Close()
$form.Dispose()
if ($result -eq [System.Windows.Forms.DialogResult]::OK) {
    Write-Output $dialog.SelectedPath
}
