// Click Engine on the graphics chip (Metal). Included by clickengine.cpp when it's built with -DCE_METAL as
// Objective-C++ (macOS only). The whole answer step runs on the GPU in one command buffer: the processor only
// looks up the input words and reads the scores back. Weights are copied once into the GPU's own memory.
//
// It's opt-in per load and checked: Python (model.py) runs the same words on the processor and on the GPU and
// only keeps the GPU if the scores agree and it's faster (see Model._try_gpu).
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>

struct GpuMat {
    id<MTLBuffer> buf = nil;
    int type = -1, rows = 0, cols = 0;
};

struct GpuLayer {
    id<MTLBuffer> attn_norm = nil, ffn_norm = nil, bq = nil, bk = nil, bv = nil;
    GpuMat wq, wk, wv, wo, gate, up, down;
};

struct Gpu {
    id<MTLDevice> dev = nil;
    id<MTLCommandQueue> queue = nil;
    id<MTLComputePipelineState> p_rmsnorm, p_mm_cq4, p_mm_q8, p_rope, p_copy, p_add, p_swiglu, p_attn;
    std::vector<GpuLayer> L;
    GpuMat output;
    id<MTLBuffer> output_norm = nil, dummy = nil;
    id<MTLBuffer> x, xn, q, k, v, att, hb, hb2, logits, kc, vc, rc, rs, in_x, out_logits;
    char name[128] = {0};
};

static id<MTLBuffer> gpu_upload(Gpu* G, const void* p, size_t bytes) {
    // a temporary shared copy, then the GPU copies it into its own (private) memory
    id<MTLBuffer> tmp = [G->dev newBufferWithBytes:p length:bytes options:MTLResourceStorageModeShared];
    id<MTLBuffer> dst = [G->dev newBufferWithLength:bytes options:MTLResourceStorageModePrivate];
    if (!tmp || !dst) return nil;
    id<MTLCommandBuffer> cb = [G->queue commandBuffer];
    id<MTLBlitCommandEncoder> bl = [cb blitCommandEncoder];
    [bl copyFromBuffer:tmp sourceOffset:0 toBuffer:dst destinationOffset:0 size:bytes];
    [bl endEncoding];
    [cb commit];
    [cb waitUntilCompleted];
    return dst;
}

static id<MTLBuffer> gpu_private(Gpu* G, size_t bytes) {
    return [G->dev newBufferWithLength:(bytes ? bytes : 16) options:MTLResourceStorageModePrivate];
}

static bool gpu_mat(Gpu* G, const Mat& m, GpuMat& out) {
    out.type = m.type; out.rows = m.rows; out.cols = m.cols;
    out.buf = gpu_upload(G, m.data, m.row_bytes() * (size_t)m.rows);
    return out.buf != nil && (m.type == T_CQ4 || m.type == T_Q8_0);
}

static id<MTLBuffer> gpu_vec(Gpu* G, const float* p, int n) {
    return p ? gpu_upload(G, p, sizeof(float) * (size_t)n) : nil;
}

