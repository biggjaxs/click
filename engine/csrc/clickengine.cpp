// Click Engine: runs Qwen2-family language models on the processor, written from scratch for Click.
//
// - Weights stay in the model file and are memory-mapped (instant load, shared with the OS file cache).
// - 8-bit weights (Q8_0: blocks of 32 values with one scale) multiplied with 8-bit copies of the activations
//   using AVX2 integer instructions: 4x less memory traffic than 32-bit floats, which is what limits speed.
// - All processor cores work together through a small spin-waiting thread pool (no thread start-up per step).
// - Prompts are processed in chunks of up to 256 tokens at once, so each weight is read once per chunk
//   instead of once per token: long prompts are many times faster than word-by-word.
// - The attention memory (KV cache) is kept between requests, so a conversation that grows only processes
//   the new part. The caller decides where new tokens start (position) to reuse a shared beginning.
#include <atomic>
#include <condition_variable>
#include <mutex>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>
#include <vector>
#include <immintrin.h>

namespace {

constexpr int QK = 32;
enum { T_F32 = 0, T_F16 = 1, T_Q8_0 = 8, T_CQ4 = 100 };  // CQ4: Click's own 4-bit format (below)

struct BlockQ8 {  // one block of activations
    float d;
    int8_t qs[QK];
};

inline float f16_to_f32(uint16_t h) { return _cvtsh_ss(h); }

// ---------------- thread pool ----------------
struct Pool {
    int n = 1;
    std::vector<std::thread> threads;
    std::atomic<int> gen{0}, done{0}, sleepers{0};
    std::atomic<bool> quit{false};
    std::mutex mu;
    std::condition_variable cv;
    void (*fn)(void*, int, int) = nullptr;  // (ctx, thread index, n threads)
    void* ctx = nullptr;

