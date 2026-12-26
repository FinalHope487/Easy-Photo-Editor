# Easy Photo Editor

English | [繁體中文](README.zh-TW.md)

Because many photo editing tools on the market require paid subscriptions, are filled with ads, or are limited to web interfaces that are painful to use on slow connections, I created this simple offline photo editor.

This is a feature-rich, web-based photo editor implemented using frontend technologies (HTML/CSS/JavaScript). It supports a variety of common image processing features, drawing tools, and batch processing.

## Get Started

- **In your browser**: open [Easy Photo Editor](https://finalhope487.github.io/Easy-Photo-Editor/). Nothing to install; also works on phones and tablets.
- **On Windows**: download the `.exe` from [Releases](https://github.com/FinalHope487/Easy-Photo-Editor/releases/latest) and run it.

## Main Features & Highlights

### 1. Image Import & Export

- **Multiple Import Methods**: Supports clicking to open files, Drag & Drop, and pasting from the clipboard (Ctrl+V).
- **Image Saving**: Edited results can be exported as PNG, JPEG, or WEBP formats.
- **Direct Conversion**: Batch convert image formats quickly without loading them onto the canvas.

### 2. Basic View Operations

- **Zoom & Pan**: Supports mouse wheel zooming, fit to screen, and drag panning.
- **Shortcut Support**: Use shortcuts like `Ctrl+Z` (Undo), `Ctrl+Y` (Redo), and `V` (Select) to boost workflow efficiency.

### 3. Toolbar (Tools)

- **Pan/Select**: Default tool to pan the canvas and hide attribute panels for a better view (press `V`).
- **Crop**: Custom crop area with support for dragging corners to resize, with an auto-apply feature and a confirm button (press `C`).
- **Pen**: Freehand drawing with adjustable brush size and color (press `P`).
- **Eraser**: Remove drawings or parts of the image with adjustable sizes (press `E`).
- **Text**: Add dynamic text objects. Supports loading local fonts, adjusting colors and sizes. Text can be flattened onto the canvas or deleted (press `T`).
- **Shape Drawing**:
  - **Rectangle**: Supports outline and solid modes (press `R` to toggle).
  - **Circle**: Supports outline and solid modes (press `O` to toggle).
- **Mosaic**: Blur specified areas to protect privacy or create effects (press `M`).

### 4. Image Adjustments

- **Parameter Tweaks**: Real-time adjustment of image **Brightness**, **Contrast**, and **Saturation**.
- **Transformations**:
  - Rotate 90 degrees left/right.
  - Flip horizontally/vertically.

### 5. State Management

- **History**: Comprehensive Undo / Redo mechanism to easily revert editing mistakes.

### 6. Batch Processing

- When importing multiple images at once, the system automatically creates a batch processing list.
- You can adjust brightness, contrast, rotation, and export format on the first image, then click "Apply current edits and format and download". The system will automatically process and sequentially download all images in the list.

---

## Build the Desktop App Yourself (.exe)

Only needed if you want the latest code as a Windows app or want to modify it. Packaged with **Electron** and **electron-builder**.

### System Requirements

- [Node.js](https://nodejs.org/) v22.12 or above (required by Electron 43)
- npm (installed with Node.js)

### Steps

1. **Install dependencies** in the project root:

    ```bash
    npm install
    ```

2. **Run it as a desktop app without packaging** (optional):

    ```bash
    npm start
    ```

3. **Package for Windows**:

    ```bash
    npm run build
    ```

    This may take a few minutes.

4. **Find the output** in the `dist` folder: an installer and a portable `.exe` that runs without installing. The portable one is a single file you can share directly.

---

**Tech Stack**:

- HTML5 Canvas API
- Vanilla JavaScript (No external framework dependencies)
- Lucide Icons (Vector icons)
- Electron (Desktop application packaging)

## License

This project is licensed under the MIT License.
