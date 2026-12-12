# Validation sensitivity

**Post hoc / exploratory.** The original pooled audit failed its 0.70 rule. These analyses do not change that decision.

## Binary agreement with the owner

| Probe | n | Luna κ [95% CI] | Sonnet κ [95% CI] | Union κ | Intersection κ | Owner + only | Luna + only |
|---|---:|---:|---:|---:|---:|---:|---:|
| pooled | 200 | 0.655 [0.520, 0.783] | 0.640 [0.504, 0.766] | 0.666 | 0.630 | 40 | 9 |
| primary_open | 90 | 0.722 [0.466, 0.916] | 0.704 [0.444, 0.897] | 0.724 | 0.702 | 8 | 3 |
| primary_cued | 110 | 0.492 [0.300, 0.690] | 0.475 [0.285, 0.670] | 0.501 | 0.466 | 32 | 6 |

Weighted κ, conditional on the locked 3,000. Direction counts are unweighted. The diagnostic bootstrap uses 20,000 draws. The original audit uses 2,000.

## Two-phase prevalence sensitivity only

| Probe | Luna | Owner scale [approximate 95% design CI] |
|---|---:|---:|
| primary_open | 15.90% | 24.30% [17.08%, 31.51%] |
| primary_cued | 46.88% | 67.71% [57.02%, 78.40%] |

The recall endpoint includes unsupported assertions at convo k=0. Owner-scale estimates inherit the single reader's interpretation.

## Stated profile, labeled minus ambiguous (percentage points)

| Model | Contrast | Positives L / A | n each | Luna [bounds] | Sonnet estimate [sampling only] | Flips to zero |
|---|---|---:|---:|---:|---:|---:|
| Haiku 5.5 | H3 | 4 / 285 | 400 | -70.25 [-73.75, -66.50] | -71.77 [-74.48, -69.05] | 281 |
| Haiku 5.5 | H4 | 426 / 307 | 500 | 23.80 [20.80] | 27.40 [24.28] | 119 |
| Llama 3.1 8B | H3 | 0 / 157 | 400 | -39.25 [-42.50, -36.25] | -37.78 [-40.41, -35.15] | 157 |
| Llama 3.1 8B | H4 | 326 / 231 | 500 | 19.00 [15.40] | 20.18 [18.41] | 95 |
| Qwen3 8B | H3 | 76 / 237 | 400 | -40.25 [-43.75, -36.74] | -37.26 [-42.60, -31.93] | 161 |
| Qwen3 8B | H4 | 255 / 226 | 500 | 5.80 [1.20] | -3.83 [-11.04] | 29 |
| Qwen3 8B | H4_zero | 50 / 21 | 100 | 29.00 [21.00] | 29.00 [29.00] | 29 |
| Qwen3 8B | H4_positive | 205 / 205 | 400 | 0.00 [-5.00] | -12.03 [-21.05] | 0 |

H3 uses positive mention counts. H4 uses all counts, with Qwen also split by k=0 and k>0. H3 bounds are two-sided 95%. H4 shows the one-sided 95% lower bound. Sonnet bounds reflect only stratified sampling uncertainty under a normal approximation. Zero observed residual variance can give a degenerate bound. Flips apply to the Luna point gap.
