"""A deterministic craft plan shared by the CLI, review output and skill."""

STEPS = {
    "reference": (
        "reference-image-analysis",
        [],
        "Register sources, body axes, owned ID masks and withheld views",
    ),
    "panels": (
        "garment-pattern-reconstruction",
        ["reference"],
        "Draft measured curves, seam pairs, allowances and grain",
    ),
    "folds": (
        "fabric-fold-sculpting",
        ["panels"],
        "Direct compression folds between support points",
    ),
    "layers": (
        "layered-clothing",
        ["panels"],
        "Fit inner to outer shells and record depth constraints",
    ),
    "plates": (
        "armor-construction",
        ["reference"],
        "Fit decorative shells with edge radius and joint gaps",
    ),
    "fasteners": (
        "straps-and-buckles",
        ["reference"],
        "Sweep sections and attach both ends and hardware",
    ),
    "extremities": (
        "footwear-and-gloves",
        ["reference"],
        "Loft articulated cuffs, flex zones and trim",
    ),
    "accessories": (
        "jewelry-and-accessories",
        ["reference"],
        "Place sockets, pivots and asymmetric attachments",
    ),
    "repeats": (
        "embroidery-and-ornaments",
        ["reference"],
        "Place individual counted motifs and stitch paths",
    ),
    "structure": (
        "costume-structure",
        ["reference"],
        "Inspect untextured shells, cutouts, thickness and relief before shading",
    ),
    "surface": (
        "fabric-and-leather-shaders",
        ["reference"],
        "Set UV grain, measured repeat scale and finish",
    ),
    "motion": (
        "costume-rigging",
        ["surface"],
        "Bind rigid and deforming groups and exercise stress frames",
    ),
    "review": (
        "visual-fidelity-validation",
        ["motion"],
        "Compare matched views, diagnose local failures and request review",
    ),
}
SUBTYPES = {
    "body": ("reference", ("skin", "proxy")),
    "garment": (
        "layers",
        (
            "shirt",
            "coat",
            "skirt",
            "trousers",
            "dress",
            "cape",
            "lining",
            "panel",
            "sash",
            "bodice",
            "collar",
            "lapel",
            "yoke",
            "waistband",
            "sleeve",
            "detached_sleeve",
            "flounce",
            "bow",
            "overskirt",
            "drape",
            "underlay",
            "other",
        ),
    ),
    "plate": ("plates", ("pauldron", "shell", "trim", "joint")),
    "strap": ("fasteners", ("belt", "band", "cord", "loop")),
    "buckle": ("fasteners", ("frame", "clasp", "ring")),
    "footwear": ("extremities", ("shoe", "boot", "sole", "gaiter")),
    "glove": ("extremities", ("glove", "mitten", "cuff", "finger")),
    "accessory": ("accessories", ("jewel", "earring", "pendant", "pin", "chain", "other")),
    "ornament": ("repeats", ("stud", "gem", "button", "embroidery", "braid", "motif", "stitch")),
}


def plan(spec, pin):
    stages = []
    structural = {p.id for p in spec.parts if p.construction}
    for view in spec.views:
        structural.update(arc.owner for arc in view.shoulder_arcs)
        for probe in view.sections:
            structural.update([probe.owner, *probe.absent])
            if probe.under:
                structural.add(probe.under)
    for key, (file, deps, task) in STEPS.items():
        owners = []
        for p in sorted(spec.parts, key=lambda v: v.layer):
            applies = {SUBTYPES[p.category][0], "reference", "surface", "motion", "review"}
            if p.category == "garment":
                applies.update(("panels", "folds"))
            if any(q.part == p.id for q in spec.panels):
                applies.add("panels")
            if p.id in structural:
                applies.add("structure")
            if key in applies:
                owners.append(p.id)
        if owners:
            needs = deps
            if key == "layers":
                needs = ["panels", "folds"]
            if key in ("structure", "surface"):
                needs = [s["step"] for s in stages]
            stages.append(
                dict(
                    step=key,
                    needs=needs,
                    parts=owners,
                    task=task,
                    skill=f"astrally-reference-costume/references/{file}.md",
                )
            )
    return dict(
        pin=pin,
        stages=stages,
        shoulder_arcs=[
            dict(
                view=v.id,
                id=arc.id,
                profile=arc.profile,
                owner=arc.owner,
                skill="astrally-reference-costume/references/costume-structure.md",
            )
            for v in spec.views
            for arc in v.shoulder_arcs
        ],
        manual=[
            "source interpretation and mask ownership",
            "edit-ready Blender authoring",
            "physical drape when required",
            "independent visual decision",
        ],
        withheld=[v.id for v in spec.views if v.role == "holdout"],
        unobserved=[
            p.id
            for p in spec.parts
            if not any(v.observations[p.id].state == "observed" for v in spec.views)
        ],
    )
