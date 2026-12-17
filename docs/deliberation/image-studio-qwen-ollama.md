### 1. Top-Project Patterns Mapped to Presenter

#### Canva
- **Drag-and-Drop Interface**: Allow users to upload dashboard screenshots easily.
- **Pre-made Templates**: Provide stock images and brand look presets.
- **Real-time Preview**: Show before/after restyling in real-time.
- **Collaboration Features**: Enable sharing and saving to public/uploads.

#### Figma
- **Layered Design**: Allow users to adjust restyling parameters precisely.
- **Version Control**: Enable users to revert to previous versions of their designs.
- **Customizable UI**: Provide a flexible interface for users to adjust settings.

#### Midjourney-lite UX
- **Guided Workflow**: Provide a step-by-step guide for users to follow.
- **AI Assistance**: Use AI to suggest restyling options and improve the design.
- **Feedback Loop**: Allow users to provide feedback on the AI suggestions.

### 2. Minimal P0 API+UI Checklist to Ship This Week

#### API
- **/api/art/restyle**: Implement local and cloud restyling options.
- **/api/broll/search**: Ensure stock image search functionality works.
- **/api/upload**: Allow users to upload dashboard screenshots.
- **/api/save**: Enable saving restyled images to public/uploads.

#### UI
- **Dashboard Upload**: Create a simple interface for uploading dashboard screenshots.
- **Restyling Options**: Provide a selection of restyling presets.
- **Real-time Preview**: Implement a preview pane for before/after restyling.
- **Internet Toggle**: Ensure the sidebar toggle works for stock image selection.
- **Save and Share**: Add functionality to save and share restyled images.

### 3. Security Considerations

- **URL Import Allowlist**: Restrict image imports to a predefined list of trusted URLs.
- **Size Limits**: Enforce strict size limits on uploaded images to prevent abuse.
- **Offline Only Mode**: Ensure the system fails gracefully when offline, without silent cloud dependencies.

### 4. What NOT to Promise

- **Full Photoshop**: Do not promise advanced Photoshop-level features or capabilities.
- **Real-time Cloud Processing**: Do not promise real-time cloud processing when the internet is off.
- **Complex Layering**: Do not promise complex layering and editing features like those found in professional design software.