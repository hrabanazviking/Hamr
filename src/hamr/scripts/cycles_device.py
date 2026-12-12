"""Select current Cycles devices for this Blender process only."""

import bpy


def metal_devices():
    addon = bpy.context.preferences.addons.get("cycles")
    if not addon:
        return []
    prefs = addon.preferences
    if not any(row[0] == "METAL" for row in prefs.get_device_types(bpy.context)):
        return []
    # Preferences can retain disconnected devices. Ask Cycles for the live list.
    return [
        d
        for d in prefs.get_devices_for_type("METAL")
        if d.type == "METAL" and getattr(d, "meets_driver_requirement", True)
    ]


def configure(scene, device="auto"):
    if device not in ("auto", "cpu", "metal"):
        raise ValueError(f"Unknown Cycles device {device!r}")
    scene.render.engine = "CYCLES"
    devices = [] if device == "cpu" else metal_devices()
    if not devices:
        if device == "metal":
            raise RuntimeError("No usable Cycles Metal GPU in this Blender process")
        scene.cycles.device = "CPU"
        scene.cycles.denoising_use_gpu = False
        return "cpu"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    ids = {d.id for d in devices}
    for d in prefs.devices:
        d.use = d.id in ids
    scene.cycles.device = "GPU"
    scene.cycles.denoising_use_gpu = True
    return "metal"
