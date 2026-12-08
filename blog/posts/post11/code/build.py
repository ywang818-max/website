"""Bayesian three-variable VAR and recursively identified monetary-policy IRFs.
Genuine two-block Gibbs transitions alternate B | Sigma,Y and Sigma | B,Y.
"""
from pathlib import Path
import os
os.environ.setdefault('MPLCONFIGDIR','/private/tmp/blog11-mpl')
import hashlib,json,platform
import numpy as np
import pandas as pd
from scipy.stats import invwishart
import arviz as az

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'
OUT.mkdir(exist_ok=True)
cfg=json.loads((ROOT/'data/design.json').read_text())
names=cfg['variables']
m=len(names)
p=cfg['lags']
k=1+m*p
q=pd.read_csv(ROOT/'data/quarterly.csv',parse_dates=['observation_date']).set_index('observation_date')
z=pd.read_csv(ROOT/'data/monthly.csv',parse_dates=['observation_date']).set_index('observation_date')
assert q.index.is_unique and z.index.is_unique
z=z.loc['1959-01-01':'2007-12-31',['CPIAUCSL','FEDFUNDS']]
assert z.notna().all().all()
assert (z.groupby(z.index.to_period('Q')).size()==3).all()
monthly=z.groupby(z.index.to_period('Q')).mean()
q.index=q.index.to_period('Q')
levels=q[['GDPC1']].join(monthly,how='inner').loc['1959Q1':'2007Q4']
assert levels.notna().all().all() and (levels>0).all().all()
assert len(levels)==196
levels.rename_axis('quarter').to_csv(OUT/'quarterly_levels.csv')
data=pd.DataFrame(index=levels.index)
data[names[0]]=400*np.log(levels.GDPC1).diff()
data[names[1]]=400*np.log(levels.CPIAUCSL).diff()
data[names[2]]=levels.FEDFUNDS
data=data.dropna()
sample=data.loc[cfg['first_estimation_quarter']:cfg['last_estimation_quarter']]
mu=sample.mean().to_numpy()
scale=sample.std(ddof=1).to_numpy()
standard=(data-mu)/scale
all_design=pd.concat([pd.Series(1,index=standard.index,name='intercept')]+[standard.shift(lag).rename(columns=lambda name:f'{name}_L{lag}') for lag in range(1,p+1)],axis=1)
X=all_design.loc[sample.index].to_numpy()
Y=standard.loc[sample.index].to_numpy()
assert len(Y)==192 and np.isfinite(X).all() and np.isfinite(Y).all()
T=len(Y)
sample.rename_axis('quarter').to_csv(OUT/'model_data.csv')
pd.DataFrame({'variable':names,'mean':mu,'scale':scale}).to_csv(OUT/'scaling.csv',index=False)

# Matrix-normal / inverse-Wishart prior. V0 is row covariance conditional on Sigma.
B0=np.zeros((k,m))
v=np.array([cfg['prior_intercept_variance']]+[cfg['prior_lag_sd']**2/lag**2 for lag in range(1,p+1) for _ in range(m)])
V0=np.diag(v)
P0=np.diag(1/v)
nu0=cfg['prior_inverse_wishart_df']
S0=(nu0-m-1)*np.eye(m)
Vn=np.linalg.inv(P0+X.T@X)
Bn=Vn@(P0@B0+X.T@Y)
Sn=S0+Y.T@Y+B0.T@P0@B0-Bn.T@np.linalg.solve(Vn,Bn)
Sn=(Sn+Sn.T)/2
nu_n=nu0+T
expected_sigma=Sn/(nu_n-m-1)
Lvn=np.linalg.cholesky(Vn)
Bdraws=np.empty((cfg['chains'],cfg['retained_per_chain'],k,m))
Sdraws=np.empty((cfg['chains'],cfg['retained_per_chain'],m,m))

