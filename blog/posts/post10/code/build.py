"""Chronological day-ahead demand prediction using a frozen public dataset."""
from pathlib import Path
import hashlib,json,platform
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'
OUT.mkdir(exist_ok=True)
cfg=json.loads((ROOT/'data/design.json').read_text())
raw=pd.read_csv(ROOT/'data/day.csv',parse_dates=['dteday']).sort_values('dteday')
assert len(raw)==731 and not raw.isna().any().any()
assert raw.dteday.is_unique
assert (raw.dteday.diff().dropna().dt.total_seconds()==86400).all()
assert (raw.casual+raw.registered==raw.cnt).all()

# Row t predicts day t, using only observations from t-1 or earlier.
x=pd.DataFrame(index=raw.index)
x['lag_1']=raw.cnt.shift(1)
x['lag_7']=raw.cnt.shift(7)
x['mean_7']=raw.cnt.shift(1).rolling(7).mean()
x['mean_28']=raw.cnt.shift(1).rolling(28).mean()
for field in ['temp','hum','windspeed']:
    x['previous_'+field]=raw[field].shift(1)
x['day_trend']=(raw.dteday-raw.dteday.min()).dt.days
angle=2*np.pi*raw.dteday.dt.dayofyear/365.25
x['annual_sin']=np.sin(angle)
x['annual_cos']=np.cos(angle)
x['holiday']=raw.holiday
x['workingday']=raw.workingday
for day in range(7):
    x[f'weekday_{day}']=(raw.weekday==day).astype(int)
valid=x.notna().all(axis=1)
x=x.loc[valid].reset_index(drop=True)
meta=raw.loc[valid,['dteday','cnt']].reset_index(drop=True)
train_ids=np.flatnonzero(meta.dteday.dt.year==cfg['training_year'])
test_ids=np.flatnonzero(meta.dteday.dt.year==cfg['test_year'])
assert len(train_ids)==337 and len(test_ids)==366
assert meta.dteday.iloc[train_ids].max()<meta.dteday.iloc[test_ids].min()
y=meta.cnt.to_numpy(dtype=float)

candidates=[]
for alpha in cfg['ridge_alpha']:
    candidates.append(('Ridge',{'alpha':alpha},make_pipeline(StandardScaler(),Ridge(alpha=alpha))))
for depth in cfg['forest_max_depth']:
    for leaf in cfg['forest_min_samples_leaf']:
        candidates.append(('Random forest',{'max_depth':depth,'min_samples_leaf':leaf},RandomForestRegressor(n_estimators=cfg['forest_trees'],max_depth=depth,min_samples_leaf=leaf,random_state=cfg['seed'],n_jobs=1)))

splitter=TimeSeriesSplit(n_splits=cfg['cv_splits'],test_size=cfg['cv_validation_days'])
folds=list(splitter.split(train_ids))
fold_rows=[]
for fold,(tr,va) in enumerate(folds,1):
    a,b=train_ids[tr],train_ids[va]
    assert meta.dteday.iloc[a].max()<meta.dteday.iloc[b].min()
    fold_rows.append({'fold':fold,'training_days':len(a),'train_start':str(meta.dteday.iloc[a].min().date()),'train_end':str(meta.dteday.iloc[a].max().date()),'validation_days':len(b),'validation_start':str(meta.dteday.iloc[b].min().date()),'validation_end':str(meta.dteday.iloc[b].max().date())})
pd.DataFrame(fold_rows).to_csv(OUT/'cv_folds.csv',index=False)

cv=[]
for candidate_id,(name,params,estimator) in enumerate(candidates):
    errors=[]
    for fold,(tr,va) in enumerate(folds,1):
        a,b=train_ids[tr],train_ids[va]
        fitted=clone(estimator).fit(x.iloc[a],y[a])
        pred=np.maximum(fitted.predict(x.iloc[b]),0)
        mae=float(np.mean(abs(y[b]-pred)))
        errors.append(mae)
        cv.append({'candidate_id':candidate_id,'model':name,'parameters':json.dumps(params,sort_keys=True),'fold':fold,'mae':mae})
cv=pd.DataFrame(cv)
cv.to_csv(OUT/'cv_results.csv',index=False)
avg=cv.groupby(['candidate_id','model','parameters'],sort=False).mae.mean().reset_index(name='cv_mae')
avg.to_csv(OUT/'cv_candidates.csv',index=False)
selected={}
for name in ['Ridge','Random forest']:
    best=avg[avg.model==name].sort_values(['cv_mae','candidate_id']).iloc[0]
    selected[name]=int(best.candidate_id)
# Choose ML model by training-period CV before reading held-out error metrics.
chosen_name=min(selected,key=lambda n:float(avg[avg.candidate_id==selected[n]].cv_mae.iloc[0]))
models={name:clone(candidates[i][2]).fit(x.iloc[train_ids],y[train_ids]) for name,i in selected.items()}

predictions=meta.iloc[test_ids].copy().rename(columns={'dteday':'date','cnt':'actual'})
predictions['Last week']=x.iloc[test_ids].lag_7.to_numpy()
for name,model in models.items():
    predictions[name]=np.maximum(model.predict(x.iloc[test_ids]),0)
