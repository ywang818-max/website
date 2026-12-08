"""Independent source, posterior-moment and structural-response checks."""
from pathlib import Path
import csv,json,math
import numpy as np
import pandas as pd
from scipy.stats import norm,rankdata
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'
parameters=np.load(OUT/'posterior_parameters.npz')
chains=[np.load(OUT/f'posterior_chain_{i+1}.npz') for i in range(4)]
draws={key:np.stack([chain[key] for chain in chains]) for key in chains[0].files}
B=draws['B']
S=draws['Sigma']
R=draws['irf']
A=draws['alternative_irf']
# Direct scalar calculations independently reproduce quarterly averaging and growth.
monthly=list(csv.DictReader((ROOT/'data/monthly.csv').open()))
quarterly=list(csv.DictReader((ROOT/'data/quarterly.csv').open()))
month_by_quarter={}
for row in monthly:
    year=int(row['observation_date'][:4])
    month=int(row['observation_date'][5:7])
    if 1959<=year<=2007:
        key=f'{year}Q{(month-1)//3+1}'
        month_by_quarter.setdefault(key,[]).append(row)
gdp={f"{row['observation_date'][:4]}Q{(int(row['observation_date'][5:7])-1)//3+1}":float(row['GDPC1']) for row in quarterly}
levels={}
for key,rows in month_by_quarter.items():
    assert len(rows)==3
    levels[key]=(gdp[key],math.fsum(float(r['CPIAUCSL']) for r in rows)/3,math.fsum(float(r['FEDFUNDS']) for r in rows)/3)
model=list(csv.DictReader((OUT/'model_data.csv').open()))
for row in model:
    key=row['quarter']
    year=int(key[:4]);quarter=int(key[-1])
    previous=f'{year}Q{quarter-1}' if quarter>1 else f'{year-1}Q4'
    calculated=[400*math.log(levels[key][0]/levels[previous][0]),400*math.log(levels[key][1]/levels[previous][1]),levels[key][2]]
    observed=[float(row[n]) for n in ['Real GDP growth','CPI inflation','Federal funds rate']]
    assert max(abs(a-b) for a,b in zip(calculated,observed))<1e-10
assert len(model)==192
X,Y=parameters['X'],parameters['Y']
V0=parameters['V0']
B0=parameters['B0']
# Posterior normal equations checked through linear solves.
precision=np.linalg.inv(V0)+X.T@X
bn=np.linalg.solve(precision,np.linalg.solve(V0,B0)+X.T@Y)
assert np.max(abs(bn-parameters['Bn']))<1e-12
residual=Y-X@bn
deviation=bn-B0
sn=parameters['S0']+residual.T@residual+deviation.T@np.linalg.solve(V0,deviation)
assert np.max(abs(sn-parameters['Sn']))<1e-10
moments=pd.read_csv(OUT/'analytic_moment_check.csv')
assert moments.error_in_mcse.max()<5
assert np.all(np.linalg.eigvalsh(S)>0)
assert np.max(abs(R[:,:,0,0:2]))<1e-14
assert np.max(abs(R[:,:,0,2]-.25))<1e-14
assert np.max(abs(A[:,:,0,2]-.25))<1e-14
# Independently use powers of a companion matrix instead of IRF recursion.
scale=parameters['scale']
D=np.diag(scale)
Di=np.diag(1/scale)
for chain in range(4):
    for index in [0,333,999,1999,2999]:
        b=B[chain,index]
        matrices=[D@b[1:4].T@Di,D@b[4:7].T@Di]
        companion=np.zeros((6,6))
        companion[:3,:3]=matrices[0]
        companion[:3,3:]=matrices[1]
        companion[3:,:3]=np.eye(3)
        covariance=D@S[chain,index]@D
        H=np.linalg.cholesky(covariance)
        assert np.max(abs(H@H.T-covariance))<1e-10
        impact=H[:,2]*(.25/H[2,2])
        state=np.r_[impact,np.zeros(3)]
        for horizon in [0,1,4,8,12]:
            independent=(np.linalg.matrix_power(companion,horizon)@state)[:3]
            assert np.max(abs(independent-R[chain,index,horizon]))<1e-12
        order=[2,0,1]
        Hnew=np.linalg.cholesky(covariance[np.ix_(order,order)])
        alt=np.empty(3)
        alt[order]=Hnew[:,0]
        alt*=.25/alt[2]
        assert np.max(abs(alt-A[chain,index,0]))<1e-12
# Recompute all pointwise interval endpoints using a manual interpolation routine.
def percentile(values,probability):
    values=sorted(map(float,values))
    coordinate=(len(values)-1)*probability
    lo=int(coordinate)
    return values[lo]+(values[min(lo+1,len(values)-1)]-values[lo])*(coordinate-lo)
for row in csv.DictReader((OUT/'irf_summary.csv').open()):
    values=R if row['identification']=='Rate last' else A
    variable=['Real GDP growth','CPI inflation','Federal funds rate'].index(row['variable'])
    series=values[:,:,int(row['horizon_quarters']),variable].reshape(-1)
    for p,key in [(.025,'lower95'),(.5,'median'),(.975,'upper95')]:
        assert abs(percentile(series,p)-float(row[key]))<1e-12
# Independent rank-normalized split-Rhat for representative quantities.
def ordinary_rhat(values):
    chains,n=values.shape
    within=np.var(values,axis=1,ddof=1).mean()
    between=n*np.var(values.mean(axis=1),ddof=1)
    return math.sqrt(((n-1)*within/n+between/n)/within)
def rank_split_rhat(values):
    n=values.shape[1]//2
    split=np.concatenate([values[:,:n],values[:,-n:]],axis=0)
    folded=abs(split-np.median(split))
    output=[]
    for array in [split,folded]:
        ranks=rankdata(array.reshape(-1),method='average')
        normalized=norm.ppf((ranks-.375)/(len(ranks)+.25)).reshape(array.shape)
        output.append(ordinary_rhat(normalized))
    return max(output)
diag=pd.read_csv(OUT/'mcmc_diagnostics.csv').set_index('quantity')
for name,values in [('B[3,2]',B[:,:,3,2]),('Sigma[2,2]',S[:,:,2,2]),('IRF[4,1]',R[:,:,4,1])]:
    assert abs(rank_split_rhat(values)-diag.loc[name,'rank_split_rhat'])<1e-12
report={'status':'passed','quarterly_rows_independently_checked':192,'positive_definite_covariances_checked':12000,'analytic_moments_checked':len(moments),'companion_power_cases':100,'irf_interval_rows_checked':78,'rank_rhat_quantities_checked':3,'maximum_analytic_mean_error_mcse':float(moments.error_in_mcse.max())}
(OUT/'verification.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