// 0 = ready; < 0 = can't use the GPU (no Metal device, kernels didn't compile, out of GPU memory...)
static int gpu_init(CEModel* M, const char* source, char* err, int errlen) {
    @autoreleasepool {
        auto fail = [&](const char* why) { snprintf(err, errlen, "%s", why); return -1; };
        if (M->n_ctx > 7680) return fail("context too long for the GPU path");
        Gpu* G = new Gpu();
        NSArray<id<MTLDevice>>* all = MTLCopyAllDevices();
        // prefer a separate (discrete) graphics chip: it has its own fast memory
        for (id<MTLDevice> d in all)
            if (!d.lowPower && !d.removable) { G->dev = d; break; }
        if (!G->dev) G->dev = MTLCreateSystemDefaultDevice();
        if (!G->dev) { delete G; return fail("no Metal graphics chip"); }
        snprintf(G->name, sizeof(G->name), "%s", G->dev.name.UTF8String);
        G->queue = [G->dev newCommandQueue];
        NSError* e = nil;
        MTLCompileOptions* opt = [MTLCompileOptions new];
        opt.fastMathEnabled = YES;
        id<MTLLibrary> lib = [G->dev newLibraryWithSource:[NSString stringWithUTF8String:source] options:opt error:&e];
        if (!lib) {
            snprintf(err, errlen, "GPU programs didn't compile: %s", e ? e.localizedDescription.UTF8String : "?");
            delete G;
            return -2;
        }
        auto pipe = [&](const char* fn) -> id<MTLComputePipelineState> {
            id<MTLFunction> f = [lib newFunctionWithName:[NSString stringWithUTF8String:fn]];
            if (!f) return nil;
            NSError* pe = nil;
            return [G->dev newComputePipelineStateWithFunction:f error:&pe];
        };
        G->p_rmsnorm = pipe("rmsnorm"); G->p_mm_cq4 = pipe("mm_cq4"); G->p_mm_q8 = pipe("mm_q8");
        G->p_rope = pipe("rope"); G->p_copy = pipe("copy_f"); G->p_add = pipe("add_f"); G->p_swiglu = pipe("swiglu");
        G->p_attn = pipe("attn");
        if (!G->p_rmsnorm || !G->p_mm_cq4 || !G->p_mm_q8 || !G->p_rope || !G->p_copy || !G->p_add || !G->p_swiglu ||
            !G->p_attn) { delete G; return fail("a GPU program is missing"); }
        if (G->p_rmsnorm.maxTotalThreadsPerThreadgroup < 256 || G->p_attn.maxTotalThreadsPerThreadgroup < 64 ||
            G->p_mm_cq4.maxTotalThreadsPerThreadgroup < 64) { delete G; return fail("GPU threadgroups too small"); }
        const int E = M->n_embd, F = M->n_ff, hd = M->head_dim, kvd = M->n_head_kv * hd, C = M->max_chunk;
        G->L.resize(M->n_layer);
        bool ok = true;
        for (int l = 0; l < M->n_layer && ok; l++) {
            const Layer& S = M->layers[l];
            GpuLayer& D = G->L[l];
            D.attn_norm = gpu_vec(G, S.attn_norm, E); D.ffn_norm = gpu_vec(G, S.ffn_norm, E);
            D.bq = gpu_vec(G, S.bq, E); D.bk = gpu_vec(G, S.bk, kvd); D.bv = gpu_vec(G, S.bv, kvd);
            ok = D.attn_norm && D.ffn_norm && gpu_mat(G, S.wq, D.wq) && gpu_mat(G, S.wk, D.wk) &&
                 gpu_mat(G, S.wv, D.wv) && gpu_mat(G, S.wo, D.wo) && gpu_mat(G, S.gate, D.gate) &&
                 gpu_mat(G, S.up, D.up) && gpu_mat(G, S.down, D.down);
        }
        ok = ok && gpu_mat(G, M->output, G->output);
        G->output_norm = gpu_vec(G, M->output_norm, E);
        const size_t big = (size_t)C * (F > E ? F : E);
        G->x = gpu_private(G, sizeof(float) * C * E); G->xn = gpu_private(G, sizeof(float) * C * E);
        G->q = gpu_private(G, sizeof(float) * C * E); G->att = gpu_private(G, sizeof(float) * C * E);
        G->k = gpu_private(G, sizeof(float) * C * kvd); G->v = gpu_private(G, sizeof(float) * C * kvd);
        G->hb = gpu_private(G, sizeof(float) * big); G->hb2 = gpu_private(G, sizeof(float) * big);
        G->logits = gpu_private(G, sizeof(float) * 16 * (size_t)M->n_vocab);
        G->kc = gpu_private(G, sizeof(float) * (size_t)M->n_layer * M->n_ctx * kvd);
        G->vc = gpu_private(G, sizeof(float) * (size_t)M->n_layer * M->n_ctx * kvd);
        G->rc = gpu_vec(G, M->rope_cos.data(), (int)M->rope_cos.size());
        G->rs = gpu_vec(G, M->rope_sin.data(), (int)M->rope_sin.size());
        G->in_x = [G->dev newBufferWithLength:sizeof(float) * C * E options:MTLResourceStorageModeShared];
        G->out_logits = [G->dev newBufferWithLength:sizeof(float) * 16 * (size_t)M->n_vocab
                                            options:MTLResourceStorageModeShared];
        G->dummy = gpu_private(G, 16);
        ok = ok && G->output_norm && G->x && G->xn && G->q && G->att && G->k && G->v && G->hb && G->hb2 && G->logits &&
             G->kc && G->vc && G->rc && G->rs && G->in_x && G->out_logits;
        if (!ok) { delete G; return fail("not enough GPU memory for this model"); }
        M->gpu = G;
        return 0;
    }
}

