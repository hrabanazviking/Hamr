// Astrally shore 1. Camera rays and reflected rays use the same world-space scene.
// All lighting up to the display transform is scene-linear RGB.
#include <metal_stdlib>
using namespace metal;
typedef constant float4 *Packet;

float hash2(float2 p) {
    float3 a=fract(p.xyx*float3(.1031,.1030,.0973));
    a+=dot(a,a.yzx+33.33);
    return fract((a.x+a.y)*a.z);
}
float value(float2 p) {
    float2 i=floor(p), f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash2(i),hash2(i+float2(1,0)),f.x),
               mix(hash2(i+float2(0,1)),hash2(i+1.),f.x),f.y);
}
float fbm(float2 p) {
    float v=0.;
    for(int i=0;i<5;++i) {
        v+=value(p)*(.518/float(1<<i));
        p=float2(1.7*p.x-1.23*p.y,1.23*p.x+1.7*p.y)+17.39;
    }
    return v;
}
float2 spin(float2 p,float a) {
    return float2(cos(a)*p.x-sin(a)*p.y,sin(a)*p.x+cos(a)*p.y);
}
float3 sunset(float3 d, Packet u) {
    float3 sun=u[2].xyz, key=u[3].xyz*u[2].w;
    float h=max(d.z,0.), a=length(d-sun);
    float3 horizon=mix(u[6].rgb,u[3].xyz,.84);
    float3 sky=mix(horizon*1.29,u[9].rgb*float3(.76,.73,.85),smoothstep(.03,.44,h));
    float angle=atan2(d.x-sun.x,d.z-sun.z);
    float spoke=value(float2(angle*29.,3.))*.65+value(float2(angle*11.,8.))*.35;
    sky*=1.-.079*spoke*smoothstep(.02,.19,a);
    sky+=key*(.068*exp(-a*2.8)+.23*exp(-a*10.)+.75*exp(-a*74.));
    float2 uv=d.xy/(h+.16);
    float veil=smoothstep(.41,.7,fbm(uv*float2(1.43,4.21)+u[7].z*.019+u[1].w*.009));
    sky=mix(sky,mix(float3(.21,.25,.31),key*.33,exp(-a*3.)),veil*.51);
    return sky+key*14.*(1.-smoothstep(.009,.0105,a));
}
// Analytic height-strip intersection, with fine talus and fir silhouettes.
float3 landscape(float3 o,float3 d,Packet u,thread float& limit) {
    float3 key=u[2].w*u[3].rgb;
    float3 out=0.;
    for(int j=0;j<4;j++) {
        float4 ridge=u[10+j];
        float t=(ridge.x-o.y)/d.y;
        if(t<=0.||t>=limit) continue;
        float3 p=o+d*t;
        float s=40.*(p.x-ridge.y)/(ridge.z-ridge.y);
        if(s<0. || s>=40.) continue;
        int i=56+41*j+int(s);
        float z=mix(u[i/4][i%4],u[(i+1)/4][(i+1)%4],fract(s));
        float2 seed=float2(p.x,u[7].z*.031+float(j)*6.);
        z=max(0.,z+(fbm(seed*.84)-.5)*min(2.7,z*.85));
        float crown=p.x*8.7+j*14.;
        float detail=hash2(float2(floor(crown),float(j)));
        float needles=value(p.xz*55.);
        float canopy=(.08+.48*detail)*(.38+.67*needles)*(1.-abs(fract(crown)-.5)*1.8);
        canopy*=smoothstep(.05,.44,z);
        if(p.z>z+canopy+.17 || p.z<-.01) continue;
        float band=exp(-p.z*.64)*(.52+.8*fbm(p.xz*float2(.21,1.8)+j));
        float haze=1.-exp(-u[6].w*t*(.78+.71*band));
        float crest=fbm(p.xz*float2(.87,.28)+float(j)*3.5);
        float glow=exp(-3.9*length(d-u[2].xyz));
        float3 terrain=mix(float3(.016,.036,.048),float3(.076,.124,.19),
                           saturate(p.z*.17))*(.15+crest*1.6);
        float3 mist=mix(u[6].rgb*.65*float3(.64,.83,1.17),key*.28,glow*.95);
        float shaft=value(float2((d.x-u[2].x)*50.+d.z*.91,2.))-.5;
        out=mix(terrain,mist,haze)+key*(.029*glow+shaft*.012);
        out=mix(out,mist*.67,saturate(1.-p.z*2.)*.76);
        limit=t;
    }
    for(int i=0;i<clamp(int(u[8].z),0,40);i++) {
        float4 tree=u[87+i];
        float t=(tree.y-o.y)/d.y;
        if(t<0.||t>=limit) continue;
        float3 pt=o+t*d-tree.xyz;
        float2 q=pt.xz/tree.w;
        float island=.074-.081*pow(abs(q.x)*2.55,2.)+.017*value(pt.xz*4.);
        if(abs(q.x)>.56 || q.y<0. || q.y>1.) continue;
        float wind=u[7].x*.012*q.y*q.y*sin(u[1].w*1.7+tree.x*1.03);
        float x=abs(q.x-wind);
        float branch=(.128+.084*hash2(tree.xy+2.))*(1.-q.y);
        float twigs=fract(q.y*(12.+6.*hash2(tree.xy))+5.*x+.23*value(pt.xz*6.));
        branch*=.34+.75*twigs;
        float needles=value(pt.xz*32.+5.);
        if(q.y>island && x>.009*(1.-q.y) && (q.y<.075 || x>branch*(.6+.93*needles))) continue;
        float3 fir=float3(.015,.049,.035)*(.12+1.64*fbm(pt.xz*4.)+x*needles*3.);
        float haze=1.-exp(-t*u[6].w*(.71+.81*exp(-2.4*pt.z)));
        out=mix(fir,mix(u[6].rgb*.27*float3(.68,.82,1.),key*.11,exp(-5.*length(d-u[2].xyz))),haze);
        limit=t;
    }
    return limit<1.e5?out:sunset(d,u);
}
float stoneField(float3 q,float seed) {
    // Eroded, rounded slabs in normalized boulder space.
    q.x+=q.z*.18*sin(seed); q.y+=q.z*.19*cos(seed);
    float3 a=abs(q);
    float body=pow(dot(a*a,a*a),.25)-.927+.13*a.z*a.x;
    float planes=max(dot(q,float3(.29,-.13,.94))-.77,dot(q,float3(-.58,-.39,.82))-.96);
    float2 uv=q.xy+float2(.41,-.69)*q.z+seed*.051;
    return max(body,planes)+.22*(fbm(uv*2.9)-.5);
}
float3 stones(float3 o,float3 d, Packet u,thread float& limit,float3 under) {
    int best=-1;
    for(int i=0;i<clamp(int(u[8].x),0,12);++i) {
        float4 b=u[55+i*2],size=u[56+i*2];
        float3 e=o-b.xyz;
        float radius=length(size.xyz);
        float tc=-dot(e,d);
        float disc=tc*tc-dot(e,e)+radius*radius;
        if(disc<0.||tc+radius<0.||tc-radius>limit) continue;
        float3 q=float3(spin(e.xy,-b.w),e.z)/size.xyz;
        float3 r=float3(spin(d.xy,-b.w),d.z)/size.xyz;
        float3 a=(-1.11-q)/r, c=(1.11-q)/r;
        float3 lo=min(a,c),hi=max(a,c);
        float t=max(.0005,max(lo.x,max(lo.y,lo.z)));
        float last=min(limit,min(hi.x,min(hi.y,hi.z)));
        float dt=.79/length(r);
        for(int j=0;j<21 && t<last;++j) {
            float f=stoneField(q+t*r,size.w);
            if(f<.0016) { best=i; limit=t; break; }
            t+=dt*f;
        }
    }
    if(best<0) return under;
    float4 b=u[55+best*2],size=u[56+best*2];
    float3 p=o+d*limit;
    float3 q=p-b.xyz;
    q=float3(spin(q.xy,-b.w),q.z)/size.xyz;
    float2 a=float2(.006,0);
    float3 grad=float3(stoneField(q+a.xyy,size.w)-stoneField(q-a.xyy,size.w),
                       stoneField(q+a.yxy,size.w)-stoneField(q-a.yxy,size.w),
                       stoneField(q+a.yyx,size.w)-stoneField(q-a.yyx,size.w))/size.xyz;
    float3 n=normalize(float3(spin(grad.xy,b.w),grad.z));
    float2 st=p.xz+float2(.77,.55)*p.y+size.w*.013;
    float fleck=value(st*490.);
    float veins=fbm(st*float2(8.,25.));
    float wet=saturate(u[5].a*(1.14-p.z*.74+.34*(veins-.5)));
    float quartz=smoothstep(.69,.8,fbm(st*float2(5.,45.)+veins*1.7));
    float fracture=1.-smoothstep(.0,.068,abs(fbm(st*float2(1.,12.)+veins*.4)-.51));
    float3 mineral=u[5].rgb*(.41+veins*1.25+fleck*.51-.28*fracture)+.18*quartz;
    float moss=smoothstep(.46,.68,fbm(st*8.)+.13*(fleck-.5))*saturate(n.z*3.)*smoothstep(.08,.32,p.z);
    mineral=mix(mineral,float3(.144,.173,.05),moss)*(1.-.62*wet);
    float ao=.32+.68*smoothstep(-.03,.12,p.z);
    float3 l=u[2].xyz;
    float3 incidence=u[3].rgb*u[2].w;
    float3 refl=reflect(d,n);
    float spec=pow(saturate(dot(refl,l)),60.+330.*wet);
    float edge=pow(1.-saturate(dot(n,-d)),4.);
    float3 light=mix(u[9].rgb,u[3].rgb,.25)*(.41+.57*n.z)+incidence*saturate(dot(n,l))*.28;
    float3 shine=(.035+edge*.41)*mix(u[9].rgb,u[6].rgb,.5)*smoothstep(-.33,.3,refl.z);
    return ao*(mineral*max(light,.04)+wet*(shine+spec*incidence*.74))+.055*edge*mineral;
}
float3 reeds(float3 o,float3 d,Packet u,thread float& limit,float3 under) {
    float3 col=under;
    for(int i=0;i<clamp(int(u[8].y),0,8);++i) {
        float4 tuft=u[79+i];
        float t=(tuft.y-o.y)/d.y;
        if(t<=0. || t>limit) continue;
        float2 q=(o+t*d-tuft.xyz).xz/tuft.w;
        if(q.y<0. || q.y>1.15 || abs(q.x)>.65) continue;
        for(int j=0;j<40;j++) {
            float2 rng=float2(float(j)+u[7].z*.11,tuft.x*4.);
            float h=.44+.66*hash2(rng);
            float s=q.y/h;
            if(s>1.) continue;
            float lean=hash2(rng+2.)-.5;
            float flick=u[7].x*(.056+.073*sin(2.7*u[1].w+float(j)*.22+tuft.y));
            float x=lean*(.29+.88*s-.44*s*s)+s*s*flick+sin(s*4.+rng.x)*s*.021;
            float width=(.0031+.0041*hash2(rng+.38))*(1.-s*s);
            if(abs(x-q.x)>width) continue;
            float k=hash2(rng+4.);
            col=mix(float3(.025,.066,.018),float3(.57,.38,.105),k*k*k)*(.09+1.05*s);
            col*=u[3].rgb*u[2].w*.27;
            limit=t;
            break;
        }
    }
    return col;
}
float3 world(float3 o,float3 d,Packet u) {
    float t=1.e6;
    float3 color=landscape(o,d,u,t);
    color=stones(o,d,u,t,color);
    return reeds(o,d,u,t,color);
}
float3 lake(float3 p,float3 d, Packet u,float depth) {
    float t=u[1].w;
    float2 uv=p.xy;
    float fade=1./(1.+depth*.075);
    float2 tilt=0.;
    float2 k=float2(2.51,14.24);
    float2 shift=float2(u[7].z*.032,0);
    float amp=.018;
    for(int i=0;i<8;i++) {
        float phase=dot(uv,k)+t*sqrt(9.81*length(k))*.45+value(uv*float2(1.,2.3)+float(i)+shift)*4.2;
        float weight=1./(1.+depth*.00019*length(k));
        tilt+=normalize(k)*cos(phase)*amp*weight;
        k=spin(k*1.59,(i%2==0?.46:-.64));
        amp*=.91;
    }
    float chop=value(uv*float2(3.1,8.2)+shift+t*.34);
    float2 slope=tilt*u[7].y*(.59+u[7].x)*(.53+chop)*(.52+fade);
    float3 n=normalize(float3(slope,1.));
    float3 r=reflect(d,n);
    r.z=max(.0001,r.z);
    float3 reflected=world(p,normalize(r),u);
    float F=.021+.979*pow(1.-saturate(-dot(n,d)),5.);
    float3 key=u[2].w*u[3].rgb;
    float gloss=pow(saturate(dot(r,u[2].xyz)),mix(2600.,32.,u[4].w));
    float3 bottom=u[4].rgb*(.65+.77*fbm(uv*5.));
    float contact=1.;
    for(int j=0;j<clamp(int(u[8].x),0,12);++j) {
        float4 b=u[55+j*2],size=u[56+j*2];
        float2 v=spin(p.xy-b.xy,-b.w)/size.xy;
        contact=min(contact,smoothstep(.72,1.52,length(v)));
    }
    float3 water=mix(bottom,reflected*(1.-.25*u[4].w),F)+.31*gloss*key*F;
    float mist=(1.-exp(-u[6].w*max(0.,depth-7.)))*.55;
    float3 scatter=mix(u[6].rgb*.44,key*.21,exp(-4.5*length(d-u[2].xyz)));
    water=mix(water,scatter,mist);
    return water*(.46+.54*contact);
}
float3 radiance(float3 eye,float3 d,Packet u) {
    float t=d.z<-.0001?-eye.z/d.z:1.e6;
    if(t>=1.e5) return world(eye,d,u);
    float edge=t;
    float3 far=landscape(eye,d,u,edge);
    if(edge<t) {
        far=stones(eye,d,u,edge,far);
        return reeds(eye,d,u,edge,far);
    }
    float3 col=stones(eye,d,u,t,float3(-1.));
    col=reeds(eye,d,u,t,col);
    return col.x>=0.?col:lake(eye+t*d,d,u,t);
}

