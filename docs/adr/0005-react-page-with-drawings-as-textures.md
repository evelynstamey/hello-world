# A React page that treats drawings as image textures

The page is built with React, TypeScript and Vite into static files, so ADR 0004 still holds. Animation will use React Three Fiber and GLSL shaders that we write, applied to each Supplier's drawing as an image texture. Suppliers can never send code or live SVG to the page, because their output is AI-written and could run scripts in a Visitor's browser.

## Considered Options

- **Plain HTML filled in by a Python template:** much less to build, but a poor base for an extensible, interactive animation system.
- **PixiJS:** lighter and easier to learn, but 2D only.
- **Drawings read as shapes:** allows true 3D Letters and moving strokes, but complex drawings may break. It can be added later.
- **Live SVG or code from Suppliers:** the most flexible, but unsafe.

## Consequences

- The repo gains a second language and toolchain, reversing the earlier choice to leave TypeScript out.
- The Publisher ships only data (drawings and Provenance Records), so the page can change without touching the Publisher.
- Effects cannot easily animate individual strokes inside a Letter.
- The page must fall back to plain images for Visitors without GPU support or who prefer reduced motion.