    void start(int nthreads) {
        n = nthreads < 1 ? 1 : nthreads;
        for (int i = 1; i < n; i++) threads.emplace_back([this, i] { loop(i); });
    }
    void loop(int idx) {
        int seen = 0;
        while (true) {
            // spin briefly (the next job usually comes within microseconds while a word is being worked out),
            // then really sleep, so an idle model doesn't take processor time from a busy one
            int spins = 0;
            while (gen.load(std::memory_order_acquire) == seen && !quit.load()) {
                if (++spins < 4000) { _mm_pause(); continue; }
                std::unique_lock<std::mutex> lk(mu);
                sleepers.fetch_add(1);
                cv.wait(lk, [&] { return gen.load(std::memory_order_acquire) != seen || quit.load(); });
                sleepers.fetch_sub(1);
            }
            if (quit.load()) return;  // woken to shut down: the last job's data is already gone
            seen = gen.load(std::memory_order_acquire);
            fn(ctx, idx, n);
            done.fetch_add(1, std::memory_order_acq_rel);
        }
    }
    void run(void (*f)(void*, int, int), void* c) {
        if (n == 1) { f(c, 0, 1); return; }
        fn = f; ctx = c;
        done.store(0);
        {
            std::lock_guard<std::mutex> lk(mu);  // so a thread going to sleep can't miss this
            gen.fetch_add(1, std::memory_order_acq_rel);
        }
        if (sleepers.load()) cv.notify_all();
        f(c, 0, n);
        while (done.load(std::memory_order_acquire) < n - 1) _mm_pause();
    }
    ~Pool() {
        {
            std::lock_guard<std::mutex> lk(mu);
            quit = true;
            gen.fetch_add(1);
        }
        cv.notify_all();
        for (auto& t : threads) t.join();
    }
};

// ---------------- kernels ----------------
inline float hsum8(__m256 v) {
    __m128 lo = _mm256_castps256_ps128(v), hi = _mm256_extractf128_ps(v, 1);
    lo = _mm_add_ps(lo, hi);
    __m128 sh = _mm_movehdup_ps(lo);
    __m128 s = _mm_add_ps(lo, sh);
    sh = _mm_movehl_ps(sh, s);
    s = _mm_add_ss(s, sh);
    return _mm_cvtss_f32(s);
}

inline __m256 dot_block(const uint8_t* wb, const BlockQ8& a) {
    const __m256i qx = _mm256_loadu_si256((const __m256i*)(wb + 2));
    const __m256i qy = _mm256_loadu_si256((const __m256i*)a.qs);
    const __m256i ax = _mm256_sign_epi8(qx, qx);
    const __m256i sy = _mm256_sign_epi8(qy, qx);
    const __m256i p16 = _mm256_maddubs_epi16(ax, sy);
    const __m256i p32 = _mm256_madd_epi16(p16, _mm256_set1_epi16(1));
    return _mm256_cvtepi32_ps(p32);
}

// one weight row (Q8_0) with up to 4 activation rows at once (each weight block is loaded once)
inline void dot_row_q8(const uint8_t* w, int nb, const BlockQ8* const* xs, int nx, float* out) {
    __m256 acc0 = _mm256_setzero_ps(), acc1 = acc0, acc2 = acc0, acc3 = acc0;
    for (int b = 0; b < nb; b++) {
        const uint8_t* wb = w + (size_t)b * 34;
        const float dw = f16_to_f32(*(const uint16_t*)wb);
        const __m256i qx = _mm256_loadu_si256((const __m256i*)(wb + 2));
        const __m256i ax = _mm256_sign_epi8(qx, qx);
        const __m256i ones = _mm256_set1_epi16(1);
#define ACC(k, acc)                                                                                  \
        {                                                                                            \
            const BlockQ8& a = xs[k][b];                                                             \
            const __m256i qy = _mm256_loadu_si256((const __m256i*)a.qs);                            \
            const __m256i p = _mm256_madd_epi16(_mm256_maddubs_epi16(ax, _mm256_sign_epi8(qy, qx)), ones); \
            acc = _mm256_fmadd_ps(_mm256_set1_ps(dw * a.d), _mm256_cvtepi32_ps(p), acc);             \
        }
        ACC(0, acc0)
        if (nx > 1) ACC(1, acc1)
        if (nx > 2) ACC(2, acc2)
        if (nx > 3) ACC(3, acc3)
#undef ACC
    }
    out[0] = hsum8(acc0);
    if (nx > 1) out[1] = hsum8(acc1);
    if (nx > 2) out[2] = hsum8(acc2);
    if (nx > 3) out[3] = hsum8(acc3);
}

void quantize_row(const float* x, BlockQ8* y, int n) {
    for (int b = 0; b < n / QK; b++) {
        const float* v = x + b * QK;
        __m256 mx = _mm256_setzero_ps();
        const __m256 sign = _mm256_set1_ps(-0.0f);
        for (int i = 0; i < QK; i += 8) mx = _mm256_max_ps(mx, _mm256_andnot_ps(sign, _mm256_loadu_ps(v + i)));
        float amax = 0;
        alignas(32) float tmp[8];
        _mm256_store_ps(tmp, mx);
        for (float t : tmp) amax = t > amax ? t : amax;
        const float d = amax / 127.0f, id = d ? 1.0f / d : 0.0f;
        y[b].d = d;
        for (int i = 0; i < QK; i++) y[b].qs[i] = (int8_t)lrintf(v[i] * id);
    }
}

void dequant_row_q8(const uint8_t* w, float* out, int n) {
    for (int b = 0; b < n / QK; b++) {
        const uint8_t* wb = w + (size_t)b * 34;
        const float d = f16_to_f32(*(const uint16_t*)wb);
        const int8_t* q = (const int8_t*)(wb + 2);
        for (int i = 0; i < QK; i++) out[b * QK + i] = d * q[i];
    }
}

struct Mat {  // a weight matrix in the file: `rows` outputs, each a row of `cols` inputs
    const uint8_t* data = nullptr;
    int type = -1, rows = 0, cols = 0;
    size_t row_bytes() const {
        return type == T_Q8_0 ? (size_t)cols / QK * 34 : type == T_CQ4 ? (size_t)cols / QK * 20 : (size_t)cols * 4;
    }
};

struct Layer {
    const float *attn_norm = nullptr, *ffn_norm = nullptr, *bq = nullptr, *bk = nullptr, *bv = nullptr;
    Mat wq, wk, wv, wo, gate, up, down;
};

struct MatmulJob {
    const Mat* w;
    const BlockQ8* x;  // n rows of activations, each cols/QK blocks
    const float* xsum; // per activation block: d * (sum of its 32 values), for CQ4's "low" part
    int n;
    float* y;          // n rows of w->rows outputs
    const float* bias;
    std::atomic<int> next{0};
};

// several matrices that read the same input (q, k, v / gate, up): one hand-off to the cores instead of several
struct MultiJob {
    MatmulJob* jobs[3];
    int count;
};

// 2 weight rows x 4 activation rows at a time: every weight block and every activation block that's loaded
// is used several times, which matters most when reading long prompts.
inline void dot_2x4(const uint8_t* w0, const uint8_t* w1, int nb, const BlockQ8* const* xs, int nx,
                    float* o0, float* o1) {
    __m256 a00 = _mm256_setzero_ps(), a01 = a00, a02 = a00, a03 = a00, a10 = a00, a11 = a00, a12 = a00, a13 = a00;
    const __m256i ones = _mm256_set1_epi16(1);
    for (int b = 0; b < nb; b++) {
        const uint8_t* b0 = w0 + (size_t)b * 34;
        const uint8_t* b1 = w1 + (size_t)b * 34;
        const float d0 = f16_to_f32(*(const uint16_t*)b0), d1 = f16_to_f32(*(const uint16_t*)b1);
        const __m256i q0 = _mm256_loadu_si256((const __m256i*)(b0 + 2));
        const __m256i q1 = _mm256_loadu_si256((const __m256i*)(b1 + 2));
        const __m256i x0 = _mm256_sign_epi8(q0, q0), x1 = _mm256_sign_epi8(q1, q1);
#define PAIR(k, A0, A1)                                                                                     \
        {                                                                                                   \
            const BlockQ8& a = xs[k][b];                                                                    \
            const __m256i qy = _mm256_loadu_si256((const __m256i*)a.qs);                                   \
            const __m256i p0 = _mm256_madd_epi16(_mm256_maddubs_epi16(x0, _mm256_sign_epi8(qy, q0)), ones); \
            const __m256i p1 = _mm256_madd_epi16(_mm256_maddubs_epi16(x1, _mm256_sign_epi8(qy, q1)), ones); \
            A0 = _mm256_fmadd_ps(_mm256_set1_ps(d0 * a.d), _mm256_cvtepi32_ps(p0), A0);                     \
            A1 = _mm256_fmadd_ps(_mm256_set1_ps(d1 * a.d), _mm256_cvtepi32_ps(p1), A1);                     \
        }
        PAIR(0, a00, a10)
        if (nx > 1) PAIR(1, a01, a11)
        if (nx > 2) PAIR(2, a02, a12)
        if (nx > 3) PAIR(3, a03, a13)
#undef PAIR
    }
    o0[0] = hsum8(a00); o1[0] = hsum8(a10);
    if (nx > 1) { o0[1] = hsum8(a01); o1[1] = hsum8(a11); }
    if (nx > 2) { o0[2] = hsum8(a02); o1[2] = hsum8(a12); }
    if (nx > 3) { o0[3] = hsum8(a03); o1[3] = hsum8(a13); }
}

// ---------------- CQ4: Click's 4-bit format ----------------
// Each block of 32 weights is stored as a low value m, a step d and 32 steps q (0..15): weight = m + d*q.
// One row is laid out as [d for every block][m for every block][the steps, 16 bytes per block], with d and m as
// half floats: 20 bytes per 32 weights (Q8_0 needs 34), so writing an answer reads ~40% less memory.
// The steps are unsigned, so AVX2 multiplies them with the 8-bit activations in ONE instruction (maddubs) with no
// sign tricks; the "low" part is one short dot product per row:  sum_b m_b * (d_a * sum(a))_b.
inline __m256i cq4_unpack(const uint8_t* q) {
    // the 16 bytes in both halves, the upper half shifted down 4 bits: low nibbles = values 0..15, high = 16..31
    const __m256i v = _mm256_broadcastsi128_si256(_mm_loadu_si128((const __m128i*)q));
    return _mm256_and_si256(_mm256_srlv_epi64(v, _mm256_set_epi64x(4, 4, 0, 0)), _mm256_set1_epi8(0x0F));
}

inline float cq4_low(const uint16_t* m, const float* xsum, int nb) {
    __m256 acc = _mm256_setzero_ps();
    int b = 0;
    for (; b + 8 <= nb; b += 8)
        acc = _mm256_fmadd_ps(_mm256_cvtph_ps(_mm_loadu_si128((const __m128i*)(m + b))), _mm256_loadu_ps(xsum + b), acc);
    float r = hsum8(acc);
    for (; b < nb; b++) r += f16_to_f32(m[b]) * xsum[b];
    return r;
}

// 2 weight rows x up to 4 activation rows
inline void dot_2x4_cq4(const uint8_t* w0, const uint8_t* w1, int nb, const BlockQ8* const* xs,
                        const float* const* ss, int nx, float* o0, float* o1) {
    __m256 a00 = _mm256_setzero_ps(), a01 = a00, a02 = a00, a03 = a00, a10 = a00, a11 = a00, a12 = a00, a13 = a00;
    const __m256i ones = _mm256_set1_epi16(1);
    const uint16_t *d0 = (const uint16_t*)w0, *d1 = (const uint16_t*)w1;
    const uint8_t *q0 = w0 + (size_t)nb * 4, *q1 = w1 + (size_t)nb * 4;
    for (int b = 0; b < nb; b++) {
        const float s0 = f16_to_f32(d0[b]), s1 = f16_to_f32(d1[b]);
        const __m256i x0 = cq4_unpack(q0 + (size_t)b * 16), x1 = cq4_unpack(q1 + (size_t)b * 16);
#define PAIR4(k, A0, A1)                                                                          \
        {                                                                                         \
            const BlockQ8& a = xs[k][b];                                                          \
            const __m256i qy = _mm256_loadu_si256((const __m256i*)a.qs);                         \
            const __m256i p0 = _mm256_madd_epi16(_mm256_maddubs_epi16(x0, qy), ones);             \
            const __m256i p1 = _mm256_madd_epi16(_mm256_maddubs_epi16(x1, qy), ones);             \
            A0 = _mm256_fmadd_ps(_mm256_set1_ps(s0 * a.d), _mm256_cvtepi32_ps(p0), A0);           \
            A1 = _mm256_fmadd_ps(_mm256_set1_ps(s1 * a.d), _mm256_cvtepi32_ps(p1), A1);           \
        }
        PAIR4(0, a00, a10)
        if (nx > 1) PAIR4(1, a01, a11)
        if (nx > 2) PAIR4(2, a02, a12)
        if (nx > 3) PAIR4(3, a03, a13)
#undef PAIR4
    }
    const uint16_t *m0 = d0 + nb, *m1 = d1 + nb;
    __m256 acc[2][4] = {{a00, a01, a02, a03}, {a10, a11, a12, a13}};
    for (int k = 0; k < nx; k++) {
        o0[k] = hsum8(acc[0][k]) + cq4_low(m0, ss[k], nb);
        o1[k] = hsum8(acc[1][k]) + cq4_low(m1, ss[k], nb);
    }
}

// float row -> CQ4 (least-squares fit of low and step per block, a few rounds)
void quantize_row_cq4(const float* x, int n, uint8_t* out) {
    const int nb = n / QK;
    uint16_t* D = (uint16_t*)out;
    uint16_t* Mn = D + nb;
    uint8_t* Q = out + (size_t)nb * 4;
    for (int b = 0; b < nb; b++) {
        const float* v = x + b * QK;
        float lo = v[0], hi = v[0];
        for (int i = 1; i < QK; i++) { lo = v[i] < lo ? v[i] : lo; hi = v[i] > hi ? v[i] : hi; }
        float d = (hi - lo) / 15.0f, m = lo;
        uint8_t q[QK];
        for (int round = 0; round < 4; round++) {
            const float id = d > 0 ? 1.0f / d : 0.0f;
            for (int i = 0; i < QK; i++) {
                int t = (int)lrintf((v[i] - m) * id);
                q[i] = (uint8_t)(t < 0 ? 0 : t > 15 ? 15 : t);
            }
            if (round == 3) break;
            // best m, d for these steps: linear least squares of v ~ m + d*q
            double sq = 0, sqq = 0, sv = 0, sqv = 0;
            for (int i = 0; i < QK; i++) { sq += q[i]; sqq += (double)q[i] * q[i]; sv += v[i]; sqv += (double)q[i] * v[i]; }
            const double det = QK * sqq - sq * sq;
            if (det <= 0) break;
            d = (float)((QK * sqv - sq * sv) / det);
            m = (float)((sv - d * sq) / QK);
            if (d <= 0) { d = (hi - lo) / 15.0f; m = lo; break; }
        }
        D[b] = _cvtss_sh(d, 0);
        Mn[b] = _cvtss_sh(m, 0);
        d = f16_to_f32(D[b]); m = f16_to_f32(Mn[b]);  // assign with the values actually stored
        const float id = d > 0 ? 1.0f / d : 0.0f;
        for (int i = 0; i < QK; i++) {
            int t = (int)lrintf((v[i] - m) * id);
            q[i] = (uint8_t)(t < 0 ? 0 : t > 15 ? 15 : t);
        }
        for (int i = 0; i < 16; i++) Q[(size_t)b * 16 + i] = (uint8_t)(q[i] | (q[i + 16] << 4));
    }
}

void matmul_worker_cq4(void* c, int, int) {
    MatmulJob* j = (MatmulJob*)c;
    const int nb = j->w->cols / QK, rows = j->w->rows;
    const size_t rb = j->w->row_bytes();
    int tile = (int)(98304 / rb);
    tile = tile < 4 ? 4 : (tile > 64 ? 64 : tile & ~1);
    if (j->n == 1) tile = 32;
    while (true) {
        const int r0 = j->next.fetch_add(tile);
        if (r0 >= rows) break;
        const int r1 = r0 + tile < rows ? r0 + tile : rows;
        for (int t0 = 0; t0 < j->n; t0 += 8) {
            const int t1 = t0 + 8 < j->n ? t0 + 8 : j->n;
            for (int r = r0; r < r1; r += 2) {
                const bool pair = r + 1 < r1;
                const uint8_t* w0 = j->w->data + (size_t)r * rb;
                const uint8_t* w1 = pair ? w0 + rb : w0;
                const float bb0 = j->bias ? j->bias[r] : 0.0f, bb1 = (j->bias && pair) ? j->bias[r + 1] : 0.0f;
                for (int t = t0; t < t1; t += 4) {
                    const int k = t1 - t < 4 ? t1 - t : 4;
                    const BlockQ8* xs[4];
                    const float* ss[4];
                    for (int i = 0; i < k; i++) { xs[i] = j->x + (size_t)(t + i) * nb; ss[i] = j->xsum + (size_t)(t + i) * nb; }
                    float o0[4], o1[4];
                    dot_2x4_cq4(w0, w1, nb, xs, ss, k, o0, o1);
                    for (int i = 0; i < k; i++) {
                        j->y[(size_t)(t + i) * rows + r] = o0[i] + bb0;
                        if (pair) j->y[(size_t)(t + i) * rows + r + 1] = o1[i] + bb1;
                    }
                }
            }
        }
    }
}

struct ConvertJob {  // Q8_0 rows in the file -> CQ4 rows in memory, all cores
    const uint8_t* src;
    uint8_t* dst;
    int rows, cols;
    std::atomic<int> next{0};
};

void convert_worker(void* c, int, int) {
    ConvertJob* j = (ConvertJob*)c;
    std::vector<float> tmp(j->cols);
    const size_t sb = (size_t)j->cols / QK * 34, db = (size_t)j->cols / QK * 20;
    while (true) {
        const int r0 = j->next.fetch_add(64);
        if (r0 >= j->rows) break;
        const int r1 = r0 + 64 < j->rows ? r0 + 64 : j->rows;
        for (int r = r0; r < r1; r++) {
            dequant_row_q8(j->src + (size_t)r * sb, tmp.data(), j->cols);
            quantize_row_cq4(tmp.data(), j->cols, j->dst + (size_t)r * db);
        }
    }
}

void matmul_worker(void* c, int, int) {
    MatmulJob* j = (MatmulJob*)c;
    if (j->w->type == T_CQ4) { matmul_worker_cq4(c, 0, 0); return; }
    const int nb = j->w->cols / QK;
    const int rows = j->w->rows;
    const size_t rb = j->w->row_bytes();
    // a tile of weight rows that fits in the core's own cache (~96 KB); the words stream past it 8 at a time,
    // so both the weights and the words are mostly read from fast cache, not main memory
    int tile = (int)(98304 / rb);
    tile = tile < 4 ? 4 : (tile > 64 ? 64 : tile & ~1);
    if (j->n == 1) tile = 32;
    while (true) {
        const int r0 = j->next.fetch_add(tile);
        if (r0 >= rows) break;
        const int r1 = r0 + tile < rows ? r0 + tile : rows;
        for (int t0 = 0; t0 < j->n; t0 += 8) {
            const int t1 = t0 + 8 < j->n ? t0 + 8 : j->n;
            int r = r0;
            for (; r + 1 < r1; r += 2) {
                const uint8_t* w0 = j->w->data + (size_t)r * rb;
                const float bb0 = j->bias ? j->bias[r] : 0.0f, bb1 = j->bias ? j->bias[r + 1] : 0.0f;
                for (int t = t0; t < t1; t += 4) {
                    const int k = t1 - t < 4 ? t1 - t : 4;
                    const BlockQ8* xs[4];
                    for (int i = 0; i < k; i++) xs[i] = j->x + (size_t)(t + i) * nb;
                    float o0[4], o1[4];
                    dot_2x4(w0, w0 + rb, nb, xs, k, o0, o1);
                    for (int i = 0; i < k; i++) {
                        j->y[(size_t)(t + i) * rows + r] = o0[i] + bb0;
                        j->y[(size_t)(t + i) * rows + r + 1] = o1[i] + bb1;
                    }
                }
            }
            for (; r < r1; r++) {
                const uint8_t* wr = j->w->data + (size_t)r * rb;
                const float b = j->bias ? j->bias[r] : 0.0f;
                for (int t = t0; t < t1; t += 4) {
                    const int k = t1 - t < 4 ? t1 - t : 4;
                    const BlockQ8* xs[4];
                    for (int i = 0; i < k; i++) xs[i] = j->x + (size_t)(t + i) * nb;
                    float out[4];
                    dot_row_q8(wr, nb, xs, k, out);
                    for (int i = 0; i < k; i++) j->y[(size_t)(t + i) * rows + r] = out[i] + b;
                }
            }
        }
    }
}

}  // namespace

