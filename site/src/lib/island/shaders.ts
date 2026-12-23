import { SIZE, TALL } from './blocks';

/** One triangle over the whole canvas. The fragment shader finds the blocks. */
export const landVertex = `#version 300 es
in vec2 p;
void main() { gl_Position = vec4(p, 0., 1.); }`;

/** Dithers a brightness to a few inks: black to white, or black through red to pink. */
const ink = `
const float BAYER[16] = float[16](0.,8.,2.,10.,12.,4.,14.,6.,3.,11.,1.,9.,15.,7.,13.,5.);
vec4 ink(float light, float red, float alpha) {
	ivec2 q = ivec2(gl_FragCoord.xy) & 3;
	float b = (BAYER[q.y * 4 + q.x] + .5) / 16.;
	float s = floor(clamp(light, 0., 1.) * alpha * 5. + b) / 5.;
	vec3 white = mix(vec3(.04), vec3(.95, .937, .925), s);
	vec3 blood = s < .61
		? mix(vec3(.04), vec3(.933, .2, .314), s / .6)
		: mix(vec3(.933, .2, .314), vec3(1., .72, .77), (s - .6) / .4);
	return vec4(mix(white, blood, red), s > .01 ? 1. : step(b, alpha));
}`;

/**
 * Follows a ray through the cells of a 3D texture, which holds what `look` in blocks.ts packs: r is the kind,
 * g its strength or whether it is on, b its facing.
 */
