#!/bin/sh
set -eu
audit="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/audit_pair.py"
run=$(mktemp -d)
trap 'rm -rf -- "$run"' EXIT
cat > "$run/fixture.py" <<'EOF'
import os
import bpy
root = os.environ["AUDIT_FIXTURE"]
bpy.ops.mesh.primitive_cube_add()
obj = bpy.context.object
obj.name = "Protected"
bpy.ops.object.camera_add(location=(2, -5, 2))
cam = bpy.context.object
bpy.context.scene.camera = cam
def save(name):
    bpy.ops.wm.save_as_mainfile(filepath=f"{root}/{name}.blend")
save("base")
obj.active_material = bpy.data.materials.new("changed-dressing")
save("material")
cam.location.x += 0.03
save("camera")
cam.location.x -= 0.03
cam.data.lens = 70
save("lens")
cam.data.lens = 50
obj.data.vertices[0].co.z += 0.1
save("shape")
EOF
B=${BLENDER:-blender}
AUDIT_FIXTURE="$run" "$B" --background --factory-startup --disable-autoexec --python-exit-code 2 --python "$run/fixture.py" > "$run/build.log" 2>"$run/build.err" || { cat "$run/build.log" "$run/build.err"; exit 1; }
for variant in base material camera lens shape; do
 "$B" --background "$run/$variant.blend" --disable-autoexec --python-exit-code 2 --python "$audit" -- capture --frames 1,2,24 --anchor Protected > "$run/$variant.log" 2>"$run/$variant.err" || { cat "$run/$variant.log" "$run/$variant.err"; exit 1; }
done
python3 "$audit" compare "$run/base.log" "$run/material.log"
expect() {
  wanted=$1
  shift
  rc=0
  "$@" || rc=$?
  test "$rc" -eq "$wanted"
}
for variant in camera lens shape; do
 expect 1 python3 "$audit" compare "$run/base.log" "$run/$variant.log"
done
printf 'incomplete\n' > "$run/empty.log"
expect 2 python3 "$audit" compare "$run/base.log" "$run/empty.log"
rc=0
"$B" --background "$run/base.blend" --disable-autoexec --python-exit-code 2 --python "$audit" -- capture --frames 1,2 --anchor Absent >"$run/missing.log" 2>&1 || rc=$?
test "$rc" -eq 2
grep -F 'Missing protected mesh' "$run/missing.log"
echo SIX_CHECKS_PASSED