struct CEModel {
    int n_layer, n_embd, n_ff, n_head, n_head_kv, n_vocab, n_ctx, head_dim;
    float rope_base, eps;
    void* map = nullptr;
    size_t map_size = 0;
    const uint8_t* base = nullptr;
    Mat tok_embd, output;
    const float* output_norm = nullptr;
    std::vector<Layer> layers;
    std::vector<float> k_cache, v_cache;  // [layer][pos][kv_dim]
    std::vector<float> rope_cos, rope_sin;  // [pos][head_dim/2]
    Pool pool;
    // scratch (sized for the largest chunk)
    int max_chunk = 256;
    std::vector<float> x, xn, q, k, v, att, hb, hb2, logits;
    std::vector<BlockQ8> xq;
    std::vector<float> xsum;    // per activation block: d * sum (for CQ4)
    std::vector<float> scores;  // per thread
    int q4_flags = 0;           // bit 0: run the layers' weights as CQ4, bit 1: the output table too
    std::vector<std::vector<uint8_t>> owned;  // CQ4 copies made at load
    const uint8_t* q4_cache = nullptr;        // ...or read from a saved copy (memory-mapped)
    size_t q4_cache_size = 0, q4_cursor = 0;
    void* q4_map = nullptr;
    void* gpu = nullptr;  // the graphics-chip copy (Metal builds only)
    bool gpu_on = false;
};

