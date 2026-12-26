# How FRIDAY's face was made

FRIDAY does not need any of this to run: she ships the finished pictures in
`core/friday_face_art/`. Use it to change the face (light, lines, eyes, expressions). Its colours are not in the
pictures: they come from the chosen core (`core/look.py`).

The head is the [MakeHuman](https://github.com/makehumancommunity/makehuman) base mesh and
its shape targets (CC0 1.0), blended into a face of her own. It is no real person.

In an empty work folder, with these from `makehuman/data/`:

- `3dobjs/base.obj`
- `targets/macrodetails/{caucasian,asian,african}-female-young.target`
- `targets/expression/units/caucasian/NAME.target`, saved as `e_NAME.target`, for
  every NAME in the `names` list of `mesh.py`

```
gcc -O3 -march=native -shared -fPIC TOOLS/raster.c -o raster.so -lm
python TOOLS/mesh.py
python TOOLS/geometry.py
python TOOLS/light.py REPO/core/friday_face_art
```

Needs numpy, scipy, opencv and pillow.

The phone and the panel use the same two pictures: copy `face.webp` and `eye.webp` to `web/` and
`dashboard/static/` too (`tests/test_same_core.py` checks that they are the same).
