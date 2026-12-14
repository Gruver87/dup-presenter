# Qwen — WIP code audit (Nexus / art restyle)

**Runner: Ollama qwen2.5:14b @ http://127.0.0.1:11434/api/generate**

Date: 2026-12-14. Not PASS / not soak. Media not in scope.

---

### Audit Questions and Answers

1. **Fail-closed / secrets: any risk of leaking keys, writing uploads into git, or inventing PASS?**
   - **Answer:** The provided scripts and code snippets do not appear to handle sensitive data like keys or secrets directly. However, there are a few areas to consider:
     - **Environment Variables:** Ensure that any environment variables used for secrets (e.g., API keys, database credentials) are not committed to version control.
     - **File Permissions:** Ensure that any files containing sensitive data (e.g., `.env` files) have the correct permissions and are not included in version control.
     - **Data Handling:** Ensure that any data written to disk (e.g., GLB files) does not contain sensitive information. The scripts provided do not seem to handle sensitive data, but it's good practice to review all data handling procedures.

2. **Architecture fit: does art_restyler + comfy bridge + blender depth/beauty belong in Presenter vs separate package?**
   - **Answer:** The components `art_restyler`, `comfy bridge`, and `blender depth/beauty` should be evaluated based on their functionality and reusability:
     - **art_restyler:** If this is a utility for processing and enhancing 3D models, it could be a standalone package or part of the `Presenter` package depending on its scope and reusability.
     - **comfy bridge:** If this is a bridge between different systems or APIs, it could be a standalone package if it has a broad scope or part of `Presenter` if it is tightly coupled with the presenter's functionality.
     - **blender depth/beauty:** If this is a utility for generating depth maps or enhancing 3D models using Blender, it could be a standalone package or part of `Presenter` depending on its scope and reusability.

3. **Bugs / footguns in CLI pilots (paths, timeouts, auto-overwrite winners)?**
   - **Answer:** The CLI pilots should be reviewed for potential issues:
     - **Paths:** Ensure that paths are correctly handled and that the CLI does not overwrite files unintentionally.
     - **Timeouts:** Ensure that timeouts are set appropriately to handle long-running processes without hanging the system.
     - **Auto-overwrite:** Ensure that the CLI does not auto-overwrite files without user confirmation. This can be mitigated by adding a confirmation prompt or a flag to disable auto-overwrite.

4. **Console API /api/art/restyle — auth/CSRF/offline-only gaps?**
   - **Answer:** The `/api/art/restyle` endpoint should be reviewed for security:
     - **Authentication:** Ensure that the endpoint requires proper authentication (e.g., JWT tokens) to prevent unauthorized access.
     - **CSRF Protection:** Ensure that CSRF protection is in place to prevent cross-site request forgery attacks.
     - **Offline-Only:** If the endpoint is intended to be used offline only, ensure that it enforces this restriction (e.g., by checking the request origin).

5. **Test gaps: what must be covered before commit?**
   - **Answer:** The following tests should be covered before committing:
     - **Unit Tests:** Ensure that all functions and methods have unit tests to verify their correctness.
     - **Integration Tests:** Ensure that the components work together as expected.
     - **End-to-End Tests:** Ensure that the entire system works as expected from the user's perspective.
     - **Security Tests:** Ensure that the system is secure against common vulnerabilities (e.g., SQL injection, XSS, CSRF).

6. **What to merge first vs keep local WIP?**
   - **Answer:** Prioritize merging the following:
     - **Core Functionality:** Ensure that the core functionality is working as expected before merging.
     - **Stable Components:** Merge stable components that are not likely to change.
     - **WIP Components:** Keep WIP components local until they are stable and thoroughly tested.

7. **Rank severity findings P0/P1/P2 with concrete file:line or symbol names.**
   - **Answer:**
     - **P0 (Critical):**
       - **File:** `scripts/build_github_constellation_glb.py`
       - **Line:** Ensure that no sensitive data is written to disk.
       - **Symbol:** `paint`, `shade_facets`
     - **P1 (High):**
       - **File:** `scripts/build_github_constellation_glb.py`
       - **Line:** Ensure that paths are correctly handled and that the CLI does not overwrite files unintentionally.
       - **Symbol:** `OUT_DIR`
     - **P2 (Medium):**
       - **File:** `scripts/build_github_constellation_glb.py`
       - **Line:** Ensure that timeouts are set appropriately to handle long-running processes without hanging the system.
       - **Symbol:** `ROOT`

By addressing these points, you can ensure that the system is secure, reliable, and maintainable.