extern "C" {

CEModel* ce_create(const char* path, int n_layer, int n_embd, int n_ff, int n_head, int n_head_kv, int n_vocab,
                   float rope_base, float eps, int n_ctx, int n_threads) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) return nullptr;
    struct stat st;
    fstat(fd, &st);
    void* m = mmap(nullptr, st.st_size, PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (m == MAP_FAILED) return nullptr;
    CEModel* M = new CEModel();
    M->map = m;
    M->map_size = st.st_size;
    M->base = (const uint8_t*)m;
    M->n_layer = n_layer; M->n_embd = n_embd; M->n_ff = n_ff; M->n_head = n_head; M->n_head_kv = n_head_kv;
    M->n_vocab = n_vocab; M->n_ctx = n_ctx; M->rope_base = rope_base; M->eps = eps;
    M->head_dim = n_embd / n_head;
    M->layers.resize(n_layer);
    const int kv_dim = n_head_kv * M->head_dim;
    M->k_cache.assign((size_t)n_layer * n_ctx * kv_dim, 0.0f);
    M->v_cache.assign((size_t)n_layer * n_ctx * kv_dim, 0.0f);
    const int half = M->head_dim / 2;
    M->rope_cos.resize((size_t)n_ctx * half);
    M->rope_sin.resize((size_t)n_ctx * half);
    for (int p = 0; p < n_ctx; p++)
        for (int i = 0; i < half; i++) {
            const double f = std::pow((double)rope_base, -2.0 * i / M->head_dim);
            M->rope_cos[(size_t)p * half + i] = (float)std::cos(p * f);
            M->rope_sin[(size_t)p * half + i] = (float)std::sin(p * f);
        }
    const int C = M->max_chunk;
    M->x.resize((size_t)C * n_embd);
    M->xn.resize((size_t)C * n_embd);
    M->q.resize((size_t)C * n_embd);
    M->k.resize((size_t)C * kv_dim);
    M->v.resize((size_t)C * kv_dim);
    M->att.resize((size_t)C * n_embd);
    M->hb.resize((size_t)C * n_ff);
    M->hb2.resize((size_t)C * n_ff);
    M->xq.resize((size_t)C * (n_ff > n_embd ? n_ff : n_embd) / QK);
    M->xsum.resize(M->xq.size());
    M->logits.resize(n_vocab);
    M->pool.start(n_threads);
    M->scores.resize((size_t)M->pool.n * n_ctx);
    return M;
}

