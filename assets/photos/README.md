# Optional activity photos

The app works fully without any photos: every activity has an illustrated backdrop drawn in code.

To use a team photo instead, add `<activity_id>.jpg` here: `rafting.jpg`, `kayaking.jpg`, `zipline.jpg` or `camping.jpg`.
Use only photos the team took, with no identifiable people. Each photo is re-encoded through Pillow (pixels only), so EXIF
and GPS data never reach a slide, and the slide gets a small "Photo: Team 13" credit.