namespace {

inline void groups(id<MTLComputeCommandEncoder> enc, int count, int per) {
    [enc dispatchThreadgroups:MTLSizeMake((count + per - 1) / per, 1, 1) threadsPerThreadgroup:MTLSizeMake(per, 1, 1)];
}

void g_mm(Gpu* G, id<MTLComputeCommandEncoder> enc, const GpuMat& w, id<MTLBuffer> x, size_t xoff, int n,
          id<MTLBuffer> y, id<MTLBuffer> bias) {
    [enc setComputePipelineState:(w.type == T_CQ4 ? G->p_mm_cq4 : G->p_mm_q8)];
    [enc setBuffer:w.buf offset:0 atIndex:0];
    [enc setBuffer:x offset:xoff atIndex:1];
    [enc setBuffer:y offset:0 atIndex:2];
    [enc setBuffer:(bias ? bias : G->dummy) offset:0 atIndex:3];
    int d[4] = {w.cols, w.rows, n, bias ? 1 : 0};
    [enc setBytes:d length:sizeof(d) atIndex:4];
    [enc dispatchThreadgroups:MTLSizeMake(w.rows, (n + 7) / 8, 1) threadsPerThreadgroup:MTLSizeMake(64, 1, 1)];
}

void g_rmsnorm(Gpu* G, id<MTLComputeCommandEncoder> enc, id<MTLBuffer> x, int row0, int n, int cols,
               id<MTLBuffer> w, id<MTLBuffer> out, float eps) {
    [enc setComputePipelineState:G->p_rmsnorm];
    [enc setBuffer:x offset:0 atIndex:0];
    [enc setBuffer:w offset:0 atIndex:1];
    [enc setBuffer:out offset:0 atIndex:2];
    int d[2] = {cols, row0};
    [enc setBytes:d length:sizeof(d) atIndex:3];
    [enc setBytes:&eps length:sizeof(eps) atIndex:4];
    [enc dispatchThreadgroups:MTLSizeMake(n, 1, 1) threadsPerThreadgroup:MTLSizeMake(256, 1, 1)];
}

void g_elem(id<MTLComputeCommandEncoder> enc, id<MTLComputePipelineState> p, id<MTLBuffer> a, size_t aoff,
            id<MTLBuffer> b, size_t boff, int n) {
    [enc setComputePipelineState:p];
    [enc setBuffer:a offset:aoff atIndex:0];
    [enc setBuffer:b offset:boff atIndex:1];
    [enc setBytes:&n length:sizeof(n) atIndex:2];
    groups(enc, n, 64);
}

void g_rope(Gpu* G, id<MTLComputeCommandEncoder> enc, id<MTLBuffer> v, int heads, int hd, int pos, int rowlen, int n) {
    [enc setComputePipelineState:G->p_rope];
    [enc setBuffer:v offset:0 atIndex:0];
    [enc setBuffer:G->rc offset:0 atIndex:1];
    [enc setBuffer:G->rs offset:0 atIndex:2];
    int d[4] = {heads, hd, pos, rowlen};
    [enc setBytes:d length:sizeof(d) atIndex:3];
    [enc setBytes:&n length:sizeof(n) atIndex:4];
    groups(enc, n * heads * (hd / 2), 64);
}

}  // namespace

