#include <flutter/runtime_effect.glsl>

// The same clear body and reflection as desktop, with two broad currents
// instead of a sampled noise field. No texture reads on the phone's full
// viewport, even while scrolling with a finger down.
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

void main() {
  vec2 uv = FlutterFragCoord().xy / resolution;
  vec2 p = uv;
  float ripple = 0.;
  if (hover > .001) {
    vec2 delta = uv - pointer;
    vec2 local = delta * resolution / min(resolution.x, resolution.y);
    float weight = max(0., 1. - dot(local, local) * 5.);
    p += (delta * .16 + wake * .65) * weight * weight * hover;
  }
  if (pressAge >= 0. && pressAge < .85) {
    vec2 delta = (uv - press) * resolution;
    float life = 1. - pressAge / .85;
    float radius = 7. + 115. * (1. - life * life);
    // A soft ring with a darker inner edge, measured in logical pixels.
    float band = length(delta) - radius;
    float crest = max(0., 1. - abs(band) * .10);
    float trough = max(0., 1. - abs(band + 9.) * .12);
    ripple = (crest * crest - trough * trough * .48) * life;
    p += delta / resolution * ripple * .07;
  }
  vec2 q = vec2(p.x, 1. - p.y);
  float pool = .5 + .5 * sin(q.x * 3.8 - q.y * 3. + phase - time * .72);
  float current = sin(q.y * 5.2 + q.x * 1.9 + pool * 2.6 - time * .65);
  float ribbon = max(current, 0.);
  ribbon *= ribbon * ribbon;
  float sheen = max(sin(q.x * 3.6 - q.y * 4.8 + pool + time * .43), 0.);
  sheen *= sheen;
  sheen *= sheen;

  vec3 ice = mix(vec3(.76, .89, 1.), vec3(.65, .81, 1.), night);
  vec3 color;
  float alpha;
  if (prismatic > .5) {
    float axis = clamp(uv.x * .86 + uv.y * .14 + (pool - .5) * .20 + sin(time * .42) * .04, 0., 1.);
    vec3 prism = prismSpectrum(axis);
    float caustic = ribbon * .56 + sheen * .54 + max(0., ripple) * .35;
    if (night > .5) {
      color = mix(prism, vec3(1.), caustic * .48);
      alpha = (.052 + pool * .165 + ribbon * .24 + sheen * .125 + ripple * .08) * strength;
    } else {
      color = mix(prism, vec3(1.), .08 + caustic * .60);
      alpha = (.048 + pool * .15 + ribbon * .20 + sheen * .115 + ripple * .07) * strength;
    }
    alpha = clamp(max(0., alpha), 0., .56);
  } else if (vibrant > .5) {
    float blend = clamp(uv.y * .68 + uv.x * .32 + (pool - .5) * .32, 0., 1.);
    vec3 dual = mix(tint, secondaryTint, blend);
    float glow = ribbon * .52 + sheen * .45;
    if (night > .5) {
      color = mix(dual, vec3(1.), glow * .34 + max(0., ripple) * .25);
      alpha = (.050 + pool * .135 + ribbon * .165 + sheen * .070 + ripple * .065) * strength;
    } else {
      color = mix(dual, vec3(1.), glow * .46 + max(0., ripple) * .30);
      alpha = (.042 + pool * .130 + ribbon * .160 + sheen * .075 + ripple * .06) * strength;
    }
    alpha = clamp(max(0., alpha), 0., .56);
  } else if (daylightEvent > .5) {
    // Keep daylight pigments pure without cyan-ice dilution on warm tones.
    vec3 dual = mix(tint, secondaryTint, clamp(uv.y * .6 + uv.x * .35 + (pool - .5) * .3, 0., 1.));
    color = mix(dual, vec3(1.), .03 + .05 * (1. - pool) + ribbon * .09 + sheen * .10);
    alpha = .032 + pool * .162 + ribbon * .190 + sheen * .021 + ripple * .045;
    alpha = max(0., alpha) * strength;
  } else {
    vec3 dual = mix(tint, secondaryTint, clamp(uv.y * .5 + pool * .45, 0., 1.));
    color = mix(dual * mix(.84, 1., night), ice, .12 + .26 * pool);
    color = mix(color, vec3(1.), ribbon * mix(.08, .28, night) + sheen * .10);
    alpha = .020 + pool * mix(.061, .141, night)
        + ribbon * mix(.146, .084, night) + sheen * .019 + ripple * .042;
    alpha = max(0., alpha) * strength * mix(1., 1.12, night) * mix(1., .52, background);
  }
  fragColor = vec4(color * alpha, alpha);
}
