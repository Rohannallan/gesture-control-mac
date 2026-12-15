# Blender Batch 1

Run from the repository root with the local Blender install. The `preview` phase renders
only the review stills. The `render` phase creates the 32 scenes and 384 H.264 clips (six cameras under two fixed lighting conditions).

```sh
python3 -B experiments/blender/batch1.py plan
python3 -B experiments/blender/batch1.py preview
```

The preview checker uses the repo's OpenCV environment. Pass `--opencv-python` to use
another interpreter with OpenCV and NumPy. Full video encoding uses `ffmpeg` on PATH.

Each scene uses a shared 15 fps, 1280×720 timeline. C1, C2, C3, C5 and C6 use Eevee.
C4 uses the native Cycles equidistant fisheye. Preview output includes RGB stills, visible
and isolated person masks, overlays, and independently rendered projection probes for each
camera. The numeric projection probe check is separate from the joint overlay review.

A scene's image-space whole-body box includes projected geometry outside the image.
The visibility fraction uses the isolated silhouette's pixels within the particular camera
image as its denominator. A fully occluded person still has a whole-body box and a null
visible box. A person with no isolated silhouette inside the view is omitted. Off-image
keypoints use COCO's `[0, 0, 0]` representation, with their world coordinates preserved.

Each render has one fixed lighting preset. The first preset uses the scene root and the
second preset uses its own lighting folder. Preview outputs live under label_check/<preset>.
Both passes read the same saved animation and cameras. The four versions use four high camera corners.
BH07's four horizontal subject ranges are 1, 2, 4 and 6 m.

MPFB v2.0.18 and the CMU BVHs are local assets under `datasets/blender/assets/`.
See the dataset's `SOURCES.md` for provenance. Each clothing style is a loose dyed garment over the body, with hair. Kurta and kameez reach the knee. A scene is rendered once per lighting preset, and that light stays fixed for the whole shot.
Review cloth contact on extreme poses and the movement before scoring the clips.