kernel void traceScene(texture2d<float,access::write> hdr [[texture(0)]],
                       texture2d<float,access::write> bright [[texture(1)]],
                       Packet u [[buffer(0)]],uint2 gid [[thread_position_in_grid]]) {
    float2 size=float2(hdr.get_width(),hdr.get_height());
    if(any(gid>=uint2(size))) return;
    float3 eye=u[0].xyz;
    float3 forward=normalize(u[1].xyz-eye);
    float3 right=normalize(cross(forward,float3(0,0,1)));
    float3 up=cross(right,forward);
    int samples=clamp(int(u[8].w),1,12);
    float3 color=0.;
    for(int i=0;i<samples;i++) {
        float2 subpixel=float2((float(i)+.5)/float(samples),fract(float(i)*.61803399+.25));
        float2 film=(2.*(float2(gid)+subpixel)-size)/size.x*tan(u[0].w*(M_PI_F/360.f));
        float3 dir=normalize(forward+film.x*right-film.y*up);
        color+=radiance(eye,dir,u);
    }
    color*=exp2(u[3].w)/float(samples);
    hdr.write(float4(color,1),gid);
    bright.write(float4(min(max(color-.82,0.),5.),1.),gid);
}

kernel void finishScene(texture2d<float,access::read> hdr [[texture(0)]],
                        texture2d<float,access::read> blur [[texture(1)]],
                        texture2d<float,access::write> dst [[texture(2)]],
                        Packet u [[buffer(0)]],uint2 gid [[thread_position_in_grid]]) {
    if(gid.x>=hdr.get_width() || gid.y>=hdr.get_height()) return;
    float3 c=saturate(hdr.read(gid).rgb+u[7].w*blur.read(gid).rgb);
    float3 display=select(c*12.92,1.055*pow(c,float3(1./2.4))-.055,c>.0031308);
    dst.write(float4(display,1),gid);
}
