# Blog 11 — Bayesian SVAR with Gibbs MCMC

Article: https://ywang818-max.github.io/website/blog/posts/post11/

## Reproduce offline

Python 3.12 was used. With the public data files in this directory, no account or fresh download is needed to rerun the estimation.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r code/requirements.txt
python code/build.py
python code/verify.py
```

Paths resolve relative to each script, so these commands work from another working directory. `build.py` performs the genuine two-block Gibbs estimation, saves all 12,000 draws in four chain files, identifies both shock orderings, computes impulse-response summaries, and runs diagnostics. `verify.py` independently checks transformations, analytic posterior means, structural responses and selected rank-normalized R-hat calculations.

`python code/render.py` regenerates numerical article prose and three SVG figures. It also updates this full website checkout's prebuilt `docs` using the existing article shell and Pandoc (including the copy bundled with RStudio). Computational reproduction requires only this post directory. The rendering command expects the website checkout. Alternatively, Quarto can render `index.qmd` after the figures exist.

## Source files and transformations

`data/quarterly.csv` and `data/monthly.csv` are unchanged files extracted from a public FRED multi-series download. FRED returned a ZIP despite the request's `.csv` endpoint. The original download URL, timestamp and archive/extracted-file SHA256 hashes are in `data/source.json`; the download container is not required for reproduction. The supplied extracted files are the controlling inputs.

Sources and units:

- GDPC1, U.S. Bureau of Economic Analysis, real GDP in billions of chained 2017 dollars, seasonally adjusted annual rate, quarterly. https://fred.stlouisfed.org/series/GDPC1
- CPIAUCSL, U.S. Bureau of Labor Statistics, CPI index 1982–84=100, seasonally adjusted, monthly. https://fred.stlouisfed.org/series/CPIAUCSL
- FEDFUNDS, Board of Governors of the Federal Reserve System, effective federal funds rate in percent, not seasonally adjusted, monthly averages of daily rates. https://fred.stlouisfed.org/series/FEDFUNDS

The monthly file includes earlier observations. The analysis explicitly filters to 1959–2007 and checks exactly three complete monthly observations per quarter. It averages CPI levels and monthly rates within each quarter, then joins quarterly GDP. Growth and inflation are `400 * diff(log(level))`, annualized quarter-on-quarter log changes, in percent per year. The rate remains a quarterly average in percent. 1959 provides transformation and lag history. The estimation sample is 192 quarters, 1960Q1–2007Q4. The selected historical window and two-lag specification are illustrative choices, not data-selected optimal settings. Data are the downloaded revised vintage, not real-time releases.

## Model and prior

The reduced form is `Y = X B + U`, with three standardized outcomes, intercept and two lags of all outcomes. `B` has 7 rows and 3 columns. Outcomes are centered and scaled with the estimation-sample mean and sample SD. Those empirical scaling constants are held fixed, recorded in `results/scaling.csv`, and used in the conditional model and prior. This is an empirically scaled specification rather than a hierarchical model for scaling uncertainty.

The likelihood assumes conditionally independent Gaussian quarterly innovations with a constant 3×3 covariance Sigma. The prior is matrix-normal / inverse-Wishart:

- `B | Sigma ~ MN(B0, V0, Sigma)` with `B0 = 0`.
- `V0` is diagonal, intercept variance 10, first-lag row variances .25, second-lag row variances .0625. Thus the lag-row conditional scale decreases as 0.5/lag. Intercept is weakly regularized. These are row scales conditional on Sigma, not independent fixed marginal coefficient variances.
- `Sigma ~ IW(nu0, S0)` with `nu0=5` and `S0=I`. With dimension m=3, the prior mean covariance is `S0/(nu0−m−1)=I`. The prior is proper and permits nonstationary coefficient draws.

Let `P0 = inv(V0)`, `Vn = inv(P0 + X'X)`, `Bn = Vn(P0 B0 + X'Y)`, and `Sn = S0 + Y'Y + B0'P0 B0 − Bn' inv(Vn) Bn`. The analytic marginal posterior is `Sigma | Y ~ IW(nu0+T, Sn)` and `B | Sigma,Y ~ MN(Bn,Vn,Sigma)`.

The implemented Gibbs transition first draws B from its conditional matrix normal, then draws Sigma conditional on THAT coefficient draw using scale `S0 + (Y-XB)'(Y-XB) + (B-B0)'P0(B-B0)` and degrees of freedom `nu0+T+k`, where k=7. The coefficient-prior determinant contributes the extra k in this conditional distribution. Omitting it would target the wrong posterior. The available analytic marginal means are used for verification. This conjugate model could also be sampled directly, but actual alternating Gibbs transitions are used here to demonstrate MCMC as requested.

