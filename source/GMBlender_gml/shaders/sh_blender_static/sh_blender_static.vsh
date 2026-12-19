// Made by tools/gen_project.py from tools/templates/blender.vsh: change that file, not this one.
precision highp float;

attribute vec3 in_Position;
attribute vec3 in_Normal;
attribute vec4 in_Colour;
attribute vec2 in_TextureCoord;
attribute vec4 in_TextureCoord1;    // tangent

uniform vec4 u_uv0;                 // texture mapping: the two rows of a 2 x 3 matrix, u then v
uniform vec4 u_uv1;

varying vec3 v_world;
varying vec3 v_normal;
varying vec4 v_tangent;
varying vec4 v_colour;
varying vec2 v_uv;


void main()
{
    vec3 p = in_Position;
    vec3 n = in_Normal;
    vec3 t = in_TextureCoord1.xyz;
    // normals stay upright on stretched and mirrored objects: the axes' cross products instead of the axes
    vec3 ax = (gm_Matrices[MATRIX_WORLD] * vec4(1.0, 0.0, 0.0, 0.0)).xyz;
    vec3 ay = (gm_Matrices[MATRIX_WORLD] * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
    vec3 az = (gm_Matrices[MATRIX_WORLD] * vec4(0.0, 0.0, 1.0, 0.0)).xyz;
    vec3 cx = cross(ay, az);
    float side = dot(ax, cx) < 0.0 ? -1.0 : 1.0;
    v_normal = normalize((cx * n.x + cross(az, ax) * n.y + cross(ax, ay) * n.z) * side);
    v_tangent = vec4(ax * t.x + ay * t.y + az * t.z, in_TextureCoord1.w * side);
    vec4 world = gm_Matrices[MATRIX_WORLD] * vec4(p, 1.0);
    v_world = world.xyz;
    gl_Position = gm_Matrices[MATRIX_PROJECTION] * gm_Matrices[MATRIX_VIEW] * world;
    v_colour = in_Colour;
    v_uv = vec2(dot(u_uv0.xy, in_TextureCoord) + u_uv0.z, dot(u_uv1.xy, in_TextureCoord) + u_uv1.z);
}
