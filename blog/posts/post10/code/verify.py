"""Independent audit of saved inputs, forecasts and reported statistics."""
from pathlib import Path
import csv,json,math,datetime
import numpy as np
P=Path(__file__).resolve().parents[1]
R=P/'results'
with (P/'data/day.csv').open() as f:
    rows=list(csv.DictReader(f))
source={r['dteday']:r for r in rows}
with (R/'model_inputs.csv').open() as f:
    features=list(csv.DictReader(f))
# Check all lagged/rolling inputs by direct lookup in the source rows.
for row in features:
    day=datetime.date.fromisoformat(row['date'])
    for lag,col in [(1,'lag_1'),(7,'lag_7')]:
        ref=source[str(day-datetime.timedelta(days=lag))]
        assert float(row[col])==float(ref['cnt'])
    for length in [7,28]:
        values=[float(source[str(day-datetime.timedelta(days=i))]['cnt']) for i in range(1,length+1)]
        assert abs(float(row[f'mean_{length}'])-math.fsum(values)/length)<1e-7
    for col in ['temp','hum','windspeed']:
        ref=source[str(day-datetime.timedelta(days=1))]
        assert abs(float(row['previous_'+col])-float(ref[col]))<1e-10
    assert float(row['actual'])==float(source[row['date']]['cnt'])
with (R/'test_predictions.csv').open() as f:
    predictions=list(csv.DictReader(f))
with (R/'test_metrics.csv').open() as f:
    metrics={r['model']:r for r in csv.DictReader(f)}
assert len(predictions)==366
for row in predictions:
    day=datetime.date.fromisoformat(row['date'])
    assert day.year==2012
    assert float(row['Last week'])==float(source[str(day-datetime.timedelta(days=7))]['cnt'])
for model,summary in metrics.items():
    errors=[float(r[model])-float(r['actual']) for r in predictions]
    mae=math.fsum(abs(e) for e in errors)/len(errors)
    rmse=math.sqrt(math.fsum(e*e for e in errors)/len(errors))
    assert abs(mae-float(summary['mae']))<1e-7
    assert abs(rmse-float(summary['rmse']))<1e-7
with (R/'ridge_coefficients.csv').open() as f:
    coefficients={r['feature']:float(r['coefficient']) for r in csv.DictReader(f)}
feature_by_date={r['date']:r for r in features}
for row in predictions:
    values=feature_by_date[row['date']]
    estimate=max(0,coefficients['intercept']+math.fsum(coefficients[k]*float(values[k]) for k in coefficients if k!='intercept'))
    assert abs(estimate-float(row['Ridge']))<1e-6
with (R/'ridge_scaler.csv').open() as f:
    scaling=list(csv.DictReader(f))
training=[r for r in features if r['split']=='train']
for scale in scaling:
    average=math.fsum(float(r[scale['feature']]) for r in training)/len(training)
    assert abs(average-float(scale['training_mean']))<1e-6
with (R/'cv_folds.csv').open() as f:
    folds=list(csv.DictReader(f))
for row in folds:
    assert row['train_end']<row['validation_start']
    assert row['validation_end']<'2012-01-01'
with (R/'cv_results.csv').open() as f:
    cv=list(csv.DictReader(f))
with (R/'cv_candidates.csv').open() as f:
    candidates=list(csv.DictReader(f))
for candidate in candidates:
    scores=[float(r['mae']) for r in cv if r['candidate_id']==candidate['candidate_id']]
    assert len(scores)==3
    assert abs(math.fsum(scores)/3-float(candidate['cv_mae']))<1e-7
s=json.loads((R/'summary.json').read_text())
chosen=min(candidates,key=lambda r:float(r['cv_mae']))
assert chosen['model']==s['chosen_model_from_cv']
# Independent manual percentile interpolation for saved bootstrap draws.
with (R/'paired_block_bootstrap.csv').open() as f:
    boot=sorted(float(r['mae_difference']) for r in csv.DictReader(f))
def percentile(p):
    h=(len(boot)-1)*p
    lo=int(h)
    return boot[lo]+(boot[min(lo+1,len(boot)-1)]-boot[lo])*(h-lo)
assert max(abs(a-b) for a,b in zip([percentile(.025),percentile(.975)],s['paired_block_ci95']))<1e-8
with (R/'permutation_repeats.csv').open() as f:
    repeats=list(csv.DictReader(f))
with (R/'permutation_importance.csv').open() as f:
    importance=list(csv.DictReader(f))
for row in importance:
    values=[float(r['mae_increase']) for r in repeats if r['feature_group']==row['feature_group']]
    assert len(values)==30
    assert abs(math.fsum(values)/30-float(row['mean']))<1e-8
# Recover the largest error independently across the entire held-out year.
worst=max(predictions,key=lambda r:abs(float(r[s['chosen_model_from_cv']])-float(r['actual'])))
assert worst['date']==s['worst_day']['date']
report={'status':'passed','input_rows_checked':len(features),'test_days_checked':len(predictions),'cv_candidates_checked':len(candidates),'chronological_folds_checked':len(folds),'importance_groups_checked':len(importance),'bootstrap_draws_checked':len(boot),'scope':'Source-based lags and rolling windows, all forecast metrics, chronology, selection, permutation aggregation and independent percentile interpolation.'}
(R/'verification.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
