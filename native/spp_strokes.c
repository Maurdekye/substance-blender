/* Ordered brush coverage and premultiplied RGBA for the optional Windows build.
 * The caller owns the buffers. No file access or global state.
 */
#include <stddef.h>
#include <stdint.h>
#include <math.h>

#if defined(_WIN32)
#  define SPP_EXPORT __declspec(dllexport)
#else
#  define SPP_EXPORT __attribute__((visibility("default")))
#endif

static double unit(double v) {
    return v <= 0.0 ? 0.0 : (v >= 1.0 ? 1.0 : v);
}

static double bitmap(const float *tip, size_t w, size_t h, double x, double y) {
    double u = (x + 1.0) * (0.5 * (double)w) - 0.5;
    double v = (y + 1.0) * (0.5 * (double)h) - 0.5;
    if (!(u >= -0.5 && u < (double)w - 0.5 && v >= -0.5 && v < (double)h - 0.5)) return 0.0;
    u = fmax(0.0, fmin(u, (double)(w - 1)));
    v = fmax(0.0, fmin(v, (double)(h - 1)));
    const size_t i = (size_t)u, j = (size_t)v;
    const size_t m = i + 1 < w ? i + 1 : i;
    const size_t n = j + 1 < h ? j + 1 : j;
    const double a = u - (double)i, b = v - (double)j;
    return (1.0-a) * ((1.0-b)*tip[j*w+i]+b*tip[n*w+i]) +
                 a * ((1.0-b)*tip[j*w+m]+b*tip[n*w+m]);
}

static double shape(double u, double v, double ax, double ay,
                    int kind, double hard, double step) {
    const double x = u / ax, y = v / ay;
    const double d = kind == 2 ? fmax(fabs(x),fabs(y)) : sqrt(x*x + y*y);
    if (1.0 - hard <= step) return unit((1.0 - d)/step + 0.5);
    const double t = unit((1.0 - d)/(1.0 - hard));
    return kind == 1 ? t : t*t*(3.0-2.0*t);
}

/* Buffer lengths are element counts. Each dab contains UV, radius, opacity,
 * cosine and sine. Reject malformed calls before modifying a single pixel.
 */
SPP_EXPORT int spp_dabs_v1(
    float *canvas, size_t capacity, size_t size,
    const float *rgba, size_t colors, int kind, double hard, double ax, double ay,
    const double *dabs, size_t values,
    const float *tip, size_t length, size_t w, size_t h)
{
    if (!canvas || !size || size>8192 || capacity!=size*size*4) return 0;
    if (!rgba || colors!=4 || !dabs || !values || values>256*6 || values%6) return 0;
    if (kind<0 || kind>3 || !isfinite(hard) || hard<0 || hard>1) return 0;
    if (!isfinite(ax) || !isfinite(ay) || ax<1e-8 || ay<1e-8) return 0;
    if (tip) {
        if (kind!=3 || !w || !h || w>8192 || h>8192 || length!=w*h) return 0;
    } else if (length || w || h) return 0;
    for (size_t c=0; c<4; ++c) if (!isfinite(rgba[c])) return 0;
    for (size_t pos=0; pos<values; pos+=6) {
        const double *p=dabs+pos;
        for (size_t j=0; j<6; ++j) if (!isfinite(p[j])) return 0;
        if (p[2]<0.0 || p[3]<0.0 || p[3]>1.0 || fabs(p[4])>1 || fabs(p[5])>1) return 0;
    }
    const int side = (int)size;
    for (size_t pos=0; pos<values; pos+=6) {
        const double *p=dabs+pos;
        if (p[3]==0 || fabs(p[0])>2 || fabs(p[1])>2) continue;
        const double x=p[0]*side-0.5, y=p[1]*side-0.5;
        const double r=fmin(fmax(p[2]*side,0.7),side*0.5);
        const double extent=(kind==2 || kind==3) ? r*1.415 : r;
        int x0=(int)(x-extent), x1=(int)(x+extent)+2;
        int y0=(int)(y-extent), y1=(int)(y+extent)+2;
        if (x0<0) x0=0;
        if (y0<0) y0=0;
        if (x1>side) x1=side;
        if (y1>side) y1=side;
        for (int j=y0; j<y1; ++j) {
            const double dy=(j-y)/r;
            for (int i=x0; i<x1; ++i) {
                const double dx=(i-x)/r;
                const double u=p[4]*dx+p[5]*dy, v=p[4]*dy-p[5]*dx;
                const double a = p[3] * (tip ? bitmap(tip,w,h,u,v)
                                             : shape(u,v,ax,ay,kind,hard,1.0/r));
                if (!a) continue;
                float *pixel=canvas+((size_t)j*size+(size_t)i)*4;
                for (size_t c=0; c<4; ++c) {
                    const float difference=rgba[c]-pixel[c];
                    pixel[c]=(float)((double)pixel[c]+a*(double)difference);
                }
            }
        }
    }
    return 1;
}
