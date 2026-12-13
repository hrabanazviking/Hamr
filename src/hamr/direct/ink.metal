// Authored vertex colours are display sRGB. Local patterns live in the mesh.
#include <metal_stdlib>
using namespace metal;
struct Uniforms { float4 row[4]; uint idMode; };
struct Fragment {
    float4 pos [[position]];
    float3 normal, color;
    uint role [[flat]];
};
vertex Fragment evaluated(uint i [[vertex_id]],
    device const packed_float3 *points [[buffer(0)]], device const uint4 *indices [[buffer(1)]],
    device const float4 *normal [[buffer(2)]], device const float4 *color [[buffer(3)]],
    constant Uniforms &u [[buffer(4)]]) {
    uint4 f=indices[i/3];
    float4 v=float4(float3(points[f[i%3]]),1);
    return {float4(dot(u.row[0],v),dot(u.row[1],v),dot(u.row[2],v),1),
            normal[i].xyz,color[i].rgb,f.w};
}
fragment float4 surface(Fragment f [[stage_in]],constant Uniforms &u [[buffer(4)]]) {
    float3 n=normalize(f.normal+float3(0,0,1.e-7));
    float3 view=-normalize(u.row[2].xyz);
    if(dot(n,view)<0)n=-n;
    float key=dot(n,normalize(float3(-.63,-.89,.52)));
    float facing=saturate(dot(n,view)),sun=smoothstep(-.09,.02,key);
    float3 c=f.color;
    uint id=f.role;
    if(id==1||id==2){  // skin / soft skin
        c*=mix(float3(.96,.73,.78),float3(1.02,1.02,1.01),mix(1.f,sun,id==2?.18:.65));
        c=mix(float3(.35,.14,.23),c,smoothstep(.075,.29,facing));
    } else if(id==8||id==9){  // strand volume
        c*=.81+.15*sun+.085*key;
        c=mix(c,float3(1,.91,.99),.50*pow(saturate(key),6.f));
        c=mix(float3(.21,.11,.29),c,smoothstep(.20,.47,facing));
    } else if(id==13){  // metal
        c*=float3(.93,.88,.82)*(.64+.44*sun+.12*key);
        c=mix(c,float3(1,.99,.87),smoothstep(.77,.95,key));
        c=mix(float3(.34,.15,.22),c,smoothstep(.04,.38,facing));
    } else if(id==0||(id>=11&&id<=17)){  // opaque fabric or matte
        c*=.81+.13*sun+.12*key;
        c=mix(float3(.115,.055,.17),c,smoothstep(.02,.32,facing));
    }
    c=saturate(c);
    return float4(select(c/12.92f,pow((c+.055f)/1.055f,2.4f),c>.04045f),1);
}