# Save ridge in original feature units for an independent prediction calculation.
scaler,linear=models['Ridge'].steps[0][1],models['Ridge'].steps[1][1]
raw_coefficients=linear.coef_/scaler.scale_
raw_intercept=float(linear.intercept_-raw_coefficients@scaler.mean_)
pd.DataFrame({'feature':['intercept']+list(x.columns),'coefficient':[raw_intercept]+list(raw_coefficients)}).to_csv(OUT/'ridge_coefficients.csv',index=False)
pd.DataFrame({'feature':x.columns,'training_mean':scaler.mean_,'training_scale':scaler.scale_}).to_csv(OUT/'ridge_scaler.csv',index=False)
predictions.to_csv(OUT/'test_predictions.csv',index=False,float_format='%.12g')
metrics=[]
for name in ['Last week','Ridge','Random forest']:
    error=predictions[name].to_numpy()-predictions.actual.to_numpy()
    metrics.append({'model':name,'mae':float(np.mean(abs(error))),'rmse':float(np.sqrt(np.mean(error**2))),'mean_error':float(np.mean(error)),'p90_absolute_error':float(np.quantile(abs(error),.9))})
pd.DataFrame(metrics).to_csv(OUT/'test_metrics.csv',index=False)
# Save the training-only comparator CV result too.
baseline_cv=[]
for tr,va in folds:
    ids=train_ids[va]
    baseline_cv.extend(abs(y[ids]-x.iloc[ids].lag_7.to_numpy()))

# Group correlated inputs so their shared information is shuffled together.
groups={'Recent rental counts':['lag_1','lag_7','mean_7','mean_28'],
        'Yesterday weather':['previous_temp','previous_hum','previous_windspeed'],
        'Annual season':['annual_sin','annual_cos'],
        'Calendar day type':['holiday','workingday']+[f'weekday_{i}' for i in range(7)],
        'Elapsed time':['day_trend']}
model=models[chosen_name]
base_error=float(np.mean(abs(y[test_ids]-np.maximum(model.predict(x.iloc[test_ids]),0))))
rng=np.random.default_rng(cfg['seed'])
importance=[]
for group,features in groups.items():
    for repeat in range(cfg['permutation_repeats']):
        shuffled=x.iloc[test_ids].copy()
        order=rng.permutation(len(test_ids))
        shuffled.loc[:,features]=shuffled[features].to_numpy()[order]
        error=float(np.mean(abs(y[test_ids]-np.maximum(model.predict(shuffled),0))))
        importance.append({'model':chosen_name,'feature_group':group,'repeat':repeat+1,'mae_increase':error-base_error})
imp=pd.DataFrame(importance)
imp.to_csv(OUT/'permutation_repeats.csv',index=False)
importance_summary=imp.groupby('feature_group').mae_increase.agg(['mean','std','min','max']).reset_index().sort_values('mean',ascending=False)
importance_summary.to_csv(OUT/'permutation_importance.csv',index=False)
# Paired circular moving-block bootstrap preserves short runs of forecast errors.
delta=abs(predictions[chosen_name].to_numpy()-predictions.actual.to_numpy())-abs(predictions['Last week'].to_numpy()-predictions.actual.to_numpy())
rng=np.random.default_rng(cfg['seed']+1)
boot=[]
n=len(delta);block=cfg['bootstrap_block_days']
for repeat in range(cfg['bootstrap_repeats']):
    starts=rng.integers(0,n,size=int(np.ceil(n/block)))
    ids=((starts[:,None]+np.arange(block))%n).reshape(-1)[:n]
    boot.append(float(np.mean(delta[ids])))
pd.DataFrame({'replicate':range(1,len(boot)+1),'mae_difference':boot}).to_csv(OUT/'paired_block_bootstrap.csv',index=False)
features=x.copy()
features.insert(0,'date',meta.dteday)
features['actual']=y
features['split']=np.where(meta.dteday.dt.year==2011,'train','test')
features.to_csv(OUT/'model_inputs.csv',index=False,float_format='%.12g')
worst=predictions.assign(absolute_error=abs(predictions[chosen_name]-predictions.actual)).sort_values(['absolute_error','date'],ascending=[False,True]).iloc[0]
summary={'question':'Can day-ahead bike rental forecasts beat the same weekday last week?',
         'annual_mean_count':{str(year):float(group.cnt.mean()) for year,group in raw.groupby(raw.dteday.dt.year)},'training_max_count':float(y[train_ids].max()),'test_max_count':float(y[test_ids].max()),'raw_days':len(raw),'training_days':len(train_ids),'test_days':len(test_ids),'warmup_days_removed':int((~valid).sum()),
         'chosen_model_from_cv':chosen_name,
         'selected_parameters':{name:candidates[i][1] for name,i in selected.items()},
         'selected_cv_mae':{name:float(avg[avg.candidate_id==i].cv_mae.iloc[0]) for name,i in selected.items()},
         'baseline_cv_mae':float(np.mean(baseline_cv)),'metrics':metrics,
         'mae_difference_vs_last_week':float(np.mean(delta)),'paired_block_ci95':list(map(float,np.quantile(boot,[.025,.975]))),
         'top_importance':importance_summary.iloc[0].to_dict(),
         'worst_day':{'date':str(worst.date.date()),'actual':float(worst.actual),'prediction':float(worst[chosen_name]),'absolute_error':float(worst.absolute_error)},
         'versions':{'python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,'sklearn':sklearn.__version__},
         'source_sha256':hashlib.sha256((ROOT/'data/day.csv').read_bytes()).hexdigest()}
(OUT/'summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
