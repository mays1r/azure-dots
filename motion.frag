// Short directional shutter for niri 26.04. Work only during open and close.
// Sample the premultiplied surface, including shadows, along its actual path.
vec4 lumen_sample(vec2 point) {
    vec2 uv = (niri_geo_to_tex * vec3(point, 1.0)).xy;
    if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) {
        return vec4(0.0);
    }
    return texture2D(niri_tex, uv);
}

vec4 @KIND@_color(vec3 coords_geo, vec3 size_geo) {
    float t = @PROGRESS@;
    float distance_left = 1.0 - t;
    vec2 direction = vec2(0.0, min(32.0 / size_geo.y, 0.15));
    vec2 pivot = vec2(0.5, 0.65);
    vec2 point = coords_geo.xy - pivot - direction * distance_left;
    float zoom = 1.0 - distance_left * 0.048;
    vec2 source = point / zoom + pivot;
    if (distance_left < 0.012) return lumen_sample(source) * t;
    vec2 velocity = (direction + (source - pivot) * 0.048) / zoom;
    vec2 step_uv = velocity * 0.055 * sqrt(distance_left);
    vec4 color = lumen_sample(source) * 0.36;
    color += (lumen_sample(source - step_uv) + lumen_sample(source + step_uv)) * 0.22;
    color += (lumen_sample(source - 2.0 * step_uv) + lumen_sample(source + 2.0 * step_uv)) * 0.10;
    return color * smoothstep(0.0, 0.87, t);
}
