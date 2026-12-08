# Blog 10 — day-ahead bike-share demand

Article: https://ywang818-max.github.io/website/blog/posts/post10/

## Reproduce from the frozen source

Python 3.12 was used. Create an environment and install the pinned packages, then run the analysis and independent verification. No account or network download is needed after obtaining this post directory.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r code/requirements.txt
python code/build.py
python code/verify.py
```

Paths resolve relative to each script, so the commands also work from another working directory. `build.py` regenerates all numeric outputs in `results/`. The chosen model and parameters are selected exclusively by 2011 validation. Test evaluation and permutation interpretation occur afterward.

`python code/render.py` regenerates the article's numeric prose and three SVG figures. It also updates the committed website's `docs` using the existing site shell and Pandoc (including the copy bundled with RStudio). This rendering command expects the complete website checkout. Standard Quarto can render `index.qmd` once the figures exist. The two computational commands above require only this post directory.

## Data and provenance

- `data/day.csv` is the unchanged daily file from the UCI Bike Sharing archive. It has 731 daily observations January 1, 2011–December 31, 2012, no missing values, unique consecutive dates, and `casual + registered == cnt` on every day. The analysis uses daily records, not the repository's hourly-row count.
- `data/Readme.txt` preserves the dataset author's definitions and citation instructions.
- `data/source.json` records download URL, timestamp, original ZIP checksum and the included daily CSV checksum. The ZIP is only a download container and is not required for reproduction.
- `data/design.json` specifies the date split, seed, candidate grid and diagnostic parameters before fitting.

Dataset: UCI Bike Sharing, https://doi.org/10.24432/C5W894 . Publication requested by the dataset authors: Hadi Fanaee-T and João Gama, *Event labeling combining ensemble detectors and background knowledge*, https://doi.org/10.1007/s13748-013-0040-3 . Public download: https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip . This is historical Capital Bikeshare data, not a current Washington demand forecast.

## Prediction timing and features

A row dated t is predicted after day t−1 closes. Count lags 1 and 7, and rolling averages over t−1 through t−7/t−28, use completed days only. The target-day observed temperature, humidity, wind, weather classification, casual count and registered count are excluded. Yesterday's normalized temperature/humidity/wind are included. Their original normalized units are retained. The target-day calendar (weekday, holiday and working-day indicator), annual sine/cosine cycle and elapsed days since January 1, 2011 are available before that day begins. Weekdays are encoded in seven fixed indicator columns. No fitting step uses future labels or test-period scaling.

After dropping 28 warm-up days, 337 days January 29–December 31, 2011 train the models. All 366 days of 2012 are held out. Each test forecast can use the actual counts from earlier test days once those days have ended. This is rolling one-step evaluation with fixed fitted models, not a simultaneous 366-day forecast from December 2011. Validation follows that same one-step information rule.

Three expanding training windows of 157, 217 and 277 days validate on the following 60 days each. Ridge's StandardScaler is fitted within each training fold, never on the validation or test period. Alpha candidates are 0.1, 1, 10 and 100. Random forests use 300 trees, max depth 4 or unlimited, and minimum leaf sizes 2 or 10. All use the fixed seed 20261207. Eight total candidates are evaluated on identical folds by average MAE. The final ridge alpha is 10. The forest uses unrestricted depth and leaf size 10. The overall chosen ML algorithm, ridge, also has lower validation MAE than the last-week benchmark. Both algorithms then fit all 337 training days and remain fixed throughout 2012. Forecasts are clipped at zero consistently in tuning, testing and interpretation.

## Saved results and code

- `code/build.py`: input checks, feature engineering, chronological tuning, final fits, predictions, metrics and diagnostics.
- `code/verify.py`: independent direct-source feature checks, forecast-metric arithmetic, all ridge forecasts from saved original-unit coefficients, training-only scaler means, fold boundaries, tuning-score aggregation, interpretation summaries and percentile interpolation.
- `code/render.py`: three figures, generated numerical prose and existing-site rendering.
- `results/model_inputs.csv`: 703 eligible dated feature/target rows, with train/test designation.
- `results/cv_folds.csv`: exact training and validation date boundaries.
- `results/cv_results.csv`: all 24 candidate/fold MAEs.
- `results/cv_candidates.csv`: eight averaged candidate scores.
- `results/test_predictions.csv`: all 366 held-out actual outcomes and three predictions.
- `results/test_metrics.csv`: MAE, RMSE, signed bias and 90th-percentile absolute error.
- `results/ridge_coefficients.csv`: intercept and coefficients in original feature units, sufficient to independently reconstruct ridge predictions after nonnegative clipping.
- `results/ridge_scaler.csv`: final training-only scaling means and standard deviations.
- `results/permutation_repeats.csv`: all 150 group/shuffle results.
- `results/permutation_importance.csv`: means, sample SDs and ranges for five feature groups.
- `results/paired_block_bootstrap.csv`: 2,000 paired circular seven-day block bootstrap draws of MAE(ridge) minus MAE(last week).
- `results/summary.json`: article numbers, selection, versions and input checksum.
- `results/verification.json`: scope and status of executed numerical checks.
- `results/accuracy.svg`, `forecast_errors.svg`, `importance.svg`: publication figures.

## Interpretation and limits

MAE is the primary selection measure because errors in rental counts are readily interpretable for planning. RMSE gives larger misses more weight. Negative signed error means underprediction. The reported 21.7% MAE reduction divides the difference by the benchmark MAE. Ridge was chosen before the test outcomes were scored. The held-out year supports that choice, although further years and station-level decisions require their own evaluation.

The paired bootstrap samples starts uniformly among 366 dates, joins consecutive seven-day blocks with circular wraparound, and truncates each resample to 366 observations. The 2.5th/97.5th percentiles describe an approximate historical paired MAE-difference interval. The day sequence is dependent and seasonal. Seven-day blocks are a modeling choice, not evidence of validity under every longer-run dependence structure or future regime.

Interpretation uses grouped permutation on the held-out ridge forecasts without retuning afterward. Correlated recent-count features are shuffled together using one permutation per repeat. Calendar day-type indicators are also shuffled as a group, preserving their joint patterns. The five groups are recent demand, yesterday weather, annual sine/cosine, calendar day type and elapsed time. The mean increase in MAE measures reliance. Whiskers show the SD across 30 shuffles, not confidence intervals. Permutation can create combinations outside the usual joint distribution and cannot establish causal effects. Small importance for yesterday's weather does not measure the value of a genuine next-day weather forecast, which was unavailable here.

The October 29, 2012 point is selected mechanically as the largest ridge error over the entire held-out year. The article describes its observed collapse without attributing an unverified cause. The test is a historical illustration, with no claimed cost savings, station rebalancing solution or current operational deployment.

Methods: https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html and https://scikit-learn.org/stable/modules/permutation_importance.html .
