#include <metal_stdlib>
using namespace metal;
struct Uniforms { float4 row[4]; uint idMode; };
struct Fragment {
    float4 pos [[position]];
    float3 normal;
    float3 color;
    uint slot [[flat]];
};
vertex Fragment evaluated(uint i [[vertex_id]],
    device const packed_float3 *p [[buffer(0)]], device const uint4 *indices [[buffer(1)]],
    device const float4 *normal [[buffer(2)]], device const float4 *color [[buffer(3)]],
    constant Uniforms &u [[buffer(4)]]) {
    uint4 f = indices[i/3];
    float4 v = float4(float3(p[f[i%3]]),1.0);
    Fragment o;
    o.pos = float4(dot(u.row[0],v),dot(u.row[1],v),dot(u.row[2],v),dot(u.row[3],v));
    o.normal = normal[i].xyz;
    o.color = color[i].rgb;
    o.slot = f.w;
    return o;
}
fragment float4 surface(Fragment f [[stage_in]],constant Uniforms &u [[buffer(4)]]) {
    if (u.idMode) {
        float x = (float(f.slot+32)/255.0f+.055f)/1.055f;
        return float4(float3(pow(x,2.4f)),1);
    }
    float3 n = f.normal * rsqrt(max(dot(f.normal,f.normal),1e-24f));
    return float4(f.color*(.74f+.34f*dot(n,float3(-.36f,-.8f,.48f))),1);
}
