"""Roxxe Engine's graphics-chip (GPU) programs, in Metal (Apple's GPU language). They are compiled on the Mac when
the engine starts, so one app works on any Mac GPU (Intel, AMD Radeon, Apple). Same math as csrc/clickengine.cpp.

Every kernel is launched as whole threadgroups and checks its own bounds (works on every Metal GPU).
"""

SOURCE = r"""
#include <metal_stdlib>
using namespace metal;

// x (n rows of `cols`) -> out: RMS normalisation times the weights. One threadgroup (256) per row.
kernel void rmsnorm(device const float* x [[buffer(0)]], device const float* w [[buffer(1)]],
                    device float* out [[buffer(2)]], constant int2& d [[buffer(3)]],   // cols, row offset
                    constant float& eps [[buffer(4)]],
                    uint t [[threadgroup_position_in_grid]], uint tid [[thread_position_in_threadgroup]]) {
    threadgroup float sh[256];
    const int n = d.x;
    device const float* xr = x + (ulong)(t + d.y) * n;
    device float* o = out + (ulong)t * n;
    float s = 0.0f;
    for (int i = (int)tid; i < n; i += 256) s += xr[i] * xr[i];
    sh[tid] = s;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for (uint k = 128; k > 0; k >>= 1) {
        if (tid < k) sh[tid] += sh[tid + k];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    const float sc = rsqrt(sh[0] / (float)n + eps);
    for (int i = (int)tid; i < n; i += 256) o[i] = xr[i] * sc * w[i];
}

// y[t][r] = row r of W (Roxxe 4-bit: [d halfs][m halfs][16 bytes per 32 weights]) . x[t] (+ bias)
// One threadgroup (64) per (row, 8 tokens).
kernel void mm_cq4(device const uchar* w [[buffer(0)]], device const float* x [[buffer(1)]],
                   device float* y [[buffer(2)]], device const float* bias [[buffer(3)]],
                   constant int4& d [[buffer(4)]],   // cols, rows, n tokens, has bias
                   uint2 g [[threadgroup_position_in_grid]], uint2 tid2 [[thread_position_in_threadgroup]]) {
    const uint tid = tid2.x;
    const int cols = d.x, rows = d.y, n = d.z, nb = cols / 32;
    const int r = (int)g.x, t0 = (int)g.y * 8;
    if (r >= rows) return;
    const int nt = min(8, n - t0);
    device const uchar* row = w + (ulong)r * (ulong)nb * 20;
    device const half* D = (device const half*)row;
    device const half* M = D + nb;
    device const uchar* Q = row + (ulong)nb * 4;
    float acc[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    for (int b = (int)tid; b < nb; b += 64) {
        const float dd = (float)D[b], mm = (float)M[b];
        float wv[32];
        for (int i = 0; i < 16; i++) {
            const uint c = Q[b * 16 + i];
            wv[i] = mm + dd * (float)(c & 15u);
            wv[i + 16] = mm + dd * (float)(c >> 4);
        }
        for (int k = 0; k < nt; k++) {
            device const float* xr = x + (ulong)(t0 + k) * cols + b * 32;
            float s = 0.0f;
            for (int i = 0; i < 32; i++) s += wv[i] * xr[i];
            acc[k] += s;
        }
    }
    threadgroup float sh[8][64];
    for (int k = 0; k < 8; k++) sh[k][tid] = acc[k];
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for (uint s = 32; s > 0; s >>= 1) {
        if (tid < s)
            for (int k = 0; k < 8; k++) sh[k][tid] += sh[k][tid + s];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    if ((int)tid < nt) y[(ulong)(t0 + tid) * rows + r] = sh[tid][0] + (d.w ? bias[r] : 0.0f);
}

// the same for 8-bit Q8_0 rows (34 bytes per 32 weights: a half scale + 32 signed bytes)
kernel void mm_q8(device const uchar* w [[buffer(0)]], device const float* x [[buffer(1)]],
                  device float* y [[buffer(2)]], device const float* bias [[buffer(3)]],
                  constant int4& d [[buffer(4)]],
                  uint2 g [[threadgroup_position_in_grid]], uint2 tid2 [[thread_position_in_threadgroup]]) {
    const uint tid = tid2.x;
    const int cols = d.x, rows = d.y, n = d.z, nb = cols / 32;
    const int r = (int)g.x, t0 = (int)g.y * 8;
    if (r >= rows) return;
    const int nt = min(8, n - t0);
    device const uchar* row = w + (ulong)r * (ulong)nb * 34;
    float acc[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    for (int b = (int)tid; b < nb; b += 64) {
        device const uchar* blk = row + (ulong)b * 34;
        const float dd = (float)(*(device const half*)blk);
        device const char* q = (device const char*)(blk + 2);
        float wv[32];
        for (int i = 0; i < 32; i++) wv[i] = dd * (float)q[i];
        for (int k = 0; k < nt; k++) {
            device const float* xr = x + (ulong)(t0 + k) * cols + b * 32;
            float s = 0.0f;
            for (int i = 0; i < 32; i++) s += wv[i] * xr[i];
            acc[k] += s;
        }
    }
    threadgroup float sh[8][64];
    for (int k = 0; k < 8; k++) sh[k][tid] = acc[k];
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for (uint s = 32; s > 0; s >>= 1) {
        if (tid < s)
            for (int k = 0; k < 8; k++) sh[k][tid] += sh[k][tid + s];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    if ((int)tid < nt) y[(ulong)(t0 + tid) * rows + r] = sh[tid][0] + (d.w ? bias[r] : 0.0f);
}

// rotary positions (Qwen's "neox" layout: the two halves of each head are rotated together)
kernel void rope(device float* v [[buffer(0)]], device const float* cs [[buffer(1)]],
                 device const float* sn [[buffer(2)]], constant int4& d [[buffer(3)]],  // heads, head_dim, pos, row len
                 constant int& n [[buffer(4)]],
                 uint gid [[thread_position_in_grid]]) {
    const int half_ = d.y / 2;
    const int i = (int)gid % half_, h = ((int)gid / half_) % d.x, t = (int)gid / (half_ * d.x);
    if (t >= n) return;
    device float* p = v + (ulong)t * d.w + h * d.y;
    const int pos = d.z + t;
    const float c = cs[pos * half_ + i], s = sn[pos * half_ + i];
    const float a = p[i], b = p[i + half_];
    p[i] = a * c - b * s;
    p[i + half_] = a * s + b * c;
}

kernel void copy_f(device const float* src [[buffer(0)]], device float* dst [[buffer(1)]],
                 constant int& n [[buffer(2)]], uint gid [[thread_position_in_grid]]) {
    if ((int)gid < n) dst[gid] = src[gid];
}

kernel void add_f(device float* a [[buffer(0)]], device const float* b [[buffer(1)]],
                constant int& n [[buffer(2)]], uint gid [[thread_position_in_grid]]) {
    if ((int)gid < n) a[gid] += b[gid];
}

kernel void swiglu(device float* g [[buffer(0)]], device const float* u [[buffer(1)]],
                   constant int& n [[buffer(2)]], uint gid [[thread_position_in_grid]]) {
    if ((int)gid < n) {
        const float x = g[gid];
        g[gid] = x / (1.0f + exp(-x)) * u[gid];
    }
}

// causal attention for one (head, token): one threadgroup (64). The scores fit in threadgroup memory.
#define MAX_CTX 7680
kernel void attn(device const float* q [[buffer(0)]], device const float* kc [[buffer(1)]],
                 device const float* vc [[buffer(2)]], device float* out [[buffer(3)]],
                 constant int4& a [[buffer(4)]],   // n_head, n_head_kv, head_dim, pos
                 constant int2& b [[buffer(5)]],   // n_embd, kv_dim
                 uint2 g [[threadgroup_position_in_grid]], uint2 tid2 [[thread_position_in_threadgroup]]) {
    const uint tid = tid2.x;
    threadgroup float sc[MAX_CTX];
    threadgroup float red[64];
    const int h = (int)g.x, t = (int)g.y, hd = a.z, kvd = b.y;
    const int kvh = h / (a.x / a.y);
    const int upto = a.w + t;
    device const float* qv = q + (ulong)t * b.x + h * hd;
    const float scale = rsqrt((float)hd);
    float mx = -INFINITY;
    for (int p = (int)tid; p <= upto; p += 64) {
        device const float* kv = kc + (ulong)p * kvd + kvh * hd;
        float s = 0.0f;
        for (int i = 0; i < hd; i++) s += qv[i] * kv[i];
        s *= scale;
        sc[p] = s;
        mx = max(mx, s);
    }
    red[tid] = mx;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for (uint s = 32; s > 0; s >>= 1) {
        if (tid < s) red[tid] = max(red[tid], red[tid + s]);
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    mx = red[0];
    threadgroup_barrier(mem_flags::mem_threadgroup);
    float sum = 0.0f;
    for (int p = (int)tid; p <= upto; p += 64) {
        const float e = exp(sc[p] - mx);
        sc[p] = e;
        sum += e;
    }
    red[tid] = sum;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for (uint s = 32; s > 0; s >>= 1) {
        if (tid < s) red[tid] += red[tid + s];
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    const float inv = 1.0f / red[0];
    for (int i = (int)tid; i < hd; i += 64) {
        float acc = 0.0f;
        for (int p = 0; p <= upto; p++) acc += sc[p] * vc[(ulong)p * kvd + kvh * hd + i];
        out[(ulong)t * b.x + h * hd + i] = acc * inv;
    }
}
"""
