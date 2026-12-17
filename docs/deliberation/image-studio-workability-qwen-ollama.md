### Audit Report for DUP Presenter Console Image Studio (Tab 06)

#### 1. Matrix: Feature → API → UI Control → Expected Behavior → Failure Mode

| Feature | API | UI Control | Expected Behavior | Failure Mode |
|---------|-----|------------|-------------------|-------------|
| Gallery Refresh | GET /api/art/gallery | Gallery Refresh | Fetches latest gallery images | HTTP 404, 500 |
| Style Fetch | GET /api/art/styles | None (auto-load) | Fetches available styles | HTTP 404, 500 |
| Status Check | GET /api/art/status | None (auto-load) | Fetches system status | HTTP 404, 500 |
| Image Upload | POST /api/art/upload | Upload/Drop | Uploads image to server | HTTP 400, 401 |
| Image Edit | POST /api/art/edit | Изменить по описанию | Edits image based on description | HTTP 400, 401 |
| Image Compose | POST /api/art/compose | Пересобрать стиль | Composes image style | HTTP 400, 401 |
| Image Save | POST /api/art/save | Сохранить | Saves image to gallery | HTTP 400, 401 |
| Image Delete | POST /api/art/delete | Удалить | Deletes image from gallery | HTTP 400, 401 |
| Image Upscale | POST /api/art/upscale | Сделать чётче | Upscales image | HTTP 400, 401 |
| Image Restyle | POST /api/art/restyle | Собрать в одну (Shift+click refs) | Restyles image | HTTP 400, 401 |
| Stock Search | POST /api/art/stock-search | Stock Search | Searches for stock images | HTTP 400, 401 |
| URL Import | POST /api/art/import-url | None (auto-load) | Imports image from URL | HTTP 400, 401 |

#### 2. CRITICAL Gaps that would break operator workflow

- **Missing API for UI Control**: Изменить по описанию (provider auto|free|pollinations|hf|openai|fal) should have a corresponding API for each provider.
- **Silent Paid Escalate**: Pollinations often returns HTTP 401 without POLLINATIONS_API_KEY, which should be handled gracefully.
- **Wrong Copy**: UI button Сделать чётче should be renamed to "Upscale" for clarity.
- **Touch UX without Shift**: Собрать в одну (Shift+click refs) should be clearly documented and tested for Shift+click functionality.
- **Internet Sidebar Fail-Closed**: Internet sidebar should fail-closed if no internet connection is available.

#### 3. Must-fix before GitHub/PyPI release

- **Add API for Pollinations**: Implement POST /api/art/edit with POLLINATIONS_API_KEY handling.
- **Rename UI Button**: Rename Сделать чётче to "Upscale" in the UI.
- **Document Shift+click**: Add documentation and test cases for Shift+click functionality.
- **Handle HTTP 401**: Gracefully handle HTTP 401 errors for Pollinations and other providers.
- **Fail-Closed Internet Sidebar**: Ensure the Internet sidebar fails-closed if no internet connection is available.

#### 4. Nice-to-have after release

- **Enhance UI Feedback**: Provide better feedback messages for HTTP 400, 401 errors.
- **Add Offline Mode**: Implement a true offline mode for all features.
- **Improve UX**: Enhance the user experience by adding more intuitive UI elements.

#### 5. What NOT to claim

- **No PASS/Soak**: Do not claim PASS or soak testing.
- **No Guaranteed Identity**: Do not guarantee the identity of images or results.
- **Free Not Always Free**: Do not claim that free providers will always be free or available.

### Conclusion

The DUP Presenter Console Image Studio (Tab 06) requires several critical fixes before release to ensure a seamless and reliable user experience. Addressing these issues will prevent workflow disruptions and enhance the overall quality of the product.