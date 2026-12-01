
#include <stdio.h>
#include <stdint.h>
#include <time.h>
typedef struct { float *alloc; float *aligned; int64_t off; int64_t sh[2]; int64_t st[2]; } desc2_t;
typedef struct { float *alloc; float *aligned; int64_t off; int64_t sh[1]; int64_t st[1]; } desc1_t;
static float A[24] = {0.5f, -1.0f, 2.0f, 0.0f, 1.5f, -0.5f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f, -2.0f, 0.5f, 0.0f, 3.0f, -1.0f, 2.0f, 0.0f, 0.0f, 0.5f, 0.5f, 0.5f, 0.5f};
static float B[18] = {1.0f, 2.0f, 3.0f, 4.0f, 5.0f, 6.0f, 7.0f, 8.0f, 9.0f, 10.0f, 11.0f, 12.0f, 13.0f, 14.0f, 15.0f, 16.0f, 17.0f, 18.0f};
static float BIAS[3] = {0.125f, -0.25f, 0.5f};
static float SINK[1] = {0};
extern void _mlir_ciface_main_kernel(desc2_t *out, desc2_t *a, desc2_t *b, desc1_t *bias);
static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1e3 + ts.tv_nsec / 1e6;
}
int main(void) {
    desc2_t da = {A, A, 0, {4, 6}, {6, 1}};
    desc2_t db = {B, B, 0, {6, 3}, {3, 1}};
    desc1_t dbias = {BIAS, BIAS, 0, {3}, {1}};
    desc2_t dc = {0, 0, 0, {0, 0}, {0, 0}};
    const int N = 20000;
    _mlir_ciface_main_kernel(&dc, &da, &db, &dbias);
    SINK[0] = dc.alloc[0];
    double t0 = now_ms();
    for (int i = 0; i < N; i++) {
        _mlir_ciface_main_kernel(&dc, &da, &db, &dbias);
        SINK[0] += dc.alloc[0];   /* 消费结果防优化删除 */
    }
    double total = now_ms() - t0;
    printf("kernel_us_per_call %.4f\n", total * 1000.0 / N);
    printf("calls %d total_ms %.2f sink %.1f\n", N, total, (double)SINK[0]);
    return 0;
}
