shader_type spatial;
render_mode specular_disabled;
// Calzada, tierra, hierba y hojarasca, con transiciones irregulares.
uniform sampler2D fine : filter_linear_mipmap, repeat_enable;
uniform sampler2D broad : filter_linear_mipmap, repeat_enable;
varying vec3 w;
float seg(vec2 p, vec2 a, vec2 b) { vec2 d = b - a; return length(p - a - d * clamp(dot(p - a, d) / dot(d, d), 0.0, 1.0)); }
void vertex() { w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
void fragment() {
	vec2 p = w.xz;
	float f = texture(fine, p * 0.11).r;
	float g = texture(fine, p * 0.43 + 0.3).r;
	float b = texture(broad, p * 0.02).r;
	float wob = (f - 0.5) * 2.4 + (b - 0.5) * 1.5;
	vec3 grass = mix(vec3(0.15, 0.18, 0.08), vec3(0.27, 0.26, 0.13), b) * (0.55 + 0.9 * g);
	vec3 leaves = mix(vec3(0.17, 0.12, 0.07), vec3(0.26, 0.17, 0.08), f) * (0.45 + 1.1 * g);
	vec3 dirt = mix(vec3(0.23, 0.19, 0.14), vec3(0.32, 0.27, 0.20), f) * (0.65 + 0.7 * g);
	vec3 road = vec3(0.19, 0.19, 0.20) * (0.75 + 0.5 * g) * (0.85 + 0.3 * b);
	float fo = max(-8.0 - p.y, -18.0 - p.x) + 2.0 * sin(p.x * 0.21) + 1.5 * sin(p.y * 0.17 + 1.0);
	vec3 c = mix(grass, leaves, smoothstep(-1.2, 1.2, fo + wob));
	float yd = max(max(-13.0 - p.x, p.x - 28.0), max(-4.0 - p.y, p.y - 25.0));
	float tr = min(min(seg(p, vec2(-12.0, -2.0), vec2(-20.0, -9.0)), seg(p, vec2(-20.0, -9.0), vec2(-31.0, -14.0))), seg(p, vec2(-31.0, -14.0), vec2(-38.5, -20.0)));
	tr = min(tr, min(seg(p, vec2(24.0, 20.0), vec2(33.0, 27.0)), seg(p, vec2(33.0, 27.0), vec2(42.5, 32.5))));
	c = mix(c, dirt, 1.0 - smoothstep(-0.8, 0.8, min(yd, tr - 1.2) + wob));
	float rd = abs(p.y - 16.5) - 4.5;
	c = mix(c, road, 1.0 - smoothstep(-0.25, 0.25, rd + wob * 0.35));
	float dash = step(abs(p.y - 16.5), 0.07) * step(fract(p.x / 4.0), 0.5) * smoothstep(0.42, 0.55, g);
	c = mix(c, vec3(0.42, 0.40, 0.33), dash * 0.8);
	c *= 1.0 - 0.22 * smoothstep(0.66, 0.76, texture(fine, p * 0.02 + 0.7).r) * (1.0 - smoothstep(-0.2, 0.1, rd));
	c = mix(vec3(dot(c, vec3(0.3, 0.59, 0.11))), c, 0.6) * 0.95;
	ALBEDO = c;
	ROUGHNESS = 1.0;
}
