# Console Dashboard Full Audit

## Confirmed User Bug

- "Browse folder…" (`#pickBtn` → `POST /api/pick-folder` → `scripts/pick_folder.ps1` WinForms `FolderBrowserDialog`) opens a **native Windows dialog owned by PowerShell**, not the browser window. Focus jumps away from the dashboard (often feels like jumping to the desktop). Absolute paths are required for `POST /api/generate` local folder analysis.

## Audit Results

### Root Cause of Folder Picker Desktop/Focus Jump

- **Root cause (confirmed)**: The current implementation uses PowerShell's `FolderBrowserDialog` to open a native Windows dialog for folder selection. This dialog is not integrated with the web application and causes the focus to shift away from the browser window, leading to a poor user experience.

### Recommended Fix

- **Recommended fix**: Implement a folder picker within the web application itself, specifically under the `D:\DUP_Projects` directory. This can be achieved using a JavaScript-based folder picker library or a custom solution. If the in-dashboard picker is not sufficient, a fallback to a native dialog can be provided with the `TopMost` property set to ensure the dialog remains on top of other windows.

### Other Console UX Bugs / Risks

- **Fetch without CSRF**: The current implementation lacks CSRF protection for API requests, which can be a security risk.
- **Blocking POST while dialog open**: The folder picker dialog blocks the UI, making the application unresponsive until the dialog is closed.
- **Frozen UI**: The UI may freeze during file operations or long-running processes, leading to a poor user experience.
- **Missing loading states**: There are no loading states or progress indicators for long-running operations, which can confuse users.
- **i18n gaps**: The current implementation lacks proper internationalization, which can be an issue for non-English users.
- **File inputs vs path needs**: The current implementation requires absolute paths, which can be inconvenient for users who prefer to use file inputs.
- **Media Hub**: The dashboard may lack a dedicated media hub for managing media files, which can be a significant feature for content creators.
- **Tabs**: The dashboard may lack tabbed interfaces for managing multiple projects or tasks simultaneously.
- **Error handling**: The current implementation lacks robust error handling, which can lead to unexpected behavior or crashes.

### Priority Fix List

- **P0**: Implement CSRF protection for API requests.
- **P1**: Integrate a folder picker within the web application.
- **P1**: Add loading states and progress indicators for long-running operations.
- **P2**: Improve internationalization and localization.
- **P2**: Implement a media hub for managing media files.
- **P2**: Add tabbed interfaces for managing multiple projects or tasks.
- **P2**: Enhance error handling and provide better user feedback.

### Test Plan for Windows Edge/Chrome Localhost

1. **Setup Environment**:
   - Ensure the local web server is running at `http://localhost:8790`.
   - Verify that the necessary scripts and routes are correctly configured.

2. **Test Folder Picker**:
   - Click the "Browse folder…" button and ensure that the folder picker opens within the web application.
   - Test the fallback native dialog with the `TopMost` property set.
   - Verify that the selected folder path is correctly populated in the input field.

3. **Test CSRF Protection**:
   - Attempt to make unauthorized API requests and ensure that the server responds with appropriate error messages.

4. **Test Loading States**:
   - Simulate long-running operations and verify that loading states are displayed correctly.

5. **Test Internationalization**:
   - Change the language settings and verify that the UI updates accordingly.

6. **Test Media Hub**:
   - Add and manage media files through the media hub and ensure that all operations work as expected.

7. **Test Tabs**:
   - Open multiple tabs and manage projects or tasks simultaneously, ensuring that the UI remains responsive.

8. **Test Error Handling**:
   - Introduce errors in the system and verify that the user receives clear and helpful error messages.

## Code Excerpts

### scripts/pick_folder.ps1
```powershell
# Opens a standard Windows folder picker and prints the chosen path (empty if cancelled).
# Used by launcher 09 so the user selects the project folder instead of typing a path.
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = "Выбери папку проекта для ролика"
$dialog.ShowNewFolderButton = $false
if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
    Write-Output $dialog.SelectedPath
}
```

### scripts/console_static/console_app.js (pickBtn)
```javascript
/* theme/density controlled by sidebar segs (setUiTheme / setUiDensity) */

$("folderInput").oninput = () => {
  const v = $("folderInput").value.trim().replace(/[\\/]+$/, "");
  if (!v) return;
  const tail = v.split(/[\\/]/).pop().replace(/\.git$/i, "");
  if (tail && !$("slugInput").dataset.manual) {
    $("slugInput").value = tail.replace(/[^A-Za-z0-9_-]/g, "-").slice(0, 64);
  }
};
$("slugInput").oninput = () => { $("slugInput").dataset.manual = $("slugInput").value.trim() ? "1" : ""; };

$("pickBtn").onclick = async () => {
  const r = await fetch("/api/pick-folder", { method: "POST", body: "{}" });
  const d = await r.json();
  if (d.ok && d.path) {
    $("folderInput").value = d.path;
    const base = d.path.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || "project";
    if (!$("slugInput").dataset.manual) {
      $("slugInput").value = base.replace(/[^A-Za-z0-9_-]/g, "-").slice(0, 64);
    }
  }
};

$("genBtn").onclick = async () => {
  $("genMsg").textContent = "...";
  const r = await fetch("/api/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      folder: $("folderInput").value.trim(),
      slug: $("slugInput").value.trim(),
      slides: Number($("slidesInput").value || 6),
      provider: $("providerSelect").value,
      model: $("modelSelect").value,
      lang: $("langSelect").value,
      speaker: $("newSpeakerSelect").value,
      theme: $("newThemeSelect").value,
      aspect: $("newAspectSelect").value,
      voice_mode: $("newVoiceModeSelect").value,
```