// One compute kernel for CUDA and HIP. Nodes are in preorder with escape links,
// so a ray uses constant stack space independent of the number of atoms.
#ifdef __HIPCC__
#include <hip/hip_runtime.h>
#define gpu(name) hip##name
#else
#include <cuda_runtime.h>
#define gpu(name) cuda##name
#endif
#include <cmath>
#include <cstdio>

struct Vec { float x, y, z; };
__device__ Vec operator+(Vec a, Vec b) { return {a.x+b.x, a.y+b.y, a.z+b.z}; }
__device__ Vec operator-(Vec a, Vec b) { return {a.x-b.x, a.y-b.y, a.z-b.z}; }
__device__ Vec operator*(Vec a, float s) { return {a.x*s, a.y*s, a.z*s}; }
__device__ Vec operator*(Vec a, Vec b) { return {a.x*b.x, a.y*b.y, a.z*b.z}; }
__device__ float dot(Vec a, Vec b) { return a.x*b.x + a.y*b.y + a.z*b.z; }
__device__ Vec unit(Vec v) { return v * rsqrtf(fmaxf(dot(v,v),1.e-20f)); }
__device__ Vec reciprocal(Vec v) {
    return {1.f/(v.x==0 ? 1.e-25f : v.x), 1.f/(v.y==0 ? 1.e-25f : v.y), 1.f/(v.z==0 ? 1.e-25f : v.z)};
}
struct Node { Vec lo, hi; int next, start, end; };
struct Atom { Vec center; float radius; Vec color; float roughness, metal; };
struct Camera { Vec right, up, forward, origin, sun, intensity; float farClip; };
static_assert(sizeof(Node)==36 && sizeof(Atom)==36 && sizeof(Camera)==76, "Unexpected layout");

__device__ int hit(const Node* nodes, const Atom* atoms, Vec origin, Vec ray, float &depth) {
    Vec inv = reciprocal(ray);
    int closest = -1;
    for (int i=0; i<nodes[0].next;) {
        Node n = nodes[i];
        Vec a = (n.lo-origin)*inv, b = (n.hi-origin)*inv;
        float enter = fmaxf(fminf(a.x,b.x), fmaxf(fminf(a.y,b.y), fminf(a.z,b.z)));
        float exit = fminf(fmaxf(a.x,b.x), fminf(fmaxf(a.y,b.y), fmaxf(a.z,b.z)));
        if (exit < fmaxf(enter,0.f) || enter > depth) { i=n.next; continue; }
        for (int j=n.start; j<n.end; ++j) {
            Vec delta = atoms[j].center-origin;
            float t = dot(delta,ray);
            Vec perpendicular = delta-ray*t;
            float d = atoms[j].radius*atoms[j].radius-dot(perpendicular,perpendicular);
            if (d<0.f) continue;
            float distance = t-sqrtf(d);
            if (distance>0.f && distance<depth) { depth=distance; closest=j; }
        }
        ++i;
    }
    return closest;
}
__device__ float random01(unsigned &seed) {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    return (seed >> 8) * (1.f/16777216.f);
}
__device__ unsigned char srgb(float f) {
    f=fminf(1.f,fmaxf(0.f,f));
    return (unsigned char)(255.f*(f<=0.0031308f ? 12.92f*f : 1.055f*powf(f,1.f/2.4f)-0.055f)+0.5f);
}
__global__ void draw(const Node* nodes, const Atom* atoms, const Camera* camera,
                     int width, int height, int samples, uchar4* pixels) {
    int index=blockIdx.x*blockDim.x+threadIdx.x;
    if (index>=width*height) return;
    Camera c=*camera;
    unsigned seed=(index+1u)*2654435761u;
    Vec sum={0,0,0};
    int covered=0;
    for (int s=0; s<samples; ++s) {
        float u=2.f*((index%width)+random01(seed))/width-1.f;
        float v=1.f-2.f*((index/width)+random01(seed))/height;
        Vec origin=c.origin+c.right*u+c.up*v;
        float depth=c.farClip;
        int id=hit(nodes, atoms, origin, c.forward, depth);
        if (id<0) continue;
        ++covered;
        Atom atom=atoms[id];
        Vec position=origin+c.forward*depth;
        Vec n=unit(position-atom.center);
        Vec jitter={random01(seed)-.5f,random01(seed)-.5f,random01(seed)-.5f};
        Vec sun=unit(c.sun+jitter*.16f);
        float diffuse=fmaxf(0.f,dot(n,sun));
        float shadowDepth=1.e25f;
        if (diffuse>0 && hit(nodes,atoms,position+n*(atom.radius*1.e-4f),sun,shadowDepth)>=0) diffuse=0;
        float exponent=2.f/fmaxf(.002f,atom.roughness*atom.roughness);
        float shine=powf(fmaxf(0.f,dot(n,unit(sun-c.forward))),exponent);
        Vec white={1,1,1};
        Vec specular=atom.color*atom.metal+white*(1-atom.metal);
        sum=sum+atom.color*.32f+(atom.color*(.36f-.18f*atom.metal)+specular*shine)*c.intensity*diffuse;
    }
    Vec color=sum*(1.f/fmaxf(1.f,float(covered)));
    pixels[index]=make_uchar4(srgb(color.x),srgb(color.y),srgb(color.z),(255*covered+samples/2)/samples);
}

extern "C" int render(const Node* tree, int count, const Atom* atoms, int size, const Camera* eye,
                      int width, int height, int samples, uchar4* pixels) {
    Node* nodes=nullptr;
    Atom* spheres=nullptr;
    Camera* camera=nullptr;
    uchar4* output=nullptr;
    int status=0;
    size_t bytes=sizeof(uchar4)*width*height;
#define CHECK(call) do { auto code=(call); if(code!=0) { status=int(code); fprintf(stderr,"%s\n",gpu(GetErrorString)(code)); goto finish; } } while(0)
    CHECK(gpu(Malloc)((void**)&nodes, sizeof(Node)*count));
    CHECK(gpu(Malloc)((void**)&spheres, sizeof(Atom)*size));
    CHECK(gpu(Malloc)((void**)&camera,sizeof(Camera)));
    CHECK(gpu(Malloc)((void**)&output,bytes));
    CHECK(gpu(Memcpy)(nodes,tree,sizeof(Node)*count,gpu(MemcpyHostToDevice)));
    CHECK(gpu(Memcpy)(spheres,atoms,sizeof(Atom)*size,gpu(MemcpyHostToDevice)));
    CHECK(gpu(Memcpy)(camera,eye,sizeof(Camera),gpu(MemcpyHostToDevice)));
    draw<<<(width*height+127)/128,128>>>(nodes,spheres,camera,width,height,samples,output);
    CHECK(gpu(GetLastError)());
    CHECK(gpu(Memcpy)(pixels,output,bytes,gpu(MemcpyDeviceToHost)));
finish:
    gpu(Free)(nodes);
    gpu(Free)(spheres);
    gpu(Free)(camera);
    gpu(Free)(output);
    return status;
}