// kind: 0 tok_embd, 1 output, 2 output_norm, 10.. per layer (10 attn_norm, 11 ffn_norm, 12 bq, 13 bk, 14 bv,
//       20 wq, 21 wk, 22 wv, 23 wo, 24 gate, 25 up, 26 down)
int ce_tensor(CEModel* M, int kind, int layer, uint64_t offset, int type, int rows, int cols) {
    const uint8_t* p = M->base + offset;
    if (type != T_F32 && type != T_Q8_0) return -1;
    Mat m{p, type, rows, cols};
    if (kind == 0) { M->tok_embd = m; return 0; }
    const bool to_q4 = type == T_Q8_0 && cols % QK == 0 &&
                       ((kind >= 20 && (M->q4_flags & 1)) || (kind == 1 && (M->q4_flags & 2)));
    if (to_q4) {
        const size_t bytes = (size_t)rows * cols / QK * 20;
        if (M->q4_cache) {  // the saved copy from last time
            if (M->q4_cursor + bytes > M->q4_cache_size) return -4;
            m = Mat{M->q4_cache + M->q4_cursor, T_CQ4, rows, cols};
            M->q4_cursor += bytes;
        } else {
            M->owned.emplace_back(bytes);
            ConvertJob cj{p, M->owned.back().data(), rows, cols};
            M->pool.run(convert_worker, &cj);
            m = Mat{M->owned.back().data(), T_CQ4, rows, cols};
        }
    }
    if (kind == 1) { M->output = m; return 0; }
    if (kind == 2) { M->output_norm = (const float*)p; return 0; }
    if (layer < 0 || layer >= M->n_layer) return -2;
    Layer& L = M->layers[layer];
    switch (kind) {
        case 10: L.attn_norm = (const float*)p; break;
        case 11: L.ffn_norm = (const float*)p; break;
        case 12: L.bq = (const float*)p; break;
        case 13: L.bk = (const float*)p; break;
        case 14: L.bv = (const float*)p; break;
        case 20: L.wq = m; break;
        case 21: L.wk = m; break;
        case 22: L.wv = m; break;
        case 23: L.wo = m; break;
        case 24: L.gate = m; break;
        case 25: L.up = m; break;
        case 26: L.down = m; break;
        default: return -3;
    }
    return 0;
}

}  // extern "C"

