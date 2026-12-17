"""Diagnostic only. In Newton 1.9.0 Collision.linear_iteration_end is a no-op."""
import warp as wp


@wp.kernel
def restrict_delta(nodes: wp.array[int], mass: wp.array[float], dx: wp.array[wp.vec3]):
    total = float(0.0)
    value = float(0.0)
    for k in range(nodes.shape[0]):
        j = nodes[k]
        total += mass[j]
        value += mass[j]*dx[j][0]
    for k in range(nodes.shape[0]):
        dx[nodes[k]] = wp.vec3(value/total,0.0,0.0)


def install(collision, nodes, mass):
    def project(dx):
        wp.launch(restrict_delta,1,inputs=[nodes,mass,dx])
    collision.linear_iteration_end = project