for chain in range(cfg['chains']):
    rng=np.random.default_rng(cfg['seed']+chain)
    # Dispersed positive-definite starting covariances are discarded in warmup.
    Sigma=expected_sigma*(0.25*4**(chain/3))
    for iteration in range(cfg['warmup']+cfg['retained_per_chain']):
        B=Bn+Lvn@rng.normal(size=(k,m))@np.linalg.cholesky(Sigma).T
        residual=Y-X@B
        prior_deviation=B-B0
        conditional_scale=S0+residual.T@residual+prior_deviation.T@P0@prior_deviation
        # The coefficient prior adds k to this CONDITIONAL inverse-Wishart df.
        Sigma=invwishart.rvs(df=nu0+T+k,scale=conditional_scale,random_state=rng)
        if iteration>=cfg['warmup']:
            index=iteration-cfg['warmup']
            Bdraws[chain,index]=B
            Sdraws[chain,index]=Sigma

hmax=cfg['irf_horizon_quarters']
responses=np.empty((cfg['chains'],cfg['retained_per_chain'],hmax+1,m))
sensitivity=np.empty_like(responses)
radii=np.empty((cfg['chains'],cfg['retained_per_chain']))
D=np.diag(scale)
Dinv=np.diag(1/scale)
permutation=cfg['sensitivity_order']

def impulse_path(matrices,impact):
    result=np.zeros((hmax+1,m))
    result[0]=impact
    for horizon in range(1,hmax+1):
        for lag in range(1,min(p,horizon)+1):
            result[horizon]+=matrices[lag-1]@result[horizon-lag]
    return result

for chain in range(cfg['chains']):
    for draw in range(cfg['retained_per_chain']):
        B=Bdraws[chain,draw]
        covariance=D@Sdraws[chain,draw]@D
        matrices=[D@B[1+lag*m:1+(lag+1)*m,:].T@Dinv for lag in range(p)]
        companion=np.block([[*matrices],[np.eye(m),np.zeros((m,m))]])
        radii[chain,draw]=max(abs(np.linalg.eigvals(companion)))
        impact=np.linalg.cholesky(covariance)[:,-1]
        impact*=cfg['shock_percentage_points']/impact[2]
        responses[chain,draw]=impulse_path(matrices,impact)
        alternative=np.linalg.cholesky(covariance[np.ix_(permutation,permutation)])[:,0]
        impact_alt=np.empty(m)
        impact_alt[permutation]=alternative
        impact_alt*=cfg['shock_percentage_points']/impact_alt[2]
        sensitivity[chain,draw]=impulse_path(matrices,impact_alt)

# Save all draws, including finite-horizon responses for unstable coefficient draws.
for chain in range(cfg['chains']):
    np.savez_compressed(OUT/f'posterior_chain_{chain+1}.npz',B=Bdraws[chain],Sigma=Sdraws[chain],irf=responses[chain],alternative_irf=sensitivity[chain],spectral_radius=radii[chain])
np.savez_compressed(OUT/'posterior_parameters.npz',X=X,Y=Y,B0=B0,V0=V0,nu0=nu0,S0=S0,Bn=Bn,Vn=Vn,Sn=Sn,nu_n=nu_n,scale=scale,mean=mu)

rows=[]
for label,draws in [('Rate last',responses),('Rate first',sensitivity)]:
    for horizon in range(hmax+1):
        for variable,name in enumerate(names):
            values=draws[:,:,horizon,variable].reshape(-1)
            low,median,high=np.quantile(values,[.025,.5,.975])
            rows.append({'identification':label,'horizon_quarters':horizon,'variable':name,'median':median,'lower95':low,'upper95':high,'probability_negative':np.mean(values<0)})
irf=pd.DataFrame(rows)
irf.to_csv(OUT/'irf_summary.csv',index=False)

# Rank-normalized split R-hat and bulk/tail ESS for every stochastic parameter
# and the main-order finite-horizon responses. Fixed h=0 normalizations are omitted.
monitored={}
for row in range(k):
    for column in range(m):
        monitored[f'B[{row},{column}]']=Bdraws[:,:,row,column]
