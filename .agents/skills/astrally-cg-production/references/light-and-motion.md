# Materials, light and optical checks

Choose the cheapest pass that distinguishes the suspected causes. These are suggested craft checks. Use the controls the selected renderer actually exposes. Label extra diagnostic renders separately from the production run.

| Tier | Hold constant | Inspect and decide |
| --- | --- | --- |
| Blockout | Units, cameras, poses and proportion | Use clay, masks and wireframe at low cost. Resolve silhouette, contact and negative space before surface detail. |
| Look development | Same geometry, framing, exposure and transform | Compare diffuse, specular, normal and finished passes where available. Change one light or material control per test. |
| Motion proof | Same camera path, fps, animation, seed and exposure policy | Render a contiguous interval across contact, fastest movement and a hold. Watch at speed and step adjacent frames. |
| Delivery | Actual framing, resolution, samples, view transform and codec | Reopen the saved scene and inspect the decoded clip at intended size. Repeat any check invalidated by changed settings. |

## Read the light on Nocturne

Check the actual revision settings against the brief. The original study uses 320 px orthographic masks, 416 px perspective views at 6 samples, 1080 px finished stills at 32 samples and a 576 px motion proof at 5 samples. These are square image dimensions. The technical masks use flat IDs. Judge color only on the AgX beauty renders. The exposure check counts pixels with any channel at least 254 of 255 and checks whole-frame variation. A small clipped pearl can pass the global check. Inspect the affected crop and compare the same pose under a controlled change before blaming the material.

- Keep the deep teal body distinct from its shadow. Use a large key to describe lid curvature, controlled fill to retain the pearl interior, and a narrow edge source only if needed to separate the silhouette. Inspect lid-down and lid-up with the same light rig. Use the fixed movie camera to isolate motion because the closed and open stills use different cameras. A bright interior should retain texture without clipping.
- Inspect the width and travel of highlights on bevels. If the edge disappears in clay, check the radius and its projected size. If only the finish fails, isolate roughness, normals and source size. Separate the reflective response of metal hardware from the teal lacquer, textile lining and pearls. Keep grain and weave scale tied to physical dimensions.
- Test one alternate key direction on the same pose. A highlight stuck to a surface can reveal baked lighting, a fixed shader direction or an intentional painted accent. Record which applies. Check contact shadows under the base and under the moving lid for detached parts or light leaks.
- Compare matched crops before and after compositing. Check clipping in individual channels, crushed seams, focus on the intended feature, edge halos, excessive bloom, depth-of-field cutouts and motion blur crossing occlusion boundaries. Inspect the final image at normal size before accepting a close-up improvement.

## Inspect the actual clip

Run `python -m hamr.movie diagnose "$clip" --allow-no-audio` for a silent local proof. Omit the flag when sound is required. Check the decoded frame count and timestamps against the brief. Inspect first, last, fastest and contact-adjacent frames. Explain any intentional hold. A freeze during an expected change or a non-monotonic timestamp needs investigation.

Compare a background region that should stay still to the moving subject. If both pulse, isolate exposure, sampling and denoising. If only highlights crawl, compare higher coverage sampling or a broader roughness lobe. If the outline jitters, check transforms, evaluation order, cache and frame indexing first. Repeat a short interval at the same absolute time after a seek. Distinguish mismatched decoded pixels from harmless container metadata differences. Record exact frame indices and the changed setting with the evidence.