export const landFragment = `#version 300 es
precision highp float;
precision highp int;
precision highp usampler3D;
uniform usampler3D cells;
uniform mat4 back, proj;
uniform vec3 eye, sun;
uniform vec2 res;
uniform float time;
uniform ivec4 pick;
uniform vec4 boom[4];
out vec4 color;
${ink}
const ivec3 N = ivec3(${SIZE}, ${TALL}, ${SIZE});

float hash(vec3 p) {
	p = fract(p * .3183099 + .1) * 17.;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

uvec4 at(ivec3 c) {
	return any(lessThan(c, ivec3(0))) || any(greaterThanEqual(c, N)) ? uvec4(0u) : texelFetch(cells, c, 0);
}

bool whole(uint kind) { return kind > 0u && kind < 10u; }

// shape() in blocks.ts does the same.
void bounds(ivec3 c, uvec4 v, out vec3 a, out vec3 b) {
	a = vec3(0.);
	b = vec3(1.);
	if (v.r == 10u) b.y = v.g >= 8u || at(c + ivec3(0, 1, 0)).r == 10u ? 1. : float(v.g) / 9.;
	else if (v.r == 11u) b.y = .07;
	else if (v.r == 13u) b.y = .16;
	else if (v.r == 12u) {
		a = vec3(.32, 0., .32);
		b = vec3(.68, .55, .68);
		if (v.b == 0u) { a.y = .45; b.y = 1.; }
		else if (v.b > 1u) {
			a.y = .2;
			b.y = .8;
			if (v.b == 2u) { a.z = .6; b.z = 1.; }
			if (v.b == 3u) { a.z = 0.; b.z = .4; }
			if (v.b == 4u) { a.x = .6; b.x = 1.; }
			if (v.b == 5u) { a.x = 0.; b.x = .4; }
		}
	}
}

// Steps from cell to cell until something is in the way. With solid, only whole cubes are.
bool march(vec3 o, vec3 d, int most, bool solid, out ivec3 c, out vec3 n, out float t, out uvec4 v) {
	vec3 inv = 1. / d, t0 = (vec3(0.) - o) * inv, t1 = (vec3(N) - o) * inv, lo = min(t0, t1), hi = max(t0, t1);
	float s = max(max(lo.x, lo.y), max(lo.z, 0.)), e = min(hi.x, min(hi.y, hi.z));
	if (s >= e) return false;
	n = s == 0. ? vec3(0., 1., 0.)
		: s == lo.x ? vec3(-sign(d.x), 0., 0.)
		: s == lo.y ? vec3(0., -sign(d.y), 0.)
		: vec3(0., 0., -sign(d.z));
	c = ivec3(floor(o + d * (s + 1e-4)));
	ivec3 st = ivec3(sign(d));
	vec3 dt = abs(inv), side = (vec3(c) + max(sign(d), 0.) - o) * inv;
	t = s;
	for (int i = 0; i < most; i++) {
		if (any(lessThan(c, ivec3(0))) || any(greaterThanEqual(c, N))) return false;
		v = texelFetch(cells, c, 0);
		if (whole(v.r)) return true;
		if (v.r > 0u && !solid) {
			vec3 a, b;
			bounds(c, v, a, b);
			vec3 u0 = (vec3(c) + a - o) * inv, u1 = (vec3(c) + b - o) * inv, l = min(u0, u1), h = max(u0, u1);
			float en = max(l.x, max(l.y, l.z)), ex = min(h.x, min(h.y, h.z));
			if (en <= ex && ex > 0.) {
				t = max(en, 0.);
				n = en == l.x ? vec3(-sign(d.x), 0., 0.) : en == l.y ? vec3(0., -sign(d.y), 0.) : vec3(0., 0., -sign(d.z));
				return true;
			}
		}
		if (side.x < side.y && side.x < side.z) { t = side.x; side.x += dt.x; c.x += st.x; n = vec3(-sign(d.x), 0., 0.); }
		else if (side.y < side.z) { t = side.y; side.y += dt.y; c.y += st.y; n = vec3(0., -sign(d.y), 0.); }
		else { t = side.z; side.z += dt.z; c.z += st.z; n = vec3(0., 0., -sign(d.z)); }
	}
	return false;
}

float solidAt(ivec3 c) { return whole(at(c).r) ? 1. : 0.; }

void main() {
	vec4 far = back * vec4(gl_FragCoord.xy / res * 2. - 1., 1., 1.);
	vec3 d = normalize(far.xyz / far.w - eye);
	d += vec3(equal(d, vec3(0.))) * 1e-5;
	ivec3 c;
	vec3 n;
	float t;
	uvec4 v;
	if (!march(eye, d, 160, false, c, n, t, v)) {
		color = vec4(0.);
		gl_FragDepth = 1.;
		return;
	}
	vec3 p = eye + d * t, l = p - vec3(c);
	vec2 uv = abs(n.y) > .5 ? l.xz : abs(n.x) > .5 ? l.zy : l.xy;
	// Each side has 8 by 8 pixels of its own.
	vec2 px = floor(uv * 8.);
	float g = hash(vec3(c) * 8. + vec3(px, n.y * 3. + n.x));
	float lum = .7, red = 0., glow = 0.;
	bool top = n.y > .5;
	uint k = v.r;
	if (k == 1u) lum = top ? .8 + g * .24 : (uv.y > .8 - g * .16 ? .86 : .44 + g * .16);
	else if (k == 2u) lum = .42 + g * .2;
	else if (k == 3u) lum = .5 + .2 * step(.35, hash(vec3(c) * 3. + vec3(floor(px / vec2(3., 2.)), 7.))) + g * .08;
	else if (k == 4u) lum = .95 + g * .14;
	else if (k == 5u) lum = abs(n.y) > .5 ? .7 : .25 + .3 * step(.5, fract(px.x * .5 + .1));
	else if (k == 6u) { red = 1.; lum = .34 + g * .5; }
	else if (k == 7u) {
		red = 1.;
		lum = .62 + .14 * step(.5, fract(uv.x * 4.));
		if (abs(n.y) < .5 && abs(uv.y - .5) < .17) {
			red = 0.;
			lum = 1. + g * .05;
			if (abs(uv.y - .5) < .09 && fract(uv.x * 4. + .12) > .45) lum = .1;
		}
		if (abs(n.y) > .5) lum = .5 + .4 * step(length(fract(uv * 2.) - .5), .3);
	}
	else if (k == 8u) {
		red = 1.;
		float r = max(abs(uv.x - .5), abs(uv.y - .5));
		if (v.g > 0u) { lum = r < .4 ? 1. + g * .2 : .62; glow = r < .4 ? 1. : .5; }
		else lum = r < .4 ? .2 + g * .1 : .36;
	}
	else if (k == 9u) { red = 1.; lum = .55 + g * .2; glow = .4; }
	else if (k == 10u) {
		red = 1.;
		glow = .18;
		if (top) lum = .58 + .13 * step(.8, hash(vec3(floor(p.xz * 4.), floor(time * 2.)))) + .1 * sin(p.x * .9 + p.z * .7 + time * 2.);
		else lum = .5 + .42 * step(.62, hash(vec3(floor((abs(n.x) > .5 ? p.z : p.x) * 8.), floor(p.y * 3. + time * 11.), 3.)));
	}
	else if (k == 11u) {
		red = 1.;
		float on = float(v.g) / 15.;
		vec2 m = l.xz - .5;
		bool W = at(c - ivec3(1, 0, 0)).r > 10u, E = at(c + ivec3(1, 0, 0)).r > 10u;
		bool U = at(c - ivec3(0, 0, 1)).r > 10u, D = at(c + ivec3(0, 0, 1)).r > 10u;
		bool line = max(abs(m.x), abs(m.y)) < .2
			|| (abs(m.y) < .13 && ((W && m.x < 0.) || (E && m.x > 0.)))
			|| (abs(m.x) < .13 && ((U && m.y < 0.) || (D && m.y > 0.)));
		if (line) { lum = .3 + .7 * on; glow = on; }
		else {
			// Between the lines the block below shows.
			uvec4 under = at(c - ivec3(0, 1, 0));
			red = under.r == 8u ? 1. : 0.;
			glow = under.r == 8u && under.g > 0u ? 1. : 0.;
			lum = under.r == 8u ? (glow > 0. ? 1.05 : .2) : .5 + g * .2;
		}
	}
	else if (k == 12u) {
		lum = l.y < .18 ? .45 : .9;
		if (v.g > 0u && l.y > .3) { red = 1.; glow = 1.; }
	}
	else if (k == 13u) {
		lum = .8 + g * .1;
		vec2 m = l.xz - .5;
		if (v.b > 3u) m = m.yx;
		if (abs(m.x) < .1) { red = 1.; lum = v.g > 0u ? 1. : .3; glow = v.g > 0u ? 1. : 0.; }
	}

	// Corners get darker where blocks meet, and every cube has a thin outline.
	float shade = 1.;
	if (whole(k)) {
		ivec3 m = c + ivec3(n);
		ivec3 e1 = abs(n.x) > .5 ? ivec3(0, 0, 1) : ivec3(1, 0, 0), e2 = abs(n.y) > .5 ? ivec3(0, 0, 1) : ivec3(0, 1, 0);
		float x0 = solidAt(m - e1), x1 = solidAt(m + e1), y0 = solidAt(m - e2), y1 = solidAt(m + e2);
		float A = x0 + y0 + max(solidAt(m - e1 - e2), x0 * y0), B = x1 + y0 + max(solidAt(m + e1 - e2), x1 * y0);
		float C = x0 + y1 + max(solidAt(m - e1 + e2), x0 * y1), D = x1 + y1 + max(solidAt(m + e1 + e2), x1 * y1);
		shade = 1. - .2 * mix(mix(A, B, uv.x), mix(C, D, uv.x), uv.y);
		vec2 w = fwidth(uv) * .7, r = min(uv, 1. - uv);
		if (r.x < min(w.x, .09) || r.y < min(w.y, .09)) shade *= top ? .72 : .6;
	}

	float lit = max(dot(n, sun), 0.);
	ivec3 sc;
	vec3 sn;
	float s1;
	uvec4 sv;
	if (lit > 0. && march(p + n * .002, sun, 46, true, sc, sn, s1, sv)) lit = 0.;
	float light = (top ? .34 : abs(n.x) > .5 ? .25 : n.y < -.5 ? .1 : .17) + lit * .8;
	light = mix(light * shade, 1., glow);
	for (int i = 0; i < 4; i++) if (boom[i].w > 0.) {
		float r = length(p - boom[i].xyz);
		light += boom[i].w * 9. / (4. + r * r);
	}
	if (ivec3(pick.xyz) == c && pick.w > 0) {
		vec2 r = min(uv, 1. - uv);
		if (min(r.x, r.y) < .1) { red = 1.; lum = 1.1; light = 1.; }
		else light += .18;
	}
	vec4 clip = proj * vec4(p, 1.);
	gl_FragDepth = clip.z / clip.w * .5 + .5;
	color = ink(lum * light, red, smoothstep(-1., 13., p.y));
}`;

/** Loose blocks and sparks, as cubes. `a` is where and how big, `b` brightness, red and glow. */
export const cubeVertex = `#version 300 es
in vec3 v;
in vec3 normal;
in vec4 a;
in vec3 b;
uniform mat4 proj;
uniform vec3 sun;
out float lum;
out float red;
out float height;
void main() {
	vec3 p = a.xyz + v * a.w;
	height = p.y;
	lum = b.x * mix(.3 + .7 * max(dot(normal, sun), 0.), 1., b.z);
	red = b.y;
	gl_Position = proj * vec4(p, 1.);
}`;

export const cubeFragment = `#version 300 es
precision highp float;
in float lum;
in float red;
in float height;
out vec4 color;
${ink}
void main() { color = ink(lum, red, smoothstep(-1., 13., height)); }`;
