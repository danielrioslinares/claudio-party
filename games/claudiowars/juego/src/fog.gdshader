shader_type spatial;
render_mode unshaded, fog_disabled, depth_test_disabled, depth_draw_never, cull_disabled;
// Oscurece todo lo que queda fuera del cono y muestra medio piso arriba y abajo en la escalera.
uniform sampler2D screen_tex : hint_screen_texture, filter_linear, repeat_disable;
uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;
uniform sampler2D rays : filter_linear, repeat_enable;
uniform vec3 eye;
uniform float feet;
uniform float yaw;
uniform float half_angle;
uniform float range_m;
uniform vec4 stair;          // x0, z0, x1, z1
uniform float hurt;
void vertex() { POSITION = vec4(VERTEX.xy, 1.0, 1.0); }
void fragment() {
	float d = texture(depth_tex, SCREEN_UV).r;
	vec4 v = INV_PROJECTION_MATRIX * vec4(vec3(SCREEN_UV, d) * 2.0 - 1.0, 1.0);
	vec3 w = (INV_VIEW_MATRIX * vec4(v.xyz / v.w, 1.0)).xyz;
	vec2 r = w.xz - eye.xz;
	float dist = length(r);
	float ang = atan(r.y, r.x);
	float da = abs(mod(ang - yaw + PI, TAU) - PI);
	float lim = texture(rays, vec2(ang / TAU, 0.5)).r;
	float cone = (1.0 - smoothstep(half_angle * 0.5, half_angle * 1.02, da)) * (1.0 - smoothstep(lim + 0.12, lim + 0.4, dist)) * (1.0 - smoothstep(range_m * 0.55, range_m, dist));
	// visión periférica: cuanto más al lado, más desenfocado
	float soft = smoothstep(half_angle * 0.4, half_angle, da) * smoothstep(0.9, 2.6, dist);
	vec3 col = texture(screen_tex, SCREEN_UV).rgb;
	if (soft > 0.02) {
		vec2 px = vec2(VIEWPORT_SIZE.y / VIEWPORT_SIZE.x, 1.0) * soft * 0.0105;
		vec3 sum = col; float tw = 1.0;
		for (int i = 1; i <= 14; i++) {
			float a = float(i) * 2.39996; float q = sqrt(float(i) / 14.0);
			float k = 1.0 - 0.55 * q;
			sum += texture(screen_tex, SCREEN_UV + vec2(cos(a), sin(a)) * q * px).rgb * k; tw += k;
		}
		col = sum / tw;
	}
	float near = (1.0 - smoothstep(0.7, 1.6, dist)) * 0.55 * (1.0 - smoothstep(lim + 0.1, lim + 0.3, dist));
	float lit = max(cone, near);
	float dy = w.y - feet;
	bool in_st = w.x > stair.x && w.z > stair.y && w.x < stair.z && w.z < stair.w;
	float grey = dot(col, vec3(0.3, 0.59, 0.11));
	vec3 dark = mix(col, vec3(grey), 0.75) * vec3(0.36, 0.41, 0.49);
	vec3 seen = col * vec3(1.12, 1.03, 0.88);
	if (in_st && dy < -0.35) {                 // medio piso por debajo: azulado y más oscuro
		float k = clamp(-dy / 1.5, 0.0, 1.0);
		seen = mix(seen, vec3(grey) * vec3(0.42, 0.62, 1.0), 0.75 * k) * mix(1.0, 1.15, k);
		if (dy < -1.75) { seen *= 0.0; dark *= 0.3; }
	} else if (in_st && dy > 0.35 && dy < 1.75) { // medio piso por encima: más claro
		seen = mix(seen, vec3(grey) * 1.7 + 0.05, 0.55 * clamp(dy / 1.5, 0.0, 1.0));
	} else if (in_st && dy >= 1.75 && dy < 2.6) { seen *= 0.12; dark *= 0.5; }
	else if (!in_st && dy < -0.8) { seen *= 0.0; dark *= 0.1; }  // otra planta: solo se oye
	vec3 c = mix(dark, seen, lit);
	vec2 q = SCREEN_UV - 0.5;
	c *= 1.0 - dot(q, q) * 0.9;
	c = mix(c, vec3(0.35, 0.02, 0.01), hurt * dot(q, q) * 1.8);
	ALBEDO = c;
}
