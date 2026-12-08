# Blog 11 executed verification — December 8, 2026

- Independently reproduced all 192 transformed quarterly observations with direct monthly averages and scalar log ratios from frozen FRED files. Checked complete three-month quarters, source joins and source hashes.
- Independently solved the posterior normal equations and recovered the posterior scale matrix from residual and prior-deviation quadratic forms. All 27 coefficient/covariance MCMC averages agree with analytic NIW posterior means within two Monte Carlo standard errors (maximum 1.93).
- Checked all 12,000 covariance draws are positive definite and all main/sensitivity rate impacts are .25 points. Baseline growth/inflation impacts are zero by the imposed identification.
- Independently reproduced 100 horizon/draw response cases via powers of a companion matrix instead of the estimator's IRF recursion, plus sampled alternative-order impacts.
- Independently interpolated all 78 rows of posterior-response median/95% endpoints. Independently reproduced rank-normalized split R-hat for a coefficient, a covariance element and a four-quarter inflation response. ArviZ supplies full rank R-hat, bulk/tail ESS and MCSE for 63 stochastic quantities.
- Four chains retain 12,000 total draws. Maximum rank R-hat 1.00081, minimum bulk ESS 10,573.9, minimum tail ESS 11,051.3. Fourteen unstable coefficient draws remain in all finite-horizon summaries.
- All three figures were inspected visually for units, labels, timing, interval meaning and trace display. Main prose is generated directly from saved results and remains within 600–800 words.

A fresh copy without results recreated all fourteen computational result files byte-for-byte from an unrelated working directory. Public browser checks follow publication. The price puzzle remains part of the reported result. The ordering sensitivity shares the same reduced-form posterior and demonstrates conditional structural interpretation, not an empirical selection of the correct ordering.
