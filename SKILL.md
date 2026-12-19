---
name: autonomous-local-vector-studio
description: Reconstruct a supplied raster reference as editable vector artwork and compare the result using measured visual and structural evidence. Use for user-requested local image-to-vector reconstruction.
---

# Autonomous Local Vector Studio

1. Obtain the user-selected raster reference and absolute project root. Confirm access, inspect the reference, and establish its dimensions, color profile, alpha and SHA-256. Use [project lifecycle](references/LOCAL_PROJECT.md) for allocation, collision checks and resume.
2. Inventory visible components, geometry, layers, typography, colors, gradients and holes. Build authored SVG with editable primitives and paths. Preserve the source aspect ratio and composition. Use outlined glyphs or verified live fonts. Keep raster pixels, external resources and automatic tracing out of the master SVG.
3. Audit the candidate with `scripts/vector_audit.py`. Follow [quality comparison](references/QUALITY.md) to freeze regions and masks, compare real renders, and inspect differences. Use `scripts/select_version.py` to rank revisions. Preserve the best verified candidate and report residuals. Stop after ten meaningful corrections or when two consecutive attempts stagnate and a strategy change is unavailable or fails.
4. If the user requests native Illustrator output and the environment supports it, follow [Illustrator verification](references/ILLUSTRATOR.md). Keep SVG as the editable deliverable when Illustrator is unavailable. Avoid executing generated scripts or opening files in Illustrator without reviewing the job and confirming the user authorized that operation.
5. Follow [delivery](references/DELIVERY.md). Report measured fidelity, editability, actual output files and outstanding checks. Use explicit package selections and review comparison images for disclosure, since they can reproduce source appearance.

Process trusted local inputs within a private project directory. Ask before using a connector to transfer artwork. Verify SHA-256 and byte length after any authorized transfer. Use exclusive creation for new artifacts and leave the source and prior versions intact.
