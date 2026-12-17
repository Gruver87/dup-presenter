### DUP Presenter Image Studio: Editing an Existing Local PNG

#### 1. Free / Freemium Edit Backends (Ranked by Priority)
1. **Hugging Face Spaces (img2img)**
   - **Pros:** Supports img2img editing with local file uploads.
   - **Cons:** Limited free quota, might require a paid plan for extensive use.
2. **Fal Kontext (Free Plan)**
   - **Pros:** Supports img2img editing with local file uploads, paid plan available.
   - **Cons:** Free plan has limitations.
3. **OpenAI DALL-E (images/edits)**
   - **Pros:** Supports img2img editing with local file uploads.
   - **Cons:** Requires API key, limited free quota.
4. **Pollinations (T2I Edits)**
   - **Pros:** Supports img2img editing with local file uploads.
   - **Cons:** Currently experiencing issues with input image handling.

#### 2. Concrete API Shapes
- **Pollinations multipart edits**
  - **Endpoint:** `POST /edit`
  - **Request Body:** Multipart form data with `image` (file) and `prompt` (text).
- **OpenAI images/edits**
  - **Endpoint:** `POST /images/edits`
  - **Request Body:** JSON with `image` (data URI) and `prompt` (text).
- **Hugging Face Spaces (img2img)**
  - **Endpoint:** `POST /img2img`
  - **Request Body:** JSON with `image` (data URI) and `prompt` (text).
- **Fal Kontext (Free Plan)**
  - **Endpoint:** `POST /img2img`
  - **Request Body:** JSON with `image` (data URI) and `prompt` (text).

#### 3. UX Design
- **Save / Delete Gallery**
  - Users can save edited images to a local gallery and delete them as needed.
- **Provider Picker**
  - Auto-selects the best free provider, but allows users to choose between free and paid options.
- **Russian Instruction Field**
  - A text field for users to input instructions in Russian, such as "change background to blue, add sword in hands."

#### 4. Security Considerations
- **Uploads Allowlist**
  - Only allow `.png` files to be uploaded to prevent malicious file types.
- **Delete Path Traversal**
  - Ensure that delete operations do not allow path traversal attacks.
- **Offline Only**
  - The application should function without internet access, relying on local resources.

#### 5. What NOT to Promise
- **No Performance Guarantees**
  - Do not promise real-time or high-performance editing capabilities.
- **No Pass/Fail Claims**
  - Do not guarantee that the edit will be successful or look a certain way.
- **No Soak Claims**
  - Do not promise continuous use without limitations or interruptions.

By following these guidelines, DUP Presenter Image Studio can provide a robust and secure editing experience for users, focusing on free and freemium options first.