Four seeded chains start from different positive-definite covariance values. Each runs 4,000 iterations, discards the first 1,000, and retains 3,000 without thinning. Seed is 20261208 plus zero-based chain index. Figure 2 displays every tenth retained draw for readability only. All 12,000 draws enter diagnostics and economic summaries.

## Structural identification and responses

For each posterior draw, reduced-form innovations satisfy `u = H e` with orthogonal structural shocks of covariance identity and `H H' = Sigma`. The covariance alone permits many orthogonal rotations, so it cannot label the policy shock.

The baseline uses a lower-triangular Cholesky factor in the order growth, inflation, funds rate. Policy may react within the quarter to growth/inflation innovations. Growth and inflation have zero impact responses to the policy innovation, then respond at subsequent horizons. This is a strong quarterly timing restriction, not a fact learned from the likelihood. It also abstracts from real-time macroeconomic release delays.

Draw-specific coefficient matrices and covariances are converted back to original units before identification. The third impact column is rescaled so the rate rises by exactly .25 percentage points at horizon zero. IRFs are generated recursively for horizons 0–12 quarters, holding future structural innovations at zero. The GDP and CPI responses are annualized growth/inflation-rate deviations in percentage points, not cumulative GDP or price-level changes. The rate response is in percentage points of its level.

Sensitivity reorders variables as rate, growth, inflation, uses the first Cholesky shock, maps outcomes back to the original order and renormalizes the same .25-point rate impact. This alternative permits immediate growth/inflation responses while making policy contemporaneously unresponsive to their shocks. Both identifications use the SAME reduced-form posterior. Figure 3 displays baseline 95% pointwise credible intervals and medians for both specifications. Full alternative intervals are also in the saved CSV.

Bands are 2.5th and 97.5th posterior percentiles at each horizon, conditional on the prior, fixed sample, lag length and identification. They are not simultaneous bands or a complete model-uncertainty assessment. All draws, including the 14 dynamically unstable draws (0.1167%), remain in finite-horizon summaries. No stability rejection or undisclosed posterior filtering is performed. Stability is checked using the companion-matrix spectral radius.

## Results and files

- `index.qmd`: generated article, within the requested 600–800-word main-prose range.
- `data/design.json`: fixed settings and identification sensitivity.
- `code/build.py`, `verify.py`, `render.py`: readable estimation, independent verification and article/figure generation.
- `results/quarterly_levels.csv`: 196 complete quarters of GDP, quarter-mean CPI and rate levels, including 1959 history.
- `results/model_data.csv`: all 192 transformed estimation outcomes.
- `results/scaling.csv`: empirical centering/scaling constants.
- `results/posterior_parameters.npz`: design/outcome matrices and prior/analytic posterior matrices, for independent checks.
- `results/posterior_chain_1.npz` through `posterior_chain_4.npz`: all retained B, Sigma, baseline/alternative IRFs and spectral radii. Arrays are indexed by retained draw. Load with `numpy.load`; no pickle is used.
- `results/irf_summary.csv`: 78 variable/horizon/identification rows with posterior median, central 95% interval and probability of a negative response.
- `results/mcmc_diagnostics.csv`: rank-normalized split R-hat, bulk ESS, tail ESS and mean MCSE for all 63 stochastic scalar quantities (21 coefficients, 6 unique covariances, 36 baseline responses at horizons 1–12). Deterministic normalized impact values are omitted from stochastic diagnostics.
- `results/trace_values.csv.gz`: all 12,000 retained values of two displayed quantities plus rate residual SD.
- `results/analytic_moment_check.csv`: all 27 analytic coefficient/covariance posterior means compared with Gibbs averages in MCSE units. Largest discrepancy is about 1.93 MCSE.
- `results/summary.json`: article values, versions, diagnostics and source hashes.
- `results/verification.json`: scope and outcome of executed independent checks.
- `results/data.svg`, `chains.svg`, `responses.svg`: three publication figures.

The growth response at one year is about −.055 pp (95% interval −.094 to −.017). Inflation's response is +.051 pp (.004 to .098). The positive inflation response is interpreted as a price puzzle under this model. It is not taken as a general claim that rate increases cause inflation. The alternative order gives about +.109 pp at one year. No claim that favorable numerical diagnostics establish correct economic identification is made. Historical policy-regime changes, omitted information, prior choice and identification remain material limitations.

References: Stan posterior-analysis diagnostics https://mc-stan.org/docs/reference-manual/analysis.html ; Nathan S. Balke and Kenneth M. Emery, *Understanding the Price Puzzle*, Dallas Fed Economic Review Q4 1994, https://www.dallasfed.org/~/media/documents/research/er/1994/er9404b.pdf .
