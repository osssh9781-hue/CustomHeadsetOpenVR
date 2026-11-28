/* mxatlas: xatlas (Jonathan Young, MIT - LICENSE; github.com/jpcy/xatlas) behind a plain C call for Mecha Lab's
 * bake UVs (0.24.366, user: "uv도 블렌더 아니어도 되고 오픈소스들 가져와도 되니까 최대한 빠르고 퀄 좋게").
 *
 * int mxatlas_run(int nv, const float *V, int nf, const unsigned char *fvc, const int *idx, const int *mat,
 *                 int res, int padding, int iterations, float max_cost, int brute,
 *                 float *uv, int *out_w, int *out_h, int *out_charts)
 *   V: nv points (3 each); nf polygons, fvc[f] corners each, idx their point indices (sum fvc); mat: a material per
 *   polygon (charts never mix materials) or NULL.  res: the texture size the charts are packed for, padding in
 *   texels.  uv: one (u, v) per corner, 0..1.  Returns 0, else an error code. */
#include "xatlas.h"
#include <stdint.h>
#include <string.h>
#include <vector>

#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
#else
#define EXPORT extern "C" __attribute__((visibility("default")))
#endif

static int quiet(const char *, ...) { return 0; }

EXPORT int mxatlas_version(void) { return 1; }

EXPORT int mxatlas_run(int nv, const float *V, int nf, const unsigned char *fvc, const int *idx, const int *mat,
                       int res, int padding, int iterations, float max_cost, int brute,
                       float *uv, int *out_w, int *out_h, int *out_charts) {
  if (nv <= 0 || nf <= 0 || !V || !fvc || !idx || !uv) return 1;
  size_t nidx = 0;
  for (int f = 0; f < nf; f++) { if (fvc[f] < 3) return 2; nidx += fvc[f]; }
  for (size_t i = 0; i < nidx; i++) if (idx[i] < 0 || idx[i] >= nv) return 3;
  xatlas::SetPrint(quiet, false);
  xatlas::Atlas *atlas = xatlas::Create();
  xatlas::MeshDecl d;
  d.vertexPositionData = V;
  d.vertexCount = (uint32_t)nv;
  d.vertexPositionStride = sizeof(float) * 3;
  d.indexData = idx;
  d.indexCount = (uint32_t)nidx;
  d.indexFormat = xatlas::IndexFormat::UInt32;
  d.faceVertexCount = fvc;
  d.faceCount = (uint32_t)nf;
  std::vector<uint32_t> m;
  if (mat) { m.assign(mat, mat + nf); d.faceMaterialData = m.data(); }
  xatlas::AddMeshError err = xatlas::AddMesh(atlas, d, 1);
  if (err != xatlas::AddMeshError::Success) { xatlas::Destroy(atlas); return 10 + (int)err; }
  xatlas::ChartOptions co;
  co.maxIterations = iterations > 0 ? (uint32_t)iterations : 1;
  if (max_cost > 0.f) co.maxCost = max_cost;
  co.fixWinding = true;
  xatlas::PackOptions po;
  po.resolution = res > 0 ? (uint32_t)res : 1024;
  po.padding = padding >= 0 ? (uint32_t)padding : 2;
  po.bilinear = true;
  po.bruteForce = brute != 0;
  po.rotateCharts = true;
  po.rotateChartsToAxis = true;
  xatlas::Generate(atlas, co, po);
  if (atlas->meshCount < 1 || atlas->width == 0 || atlas->height == 0) { xatlas::Destroy(atlas); return 5; }
  const xatlas::Mesh &om = atlas->meshes[0];
  /* (xatlas.cpp patched: with polygons the output index array has one entry per polygon corner, in the input's
   * order) - each corner's uv; an ignored (degenerate) face's corners stay at 0 */
  float W = (float)atlas->width, H = (float)atlas->height;
  if (om.indexCount != nidx) { xatlas::Destroy(atlas); return 6; }
  for (size_t i = 0; i < nidx; i++) {
    uint32_t ov = om.indexArray[i];
    if (ov >= om.vertexCount) { uv[2 * i] = uv[2 * i + 1] = 0.f; continue; }
    uv[2 * i] = om.vertexArray[ov].uv[0] / W;
    uv[2 * i + 1] = om.vertexArray[ov].uv[1] / H;
  }
  if (out_w) *out_w = (int)atlas->width;
  if (out_h) *out_h = (int)atlas->height;
  if (out_charts) *out_charts = (int)atlas->chartCount;
  xatlas::Destroy(atlas);
  return 0;
}
