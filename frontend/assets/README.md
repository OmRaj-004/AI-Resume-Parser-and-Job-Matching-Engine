# Assets

Static files served at `/assets`.

The directory is mounted by `backend/main.py` at startup, so it must exist even
when empty — otherwise the API fails to boot.

## Suggested contents

Place any images, icons or downloadable templates here and reference them as:

```html
<img src="/assets/logo.svg" alt="Logo">
```

The favicon in `index.html` is currently an inline SVG data URI, so nothing here
is required for the default UI.