for row in range(m):
    for column in range(row,m):
        monitored[f'Sigma[{row},{column}]']=Sdraws[:,:,row,column]
for horizon in range(1,hmax+1):
    for variable in range(m):
        monitored[f'IRF[{horizon},{variable}]']=responses[:,:,horizon,variable]
diagnostics=[]
for name,values in monitored.items():
    diagnostics.append({'quantity':name,'mean':float(values.mean()),'rank_split_rhat':float(az.rhat(values,method='rank')),'bulk_ess':float(az.ess(values,method='bulk')),'tail_ess':float(az.ess(values,method='tail')),'mcse_mean':float(az.mcse(values,method='mean'))})
diagnostics=pd.DataFrame(diagnostics)
diagnostics.to_csv(OUT/'mcmc_diagnostics.csv',index=False)
trace_rows=[]
for chain in range(cfg['chains']):
    for draw in range(cfg['retained_per_chain']):
        trace_rows.append({'chain':chain+1,'draw':draw+1,'rate_own_lag1':Bdraws[chain,draw,3,2],'rate_residual_sd':scale[2]*np.sqrt(Sdraws[chain,draw,2,2]),'inflation_response_h4':responses[chain,draw,4,1]})
pd.DataFrame(trace_rows).to_csv(OUT/'trace_values.csv.gz',index=False,compression={'method':'gzip','mtime':0})

# Analytic NIW moments provide a separate distributional check on the Gibbs sampler.
moments=[]
for row in range(k):
    for col in range(m):
        values=Bdraws[:,:,row,col]
        mcse=float(az.mcse(values,method='mean'))
        moments.append({'parameter':f'B[{row},{col}]','analytic_mean':Bn[row,col],'mcmc_mean':values.mean(),'mcse':mcse,'error_in_mcse':abs(values.mean()-Bn[row,col])/mcse})
for row in range(m):
    for col in range(row,m):
        values=Sdraws[:,:,row,col]
        mcse=float(az.mcse(values,method='mean'))
        moments.append({'parameter':f'Sigma[{row},{col}]','analytic_mean':expected_sigma[row,col],'mcmc_mean':values.mean(),'mcse':mcse,'error_in_mcse':abs(values.mean()-expected_sigma[row,col])/mcse})
pd.DataFrame(moments).to_csv(OUT/'analytic_moment_check.csv',index=False)
summary={'question':'What follows an unexpected quarter-point monetary tightening?',
         'first_quarter':str(sample.index.min()),'last_quarter':str(sample.index.max()),'observations':T,'lags':p,'coefficients':k*m,
         'chains':cfg['chains'],'warmup_per_chain':cfg['warmup'],'retained_per_chain':cfg['retained_per_chain'],'total_retained':cfg['chains']*cfg['retained_per_chain'],
         'maximum_rank_split_rhat':float(diagnostics.rank_split_rhat.max()),'minimum_bulk_ess':float(diagnostics.bulk_ess.min()),'minimum_tail_ess':float(diagnostics.tail_ess.min()),
         'unstable_draw_share':float(np.mean(radii>=1)),'maximum_analytic_mean_error_mcse':float(max(row['error_in_mcse'] for row in moments)),
         'responses_h4':irf[(irf.identification=='Rate last')&(irf.horizon_quarters==4)].to_dict(orient='records'),
         'responses_h8':irf[(irf.identification=='Rate last')&(irf.horizon_quarters==8)].to_dict(orient='records'),
         'alternative_impact':irf[(irf.identification=='Rate first')&(irf.horizon_quarters==0)].to_dict(orient='records'),
         'versions':{'python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,'arviz':az.__version__},
         'input_hashes':{path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted((ROOT/'data').glob('*.csv'))}}
(OUT/'summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
