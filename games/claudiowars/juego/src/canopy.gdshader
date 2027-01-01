shader_type spatial;
render_mode cull_disabled, specular_disabled;
// Las copas tapan el bosque que no miras. Dentro del cono y a tu alrededor se abren.
uniform vec3 eye;
uniform float yaw;
uniform float half_angle;
uniform float range_m = 22.0;
uniform float upstairs;
varying vec3 w;
varying vec3 c;
void vertex() { w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; c = COLOR.rgb; }
void fragment() {
	vec2 r = w.xz - eye.xz;
	float d = length(r);
	float da = abs(mod(atan(r.y, r.x) - yaw + PI, TAU) - PI);
	float open = max((1.0 - smoothstep(half_angle - 0.05, half_angle + 0.22, da)) * (1.0 - smoothstep(range_m * 0.8, range_m * 1.05, d)), 1.0 - smoothstep(1.8, 3.4, d));
	float n = fract(sin(dot(floor(FRAGCOORD.xy), vec2(12.9898, 78.233))) * 43758.5453);
	if (open > n * 0.98 + 0.01 || upstairs > 0.5) discard;
	ALBEDO = c;
	ROUGHNESS = 1.0;
}