namespace {

void rmsnorm(const float* x, const float* w, float* out, int n, float eps) {
    double ss = 0;
    for (int i = 0; i < n; i++) ss += (double)x[i] * x[i];
    const float s = 1.0f / std::sqrt((float)(ss / n) + eps);
    for (int i = 0; i < n; i++) out[i] = x[i] * s * w[i];
}

void multi_worker(void* c, int tid, int nt) {
    MultiJob* m = (MultiJob*)c;
    for (int i = 0; i < m->count; i++) matmul_worker(m->jobs[i], tid, nt);
}

// y_i = W_i x for up to 3 matrices sharing the same input x (n rows of w[0]->cols)
void matmul_n(CEModel* M, int count, const Mat* const* w, const float* x, int n, float* const* y,
              const float* const* bias) {
    const int cols = w[0]->cols, nb = cols / QK;
    for (int t = 0; t < n; t++) quantize_row(x + (size_t)t * cols, M->xq.data() + (size_t)t * nb, cols);
    bool any4 = false;
    for (int i = 0; i < count; i++) any4 |= w[i]->type == T_CQ4;
    if (any4) {
        for (size_t i = 0; i < (size_t)n * nb; i++) {
            const BlockQ8& a = M->xq[i];
            const __m256i q = _mm256_loadu_si256((const __m256i*)a.qs);
            const __m256i s16 = _mm256_maddubs_epi16(_mm256_set1_epi8(1), q);
            M->xsum[i] = a.d * (float)hsum8(_mm256_cvtepi32_ps(_mm256_madd_epi16(s16, _mm256_set1_epi16(1))));
        }
    }
    MatmulJob jobs[3] = {{w[0], M->xq.data(), M->xsum.data(), n, y[0], bias[0]},
                         {count > 1 ? w[1] : w[0], M->xq.data(), M->xsum.data(), n, count > 1 ? y[1] : y[0], nullptr},
                         {count > 2 ? w[2] : w[0], M->xq.data(), M->xsum.data(), n, count > 2 ? y[2] : y[0], nullptr}};
    if (count > 1) jobs[1].bias = bias[1];
    if (count > 2) jobs[2].bias = bias[2];
    MultiJob mj{{&jobs[0], &jobs[1], &jobs[2]}, count};
    M->pool.run(multi_worker, &mj);
}

void matmul(CEModel* M, const Mat& w, const float* x, int n, float* y, const float* bias) {
    const Mat* ws[1] = {&w};
    float* ys[1] = {y};
    const float* bs[1] = {bias};
    matmul_n(M, 1, ws, x, n, ys, bs);
}

void rope(CEModel* M, float* vec, int n_heads, int pos) {
    const int hd = M->head_dim, half = hd / 2;
    const float* c = &M->rope_cos[(size_t)pos * half];
    const float* s = &M->rope_sin[(size_t)pos * half];
    for (int h = 0; h < n_heads; h++) {
        float* v = vec + h * hd;
        for (int i = 0; i < half; i++) {  // rotate the two halves (the "neox" layout Qwen uses)
            const float a = v[i], b = v[i + half];
            v[i] = a * c[i] - b * s[i];
            v[i + half] = a * s[i] + b * c[i];
        }
    }
}

struct AttnJob {
    CEModel* M;
    int layer, n, pos;
    std::atomic<int> next{0};
};

void attn_worker(void* c, int tid, int) {
    AttnJob* j = (AttnJob*)c;
    CEModel* M = j->M;
    const int hd = M->head_dim, kv_dim = M->n_head_kv * hd, group = M->n_head / M->n_head_kv;
    const float scale = 1.0f / std::sqrt((float)hd);
    float* sc = &M->scores[(size_t)tid * M->n_ctx];
    const float* kc = &M->k_cache[(size_t)j->layer * M->n_ctx * kv_dim];
    const float* vc = &M->v_cache[(size_t)j->layer * M->n_ctx * kv_dim];
    const int total = j->n * M->n_head;
    while (true) {
        const int w = j->next.fetch_add(1);
        if (w >= total) break;
        const int t = w / M->n_head, h = w % M->n_head, kvh = h / group;
        const int upto = j->pos + t;  // causal: sees itself and everything before
        const float* qv = &M->q[(size_t)t * M->n_embd + h * hd];
        float mx = -1e30f;
        for (int p = 0; p <= upto; p++) {
            const float* kv = kc + (size_t)p * kv_dim + kvh * hd;
            __m256 acc = _mm256_setzero_ps();
            for (int i = 0; i < hd; i += 8) acc = _mm256_fmadd_ps(_mm256_loadu_ps(qv + i), _mm256_loadu_ps(kv + i), acc);
            const float s = hsum8(acc) * scale;
            sc[p] = s;
            if (s > mx) mx = s;
        }
        float sum = 0;
        for (int p = 0; p <= upto; p++) { sc[p] = std::exp(sc[p] - mx); sum += sc[p]; }
        const float inv = 1.0f / sum;
        float* out = &M->att[(size_t)t * M->n_embd + h * hd];
        for (int i = 0; i < hd; i += 8) {
            __m256 acc = _mm256_setzero_ps();
            for (int p = 0; p <= upto; p++)
                acc = _mm256_fmadd_ps(_mm256_set1_ps(sc[p]), _mm256_loadu_ps(vc + (size_t)p * kv_dim + kvh * hd + i), acc);
            _mm256_storeu_ps(out + i, _mm256_mul_ps(acc, _mm256_set1_ps(inv)));
        }
    }
}

// want_logits: 0 none, 1 the last token's (into M->logits), 2 every token's (into all_out, n x n_vocab)
void forward_chunk(CEModel* M, const int* tokens, int n, int pos, int want_logits, float* all_out = nullptr) {
    const int E = M->n_embd, hd = M->head_dim, kv_dim = M->n_head_kv * hd, F = M->n_ff;
    for (int t = 0; t < n; t++) dequant_row_q8(M->tok_embd.data + (size_t)tokens[t] * M->tok_embd.row_bytes(),
                                               &M->x[(size_t)t * E], E);
    for (int l = 0; l < M->n_layer; l++) {
        Layer& L = M->layers[l];
        for (int t = 0; t < n; t++) rmsnorm(&M->x[(size_t)t * E], L.attn_norm, &M->xn[(size_t)t * E], E, M->eps);
        {  // q, k and v read the same input: prepared once, one hand-off to the cores
            const Mat* ws[3] = {&L.wq, &L.wk, &L.wv};
            float* ys[3] = {M->q.data(), M->k.data(), M->v.data()};
            const float* bs[3] = {L.bq, L.bk, L.bv};
            matmul_n(M, 3, ws, M->xn.data(), n, ys, bs);
        }
        for (int t = 0; t < n; t++) {
            rope(M, &M->q[(size_t)t * E], M->n_head, pos + t);
            rope(M, &M->k[(size_t)t * kv_dim], M->n_head_kv, pos + t);
            float* kc = &M->k_cache[((size_t)l * M->n_ctx + pos + t) * kv_dim];
            float* vc = &M->v_cache[((size_t)l * M->n_ctx + pos + t) * kv_dim];
            std::memcpy(kc, &M->k[(size_t)t * kv_dim], kv_dim * sizeof(float));
            std::memcpy(vc, &M->v[(size_t)t * kv_dim], kv_dim * sizeof(float));
        }
        AttnJob aj{M, l, n, pos};
        M->pool.run(attn_worker, &aj);
        matmul(M, L.wo, M->att.data(), n, M->xn.data(), nullptr);
        for (size_t i = 0; i < (size_t)n * E; i++) M->x[i] += M->xn[i];
        for (int t = 0; t < n; t++) rmsnorm(&M->x[(size_t)t * E], L.ffn_norm, &M->xn[(size_t)t * E], E, M->eps);
        {
            const Mat* ws[2] = {&L.gate, &L.up};
            float* ys[2] = {M->hb.data(), M->hb2.data()};
            const float* bs[2] = {nullptr, nullptr};
            matmul_n(M, 2, ws, M->xn.data(), n, ys, bs);
        }
        for (size_t i = 0; i < (size_t)n * F; i++) {
            const float g = M->hb[i];
            M->hb[i] = g / (1.0f + std::exp(-g)) * M->hb2[i];  // SwiGLU
        }
        matmul(M, L.down, M->hb.data(), n, M->xn.data(), nullptr);
        for (size_t i = 0; i < (size_t)n * E; i++) M->x[i] += M->xn[i];
    }
    if (want_logits == 1) {
        rmsnorm(&M->x[(size_t)(n - 1) * E], M->output_norm, M->xn.data(), E, M->eps);
        matmul(M, M->output, M->xn.data(), 1, M->logits.data(), nullptr);
    } else if (want_logits == 2) {  // checking several guessed words at once: the table is read once for all
        for (int t = 0; t < n; t++) rmsnorm(&M->x[(size_t)t * E], M->output_norm, &M->xn[(size_t)t * E], E, M->eps);
        matmul(M, M->output, M->xn.data(), n, all_out, nullptr);
    }
}

}  // namespace

