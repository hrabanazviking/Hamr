# Bind, perturb and sample

Keep the character rig intact. Choose a stable first frame for wearer-side tests. Record a named socket object or armature and optional bone for every moving piece. Choose one evaluated vertex per instance near its attachment and express its target offset in that socket’s rest coordinates. Test by moving the driver, not by translating a detached follower to match the target.

Use rigid parenting for plates and clasps. Weight soft shells with supporting loops and corrective shapes. Keep topology and index order stable when modifiers are active. Constrain rigid motion in socket space, test nonuniform scale and check strain against neutral edge lengths. Use a physical cloth bake only when it is required and available. Preserve the cache and software version separately.

Sample at rest, maximum flexion, reversals and fast transitions. Insert additional checks around narrow gaps. Reopen the saved scene. Inspect evaluated disappearance, slipped roots, changed topology, collapsed edges, intersecting pairs and measured separation. The command checks named mesh instances and sample frames. Empty-space sweeps, all-time intersection freedom, self-collision, cloth drape quality and correct force response need separate investigation.
