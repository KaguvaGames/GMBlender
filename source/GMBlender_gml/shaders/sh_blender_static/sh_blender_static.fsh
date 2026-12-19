// Made by tools/gen_project.py from tools/templates/blender.fsh: change that file, not this one.
// The light of Blender's Principled BSDF, simplified: a diffuse part, a GGX highlight, the sky from everywhere, up to eight
// lamps without shadows, and Blender's own colour management (u_look).
precision highp float;

varying vec3 v_world;
varying vec3 v_normal;
varying vec4 v_tangent;
varying vec4 v_colour;
varying vec2 v_uv;

uniform vec4 u_base;        // colour (linear) and alpha
uniform vec4 u_glow;        // emission (linear)
uniform vec4 u_surface;     // metallic, roughness, specular level, normal map strength
uniform vec4 u_mode;        // x: use vertex colours, y: unlit, z: alpha cutoff (< 0: none), w: the picture's alpha counts (2: only its alpha)
uniform vec4 u_has;         // pictures: colour, normal, roughness, metallic
uniform vec4 u_has2;        // x: emission
uniform vec4 u_rough_from;  // which channel of the roughness picture
uniform vec4 u_metal_from;
uniform vec4 u_sky;         // light from everywhere
uniform vec4 u_eye;         // camera position; w = 1: without perspective, xyz is the direction towards the camera
uniform vec4 u_look;        // x: size of the colour table, 0 = none
uniform vec4 u_flat;        // w > 0: draw only this colour (picking); w = 2: the distance to the camera / u_flat.x
uniform vec4 u_lamp_at[8];  // position, kind (0 none, 1 sun, 2 point, 3 spot, 4 area)
uniform vec4 u_lamp_to[8];  // direction, cosine of a spot's half angle
uniform vec4 u_lamp_is[8];  // colour x strength, how soft a spot's edge is

uniform sampler2D u_normal_map;
uniform sampler2D u_rough_map;
uniform sampler2D u_metal_map;
uniform sampler2D u_glow_map;
uniform sampler2D u_look_map;

const float PI = 3.14159265;

vec3 to_linear(vec3 c)
{
    return mix(c / 12.92, pow((max(c, vec3(0.04045)) + 0.055) / 1.055, vec3(2.4)), step(vec3(0.04045), c));
}

vec3 to_screen(vec3 c)
{
    if (u_look.x < 0.5)
    {
        c = clamp(c, 0.0, 1.0);
        return mix(c * 12.92, 1.055 * pow(max(c, vec3(0.0031308)), vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c));
    }
    float n = u_look.x;
    vec3 t = clamp(log2(1.0 + 256.0 * max(c, vec3(0.0))) / 14.0, 0.0, 1.0) * (n - 1.0);
    float low = min(floor(t.z), n - 2.0);
    vec2 at = vec2((t.x + 0.5) / (n * n), (t.y + 0.5) / n);
    vec3 a = texture2D(u_look_map, at + vec2(low / n, 0.0)).rgb;
    vec3 b = texture2D(u_look_map, at + vec2((low + 1.0) / n, 0.0)).rgb;
    return mix(a, b, t.z - low);
}

