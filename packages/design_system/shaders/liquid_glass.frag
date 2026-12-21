#include <flutter/runtime_effect.glsl>

// Clear lake material: a cached lattice keeps the optical field inexpensive.
uniform vec2 resolution;
uniform float time;
uniform float strength;
uniform float night;
uniform float hover;
uniform float phase;
uniform vec2 pointer;
uniform vec3 tint;
uniform float background;
uniform vec2 press;
uniform float pressAge;
uniform vec2 wake;
uniform float daylightEvent;
uniform vec3 secondaryTint;
uniform float vibrant;
uniform float prismatic;
uniform sampler2D lattice;
out vec4 fragColor;

vec3 prismSpectrum(float t) {
  t = clamp(t, 0., 1.);
  vec3 c0 = vec3(1.00, .60, .44);
  vec3 c1 = vec3(1.00, .38, .74);
  vec3 c2 = vec3(.66, .44, 1.00);
  vec3 c3 = vec3(.28, .70, 1.00);
  vec3 c4 = vec3(.16, .94, .86);
  if (t < .25) return mix(c0, c1, t * 4.);
  if (t < .50) return mix(c1, c2, (t - .25) * 4.);
  if (t < .75) return mix(c2, c3, (t - .50) * 4.);
  return mix(c3, c4, (t - .75) * 4.);
}

float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3. - 2. * f);
  return texture(lattice, (mod(i, 128.) + f + .5) / 129.).r;
}
float field(vec2 p) { return .72 * noise(p) + .28 * noise(p * 1.83); }
void main() {
  vec2 uv = FlutterFragCoord().xy / resolution;
  uv.y = 1. - uv.y; // The approved WebGL specimen has a bottom-left origin.
  vec2 p = uv;
  p.x *= resolution.x / resolution.y;
  // These conditions are uniform across the surface: idle material does not
  // evaluate per-pixel hover/ripple math only to multiply the result by zero.
  if (hover > .00001) {
    vec2 touch = vec2(pointer.x, 1. - pointer.y);
    vec2 delta = uv - touch;
    vec2 aspect = vec2(resolution.x / resolution.y, 1.);
    vec2 local = delta * aspect;
    float vicinity = exp(-dot(local, local) * 9.) * hover;
    // The pointer displaces a reflection, rather than painting a light spot.
    p += (delta * .13 + vec2(wake.x, -wake.y) * .85) * vicinity;
  }
  float ripple = 0.;
  if (pressAge >= 0. && pressAge < 1.15) {
    vec2 fromPress = (uv - vec2(press.x, 1. - press.y)) * resolution;
    float distance = length(fromPress);
    float age = clamp(pressAge, 0., 1.15);
    float radius = 8. + 190. * (1. - pow(1. - age / 1.15, 2.));
    float band = (distance - radius) / 15.;
    ripple = exp(-band * band) * sin(band * 2.8) *
        max(0., 1. - pressAge / 1.15);
    p += fromPress / max(distance, 1.) * ripple * .065;
  }
  // Let the two currents visibly pass each other; the cached lattice keeps
  // that motion inexpensive.
  float flow = time * 2.8 + phase;
  vec2 drift = vec2(flow * .055, -flow * .034);
  vec2 warp = vec2(field(p * 1.15 + drift), field(p * 1.2 - drift * .85 + 7.));
  float lake = field(p * 1.65 + warp * 1.25 + drift);
  float ribbon = sin(uv.y * 5.2 + uv.x * 1.9 + lake * 4.2 - time * .52);
  float reflected = pow(max(ribbon, 0.), 3.);
  float colorPool = smoothstep(.36, .66, lake);
  float sheen = pow(max(sin(uv.x * 2.8 - uv.y * 4. + lake * 3. + time * .38), 0.), 8.);
  vec3 ice = mix(vec3(.76, .89, 1.), vec3(.65, .81, 1.), night);
  vec3 color;
  float alpha;
  if (prismatic > .5) {
    // Follow the card's warm-to-cool prism axis, gently refracted by the lake
    // field so caustics stay luminous instead of mixing opposite hues into grey.
    float axis = clamp(uv.x * .86 + (1. - uv.y) * .14 + (lake - .5) * .22 + sin(time * .42) * .04, 0., 1.);
    vec3 prism = prismSpectrum(axis);
    float caustic = reflected * .56 + sheen * .54 + max(ripple, 0.) * .35;
    if (night > .5) {
      color = mix(prism, vec3(1.), caustic * .48);
      alpha = (.055 + colorPool * .17 + reflected * .25 + sheen * .13 + max(ripple, 0.) * .085) * strength;
    } else {
      color = mix(prism, vec3(1.), .08 + caustic * .60);
      alpha = (.050 + colorPool * .155 + reflected * .21 + sheen * .12 + max(ripple, 0.) * .075) * strength;
    }
    alpha = clamp(max(0., alpha), 0., .58);
  } else if (vibrant > .5) {
    // Silky dual-tone flowing caustics layered over the vibrant gradient body.
    float blend = clamp((1. - uv.y) * .68 + uv.x * .32 + (colorPool - .5) * .36, 0., 1.);
    vec3 dual = mix(tint, secondaryTint, blend);
    float glow = reflected * .52 + sheen * .45;
    if (night > .5) {
      color = mix(dual, vec3(1.), glow * .34 + max(ripple, 0.) * .25);
      alpha = (.055 + colorPool * .14 + reflected * .17 + sheen * .075 + max(ripple, 0.) * .065) * strength;
    } else {
      color = mix(dual, vec3(1.), glow * .46 + max(ripple, 0.) * .30);
      alpha = (.045 + colorPool * .135 + reflected * .165 + sheen * .08 + max(ripple, 0.) * .06) * strength;
    }
    alpha = clamp(max(0., alpha), 0., .58);
  } else if (daylightEvent > .5) {
    // Keep category pigment pure and sunlit in daylight glass; avoid mixing
    // cold cyan ice into warm yellows/peaches which creates muddy olive tones.
    vec3 dual = mix(tint, secondaryTint, clamp((1. - uv.y) * .6 + uv.x * .35 + (colorPool - .5) * .3, 0., 1.));
    color = mix(dual, vec3(1.), .03 + .05 * (1. - colorPool) + reflected * .09 + sheen * .10 + max(ripple, 0.) * .13);
    alpha = (.032 + colorPool * .168 + reflected * .192 + sheen * .022 + max(ripple, 0.) * .05) * strength;
  } else {
    color = mix(tint * mix(.78, 1., night), ice, .16 + .32 * field(p + drift * .6));
    color = mix(color, vec3(1.), reflected * mix(.08, .34, night) + sheen * .16 + max(ripple, 0.) * .13);
    alpha = (.018 + colorPool * mix(.055, .16, night) + reflected * mix(.175, .07, night) + sheen * .025 + max(ripple, 0.) * .05) * strength;
    alpha *= mix(1., 1.12, night);
    alpha *= mix(1., .52, background);
  }
  fragColor = vec4(color * alpha, alpha); // Flutter requires premultiplied RGB.
}