#ifdef CE_METAL
#include "metal_backend.mm"
#endif

static void forward(CEModel* M, const int* tokens, int n, int pos, int want_logits, float* all_out = nullptr) {
#ifdef CE_METAL
    if (M->gpu_on && M->gpu) { gpu_forward(M, tokens, n, pos, want_logits, all_out); return; }
#endif
    forward_chunk(M, tokens, n, pos, want_logits, all_out);
}

extern "C" {

// Process `n` tokens starting at position `pos` (everything before `pos` must already be in the cache).
// Writes the next-token scores (n_vocab floats) for the last token into `logits` if it isn't null.
int ce_eval(CEModel* M, const int* tokens, int n, int pos, float* logits) {
    if (n <= 0) return 0;
    if (pos + n > M->n_ctx) return -1;
    for (int i = 0; i < n; i += M->max_chunk) {
        const int c = n - i < M->max_chunk ? n - i : M->max_chunk;
        const bool last = i + c >= n;
        forward(M, tokens + i, c, pos + i, (last && logits != nullptr) ? 1 : 0);
    }
    if (logits) std::memcpy(logits, M->logits.data(), sizeof(float) * M->n_vocab);
    return 0;
}

// Like ce_eval for a few tokens (at most 16), but writes the next-token scores after EVERY one of them into
// `logits` (n x n_vocab): used to check guessed words in one pass (speculative decoding).
int ce_eval_all(CEModel* M, const int* tokens, int n, int pos, float* logits) {
    if (n <= 0 || n > 16) return -2;
    if (pos + n > M->n_ctx) return -1;
    forward(M, tokens, n, pos, 2, logits);
    return 0;
}

// The graphics chip (call after every ce_tensor). 0 = ready (then switch with ce_gpu_use); otherwise `err` says why.
int ce_gpu_enable(CEModel* M, const char* source, char* err, int errlen) {
#ifdef CE_METAL
    if (M->gpu) return 0;
    return gpu_init(M, source, err, errlen);
#else
    (void)M; (void)source;
    snprintf(err, errlen, "this build of Click Engine has no GPU support");
    return -9;
#endif
}

const char* ce_gpu_name(CEModel* M) {
#ifdef CE_METAL
    if (M->gpu) return ((Gpu*)M->gpu)->name;
#endif
    (void)M;
    return "";
}

// 1 = run on the GPU, 0 = on the processor. Each keeps its own memory of the text, so the caller starts over.
int ce_gpu_use(CEModel* M, int on) {
    if (on && !M->gpu) return -1;
    M->gpu_on = on != 0;
    return 0;
}

int ce_n_ctx(CEModel* M) { return M->n_ctx; }
// call before ce_tensor: 1 = layers in 4-bit (CQ4), 3 = the output table too, 0 = all 8-bit
void ce_set_q4(CEModel* M, int flags) { M->q4_flags = flags; }

// use a 4-bit copy saved earlier (call after ce_set_q4, before ce_tensor). 0 = using it, -1 = can't open it.
int ce_q4_open(CEModel* M, const char* path) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) return -1;
    struct stat st;
    fstat(fd, &st);
    void* m = mmap(nullptr, st.st_size, PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (m == MAP_FAILED) return -1;
    M->q4_map = m;
    M->q4_cache = (const uint8_t*)m;
    M->q4_cache_size = st.st_size;
    M->q4_cursor = 0;
    return 0;
}

// bytes of the 4-bit copy in use (all of it must have been used, or the saved copy doesn't match the model)
uint64_t ce_q4_used(CEModel* M) { return M->q4_cache ? M->q4_cursor : 0; }

// save the 4-bit copy made during this load, so the next load doesn't have to convert (0 = saved)
int ce_q4_save(CEModel* M, const char* path) {
    FILE* f = fopen(path, "wb");
    if (!f) return -1;
    for (auto& b : M->owned)
        if (fwrite(b.data(), 1, b.size(), f) != b.size()) { fclose(f); return -2; }
    return fclose(f) == 0 ? 0 : -3;
}
int ce_threads(CEModel* M) { return M->pool.n; }

void ce_free(CEModel* M) {
    if (!M) return;
    munmap(M->map, M->map_size);
    if (M->q4_map) munmap(M->q4_map, M->q4_cache_size);
#ifdef CE_METAL
    gpu_free(M);
#endif
    delete M;
}

}  // extern "C"