void main()
{
    vec4 base = u_base;
    if (u_mode.x > 0.5) base.rgb *= v_colour.rgb;
    if (u_has.x > 0.5)
    {
        vec4 texel = texture2D(gm_BaseTexture, v_uv);
        if (u_mode.w < 1.5) base.rgb *= to_linear(texel.rgb);
        if (u_mode.w > 0.5) base.a *= texel.a;
    }
    if (u_mode.z >= 0.0 && base.a < u_mode.z) discard;
    if (u_mode.z >= 0.0) base.a = 1.0;

    vec3 view = u_eye.w > 0.5 ? u_eye.xyz : normalize(u_eye.xyz - v_world);
    if (u_flat.w > 0.5)
    {
        if (u_flat.w < 1.5) gl_FragColor = vec4(u_flat.xyz, 1.0);
        else
        {
            float d = clamp(distance(u_eye.xyz, v_world) / u_flat.x, 0.0, 0.999999);
            vec3 digits = fract(d * vec3(1.0, 255.0, 65025.0));
            gl_FragColor = vec4(digits - vec3(digits.yz / 255.0, 0.0), 1.0);
        }
    }
    else if (u_mode.y > 0.5) gl_FragColor = vec4(to_screen(base.rgb), base.a);
    else
    {
        vec3 n = normalize(v_normal);
        if (dot(n, view) < 0.0) n = -n;      // the back of a surface is lit like its front
        if (u_has.y > 0.5)
        {
            vec3 m = texture2D(u_normal_map, v_uv).xyz * 2.0 - 1.0;
            m.xy *= u_surface.w;
            vec3 t = normalize(v_tangent.xyz - n * dot(n, v_tangent.xyz));
            n = normalize(t * m.x + cross(n, t) * (v_tangent.w * m.y) + n * max(m.z, 0.001));
        }
        float metal = u_surface.x;
        float rough = u_surface.y;
        if (u_has.z > 0.5) rough *= dot(texture2D(u_rough_map, v_uv), u_rough_from);
        if (u_has.w > 0.5) metal *= dot(texture2D(u_metal_map, v_uv), u_metal_from);
        metal = clamp(metal, 0.0, 1.0);
        rough = clamp(rough, 0.03, 1.0);
        vec3 f0 = mix(vec3(0.08 * u_surface.z), base.rgb, metal);
        float nv = clamp(dot(n, view), 0.001, 1.0);

        // how much a uniform sky is mirrored in all (Karis' fit)
        vec4 r = rough * vec4(-1.0, -0.0275, -0.572, 0.022) + vec4(1.0, 0.0425, 1.04, -0.04);
        float a004 = min(r.x * r.x, exp2(-9.28 * nv)) * r.x + r.y;
        vec2 ab = vec2(-1.04, 1.04) * a004 + r.zw;
        // light that bounces more than once between the bumps of a rough metal isn't lost
        vec3 mirrored = (f0 * ab.x + ab.y * step(0.0001, f0.g + f0.r + f0.b)) * (1.0 + f0 * (1.0 / max(ab.x + ab.y, 0.05) - 1.0));
        vec3 diffuse = base.rgb * (1.0 - metal) * (1.0 - clamp(f0 * ab.x + ab.y * min(1.0, u_surface.z * 50.0), 0.0, 1.0));
        vec3 light = u_sky.rgb * (diffuse + mirrored);

        float a = rough * rough;
        float a2 = a * a;
        for (int i = 0; i < 8; i++)
        {
            float kind = u_lamp_at[i].w;
            if (kind > 0.5)
            {
                vec3 to = -u_lamp_to[i].xyz;
                float power = 1.0;
                if (kind > 1.5)
                {
                    vec3 d = u_lamp_at[i].xyz - v_world;
                    float d2 = max(dot(d, d), 0.0001);
                    to = d / sqrt(d2);
                    power = 1.0 / d2;
                    float along = dot(-to, u_lamp_to[i].xyz);
                    if (kind > 3.5) power *= max(along, 0.0);
                    else if (kind > 2.5) power *= smoothstep(0.0, 1.0, (along - u_lamp_to[i].w) * u_lamp_is[i].w);
                }
                float nl = dot(n, to);
                if (nl > 0.0 && power > 0.0)
                {
                    vec3 h = normalize(to + view);
                    float nh = clamp(dot(n, h), 0.0, 1.0);
                    float vh = clamp(dot(view, h), 0.0, 1.0);
                    float d = nh * nh * (a2 - 1.0) + 1.0;
                    float spread = a2 / (PI * d * d);
                    float shade = 0.5 / max(nl * sqrt(nv * nv * (1.0 - a2) + a2) + nv * sqrt(nl * nl * (1.0 - a2) + a2), 0.0001);
                    float edge = pow(1.0 - vh, 5.0);
                    vec3 f = f0 + (1.0 - f0) * edge * min(1.0, u_surface.z * 50.0 + metal);
                    light += u_lamp_is[i].rgb * (power * nl) * (diffuse / PI + f * (spread * shade));
                }
            }
        }
        vec3 glow = u_glow.rgb;
        if (u_has2.x > 0.5) glow *= to_linear(texture2D(u_glow_map, v_uv).rgb);
        gl_FragColor = vec4(to_screen(light + glow), base.a);
    }
}