// the GPU version of forward_chunk (same arguments)
static void gpu_forward(CEModel* M, const int* tokens, int n, int pos, int want_logits, float* all_out) {
    @autoreleasepool {
        Gpu* G = (Gpu*)M->gpu;
        const int E = M->n_embd, hd = M->head_dim, kvd = M->n_head_kv * hd, F = M->n_ff;
        float* in = (float*)G->in_x.contents;
        for (int t = 0; t < n; t++)
            dequant_row_q8(M->tok_embd.data + (size_t)tokens[t] * M->tok_embd.row_bytes(), in + (size_t)t * E, E);
        id<MTLCommandBuffer> cb = [G->queue commandBuffer];
        id<MTLComputeCommandEncoder> enc = [cb computeCommandEncoder];  // serial: each step sees the previous one
        g_elem(enc, G->p_copy, G->in_x, 0, G->x, 0, n * E);
        for (int l = 0; l < M->n_layer; l++) {
            GpuLayer& L = G->L[l];
            g_rmsnorm(G, enc, G->x, 0, n, E, L.attn_norm, G->xn, M->eps);
            g_mm(G, enc, L.wq, G->xn, 0, n, G->q, L.bq);
            g_mm(G, enc, L.wk, G->xn, 0, n, G->k, L.bk);
            g_mm(G, enc, L.wv, G->xn, 0, n, G->v, L.bv);
            g_rope(G, enc, G->q, M->n_head, hd, pos, E, n);
            g_rope(G, enc, G->k, M->n_head_kv, hd, pos, kvd, n);
            const size_t coff = ((size_t)l * M->n_ctx + pos) * kvd * sizeof(float);
            g_elem(enc, G->p_copy, G->k, 0, G->kc, coff, n * kvd);
            g_elem(enc, G->p_copy, G->v, 0, G->vc, coff, n * kvd);
            [enc setComputePipelineState:G->p_attn];
            [enc setBuffer:G->q offset:0 atIndex:0];
            [enc setBuffer:G->kc offset:(size_t)l * M->n_ctx * kvd * sizeof(float) atIndex:1];
            [enc setBuffer:G->vc offset:(size_t)l * M->n_ctx * kvd * sizeof(float) atIndex:2];
            [enc setBuffer:G->att offset:0 atIndex:3];
            int a[4] = {M->n_head, M->n_head_kv, hd, pos};
            int b[2] = {E, kvd};
            [enc setBytes:a length:sizeof(a) atIndex:4];
            [enc setBytes:b length:sizeof(b) atIndex:5];
            [enc dispatchThreadgroups:MTLSizeMake(M->n_head, n, 1) threadsPerThreadgroup:MTLSizeMake(64, 1, 1)];
            g_mm(G, enc, L.wo, G->att, 0, n, G->xn, nil);
            g_elem(enc, G->p_add, G->x, 0, G->xn, 0, n * E);
            g_rmsnorm(G, enc, G->x, 0, n, E, L.ffn_norm, G->xn, M->eps);
            g_mm(G, enc, L.gate, G->xn, 0, n, G->hb, nil);
            g_mm(G, enc, L.up, G->xn, 0, n, G->hb2, nil);
            g_elem(enc, G->p_swiglu, G->hb, 0, G->hb2, 0, n * F);
            g_mm(G, enc, L.down, G->hb, 0, n, G->xn, nil);
            g_elem(enc, G->p_add, G->x, 0, G->xn, 0, n * E);
        }
        int rows_out = 0;
        if (want_logits == 1) {
            g_rmsnorm(G, enc, G->x, n - 1, 1, E, G->output_norm, G->xn, M->eps);
            g_mm(G, enc, G->output, G->xn, 0, 1, G->logits, nil);
            rows_out = 1;
        } else if (want_logits == 2) {
            g_rmsnorm(G, enc, G->x, 0, n, E, G->output_norm, G->xn, M->eps);
            g_mm(G, enc, G->output, G->xn, 0, n, G->logits, nil);
            rows_out = n;
        }
        if (rows_out) g_elem(enc, G->p_copy, G->logits, 0, G->out_logits, 0, rows_out * M->n_vocab);
        [enc endEncoding];
        [cb commit];
        [cb waitUntilCompleted];
        if (rows_out) {
            float* dst = want_logits == 1 ? M->logits.data() : all_out;
            memcpy(dst, G->out_logits.contents, sizeof(float) * (size_t)rows_out * M->n_vocab);
        }
    }
}

static void gpu_free(CEModel* M) {
    if (M->gpu) {
        delete (Gpu*)M->gpu;
        M->gpu = nullptr;
    }
}
