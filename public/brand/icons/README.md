# PsychHub App Icons — HOLD / REMEDIATION REQUIRED

The files in this folder (`192×192`, `512×512`, `1024×1024`) are unmodified copies from `PsychHub_Final_Brand_System_v1 (4).zip` (`02_App_Icons/`).

## Production Warnings (Do Not Ship Before Remediation)

1. **Truncated Symbol Geometry**: Generated from the mis-cropped `395×440` symbol; the right side of the human profile (nose, lips, chin) and hand tip are sliced off.
2. **Dark-on-Dark Contrast Failure & White Fringe Halo**: The dark Midnight Navy symbol (with residual white anti-aliasing pixels) is composited directly onto a solid Midnight Navy (`#0B1F3B`) square, causing the head profile and hand to vanish into the background with a 1px jagged white outline.
3. **Inconsistent Scaling (`1024×1024`)**: `psychhub-app-icon-1024.png` places the unscaled symbol (~395×440) centered in a 1024×1024 canvas (~30% empty margin on each side), roughly half the visual proportion of the `512×512` and `192×192` icons.
4. **Missing Formats**: `apple-touch-icon.png` (`180×180`) and a PWA `maskable` safe-zone icon are not included.

See `docs/brand/BRAND_IMPLEMENTATION_REPORT.md` for remediation actions and architect approval requirements.
