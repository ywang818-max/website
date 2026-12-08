"""Regenerate the figure-led article and its existing GitHub Pages entry."""
from pathlib import Path
import base64,datetime,json,os,re,shutil,subprocess
os.environ.setdefault('MPLCONFIGDIR','/private/tmp/blog11-mpl')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'
s=json.loads((OUT/'summary.json').read_text())
data=pd.read_csv(OUT/'model_data.csv')
irf=pd.read_csv(OUT/'irf_summary.csv')
trace=pd.read_csv(OUT/'trace_values.csv.gz')
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','svg.hashsalt':'blog11','figure.facecolor':'white','axes.labelcolor':'#25384b','text.color':'#25384b'})
names=['Real GDP growth','CPI inflation','Federal funds rate']
colors=['#245b9e','#b2673a','#4b795b','#8b5a98']

def save(fig,name):
    fig.savefig(OUT/(name+'.svg'),bbox_inches='tight',metadata={'Date':None})
    fig.savefig('/private/tmp/blog11-'+name+'.png',bbox_inches='tight',dpi=140)
    plt.close(fig)

fig,axes=plt.subplots(3,1,figsize=(9,5.1),sharex=True)
dates=pd.PeriodIndex(data.quarter,freq='Q').to_timestamp()
for ax,name,color in zip(axes,names,colors):
    ax.plot(dates,data[name],color=color,lw=1)
    ax.axhline(0,color='#7f858b',lw=.5)
    ax.set_ylabel(name+'\n'+('Annualized %' if name!='Federal funds rate' else 'Percent'))
    ax.grid(alpha=.10)
axes[-1].set_xlabel('Quarter, 1960–2007')
axes[-1].set_xlim(dates.min(),dates.max())
fig.suptitle('The three historical series contain several policy and inflation regimes',fontsize=13)
fig.tight_layout()
save(fig,'data')

fig,axes=plt.subplots(1,2,figsize=(9,3.5))
for ax,key,title in zip(axes,['rate_own_lag1','inflation_response_h4'],['Rate equation’s own first lag','Inflation response four quarters later']):
    for chain,color in zip(range(1,5),colors):
        group=trace[trace.chain==chain].iloc[::10]
        ax.plot(group['draw'],group[key],color=color,lw=.65,alpha=.65,label=f'Chain {chain}')
    ax.set(title=title,xlabel='Retained iteration')
    ax.grid(alpha=.10)
axes[0].set_ylabel('Coefficient')
axes[1].set_ylabel('Percentage points')
axes[0].legend(ncol=2,fontsize=8,frameon=False,loc='upper right')
fig.suptitle('Four Gibbs chains explore overlapping ranges',fontsize=13)
fig.tight_layout()
save(fig,'chains')

fig,axes=plt.subplots(1,3,figsize=(10,3.7))
for ax,name in zip(axes,names):
    base=irf[(irf.identification=='Rate last')&(irf.variable==name)]
    alt=irf[(irf.identification=='Rate first')&(irf.variable==name)]
    ax.fill_between(base.horizon_quarters,base.lower95,base.upper95,color='#245b9e',alpha=.20)
    ax.plot(base.horizon_quarters,base['median'],color='#245b9e',lw=2,label='Rate last: median + 95% interval')
    ax.plot(alt.horizon_quarters,alt['median'],color='#b2673a',ls='--',lw=1.6,label='Rate first: median only')
    ax.axhline(0,color='#757d85',lw=.8)
    ax.set(title=name,xlabel='Quarters after shock',xticks=[0,4,8,12])
    ax.grid(alpha=.10)
axes[0].set_ylabel('Percentage-point response')
handles,labels=axes[0].get_legend_handles_labels()
fig.legend(handles,labels,ncol=2,frameon=False,loc='upper center',bbox_to_anchor=(.5,1.015),fontsize=9)
fig.tight_layout(rect=[0,0,1,.91])
save(fig,'responses')

by4={r['variable']:r for r in s['responses_h4']}
g=by4['Real GDP growth']
f=by4['CPI inflation']
r=by4['Federal funds rate']
alt_infl=float(irf[(irf.identification=='Rate first')&(irf.horizon_quarters==4)&(irf.variable=='CPI inflation')]['median'].iloc[0])
article=f'''---
title: "What Follows an Unexpected Quarter-Point Rate Rise?"
subtitle: "A Bayesian SVAR links slower growth to an inflation puzzle under explicit identification assumptions."
author: "Yixuan Wang"
date: "2026-12-08"
categories: [Bayesian Analysis, Macroeconomics, MCMC]
image: results/responses.svg
---

An interest-rate rise can reflect an economy already heating up. To ask what monetary tightening itself does, we need to distinguish the policy surprise from the developments that prompted it. After an unexpected **0.25-percentage-point rate increase**, how do U.S. growth and inflation evolve over the following three years?

## Start with three quarterly variables

I estimate a Bayesian structural vector autoregression using **192 quarters, 1960Q1–2007Q4**. FRED supplies real GDP, the seasonally adjusted Consumer Price Index, and the effective federal funds rate. Monthly CPI levels and rates are averaged within each quarter. Growth and inflation are **400 times the quarterly log change** in GDP and CPI. The interest rate stays in percent.

![Figure 1. GDP growth and CPI inflation are annualized quarterly changes. The funds rate is a quarterly average. These are the observed series used in estimation.](results/data.svg)

I use a fixed historical window ending in 2007. It spans different regimes, and the downloaded data include subsequent revisions. Each equation uses an intercept and **two lags of all three variables**, giving 21 regression coefficients. Lag length is fixed for this illustration.

## Identification gives the surprise its meaning

A reduced-form VAR predicts each variable from its history, but its residuals mix economic shocks. Many different shock combinations can generate the same residual covariance. Economic restrictions are needed to label one component a monetary-policy surprise.

My baseline orders **growth, inflation, then the rate**. A Cholesky decomposition implements the assumption that policy can respond within the quarter to growth and inflation, while those variables respond to the policy shock only from the next quarter onward. Their zero impact responses are imposed by this ordering. Each draw’s rate surprise is normalized to **+0.25 percentage points**. This is a one-time innovation with subsequent endogenous responses.

## Combine prior beliefs with the data

After standardizing variables, I use normal shrinkage priors centered at zero for lag coefficients, with tighter spread at longer lags, and an inverse-Wishart covariance prior. These choices regularize a small multivariate model. The likelihood evaluates how well a parameter set explains the observed quarterly movements. The posterior combines that likelihood with the prior.

A **Gibbs MCMC sampler** alternates between coefficient draws conditional on the covariance and covariance draws conditional on the coefficients. The conditional distributions are tractable here. Cycling through them explores the joint posterior without evaluating a high-dimensional parameter grid. Analytic posterior means provide an independent check on this conjugate implementation.

![Figure 2. Two representative traces from four chains. Every tenth retained draw is displayed; all retained draws enter diagnostics and economic summaries.](results/chains.svg)

I run **four chains**, discard **1,000 warm-up iterations per chain**, and retain **3,000 each**, totaling **12,000 draws**. Across 63 stochastic coefficients, covariance elements and impulse responses, the largest rank-normalized split R-hat is **{s['maximum_rank_split_rhat']:.3f}** and the smallest bulk effective sample size is **{s['minimum_bulk_ess']:,.0f}**. Tail ESS exceeds **{int(s['minimum_tail_ess']):,}**. These checks support numerical mixing. They cannot validate the economic restrictions.

## The response includes a price puzzle

![Figure 3. Blue lines are baseline posterior medians with pointwise 95% credible bands. Dashed orange lines show medians under rate-first identification. All shocks raise the rate by 0.25 percentage points on impact.](results/responses.svg)

At four quarters, the baseline median growth response is **{g['median']:.3f} percentage points**, with a 95% credible interval of **[{g['lower95']:.3f}, {g['upper95']:.3f}]**. This measures the annualized growth-rate response. The rate remains about **{r['median']:.3f} points** above its baseline.

Inflation rises by **{f['median']:.3f} points**, with interval **[{f['lower95']:.3f}, {f['upper95']:.3f}]**. This resembles the documented *price puzzle*. Dallas Fed research discusses how policy responses to inflationary information can complicate shock identification. Our three-variable model omits forecasts and other information policymakers may observe. That is a possible limitation, not a mechanism established by this exercise. [Dallas Fed study](https://www.dallasfed.org/~/media/documents/research/er/1994/er9404b.pdf)

Putting the rate first permits immediate growth and inflation responses while restricting policy’s contemporaneous reaction to them. The one-year median inflation response becomes **{alt_infl:.3f} points**. The same reduced-form posterior therefore produces a different structural interpretation.

The credible bands describe parameter uncertainty conditional on the chosen model, prior and identification. About **{s['unstable_draw_share']*100:.2f}%** of draws are dynamically unstable; all remain in these finite-horizon summaries. Good MCMC diagnostics leave the price puzzle unresolved. This model associates the identified tightening with slower growth, while its inflation response motivates checking richer information and alternative identification before drawing policy conclusions.

## Sources and replication

Data: BEA [real GDP, GDPC1](https://fred.stlouisfed.org/series/GDPC1), BLS [CPI, CPIAUCSL](https://fred.stlouisfed.org/series/CPIAUCSL), and Federal Reserve Board [funds rate, FEDFUNDS](https://fred.stlouisfed.org/series/FEDFUNDS), retrieved through FRED. Diagnostics follow [Stan’s posterior-analysis guidance](https://mc-stan.org/docs/reference-manual/analysis.html). [Code, frozen data, posterior draws, diagnostics and replication instructions](https://github.com/ywang818-max/website/tree/main/blog/posts/post11).
'''
(ROOT/'index.qmd').write_text(article)
prose=article.split('---',2)[2].split('## Sources and replication')[0]
prose=re.sub(r'!\[.*?\]\(.*?\)','',prose)
words=len(re.findall(r"\b[\w’–.-]+\b",prose))
print('Main prose words:',words)
assert 600<=words<=800
pandoc=shutil.which('pandoc') or '/Applications/RStudio.app/Contents/Resources/app/quarto/bin/tools/aarch64/pandoc'
body=subprocess.check_output([pandoc,str(ROOT/'index.qmd'),'-f','markdown','-t','html5'],text=True)
site=ROOT.parents[2]
dest=site/'docs/blog/posts/post11'
dest.mkdir(parents=True,exist_ok=True)
shell=(site/'docs/blog/posts/post10/index.html').read_text()
start=shell.index('<header id="title-block-header"')
end=shell.index('</main>',start)
title='What Follows an Unexpected Quarter-Point Rate Rise?'
subtitle='A Bayesian SVAR links slower growth to an inflation puzzle under explicit identification assumptions.'
header=f'<header id="title-block-header" class="quarto-title-block default"><div class="quarto-title"><h1 class="title">{title}</h1><p class="subtitle lead">{subtitle}</p><div class="quarto-categories"><div class="quarto-category">Bayesian Analysis</div><div class="quarto-category">Macroeconomics</div><div class="quarto-category">MCMC</div></div></div><div class="quarto-title-meta"><div><div class="quarto-title-meta-heading">Author</div><div class="quarto-title-meta-contents"><p>Yixuan Wang</p></div></div><div><div class="quarto-title-meta-heading">Published</div><div class="quarto-title-meta-contents"><p class="date">December 8, 2026</p></div></div></div></header>'
shell=shell[:start]+header+body+shell[end:]
shell=re.sub(r'<title>.*?</title>',f'<title>{title} – Yixuan Wang</title>',shell)
shell=shell.replace('2026-12-07','2026-12-08')
shell=re.sub(r'<meta name="description"[^>]*>','<meta name="description" content="A Gibbs-sampled Bayesian SVAR studies a quarter-point policy surprise and its identification limits.">',shell)
(dest/'index.html').write_text(shell)
(dest/'results').mkdir(exist_ok=True)
for path in OUT.glob('*.svg'):
    shutil.copy2(path,dest/'results'/path.name)
listing=site/'docs/blog/index.html'
page=listing.read_text()
if 'posts/post11/index.html' not in page:
    first=page.index('<div class="quarto-post image-right"')
    following=page.index('<div class="quarto-post image-right"',first+1)
    card=page[first:following]
    card=card.replace('post10','post11').replace('results/accuracy.svg','results/responses.svg')
    card=card.replace('Can Tomorrow’s Bike Demand Beat a Last-Week Guess?',title)
    card=card.replace('A year held out for testing favors a regularized linear model over a random forest.',subtitle)
    card=card.replace('A chronological bike-demand test compares ridge, random forest and last week’s count.','A Gibbs-sampled Bayesian SVAR studies a quarter-point policy surprise and its identification limits.')
    card=card.replace('Dec 7, 2026','Dec 8, 2026')
    page=page[:first]+card+page[first:]
indices=iter(range(100))
page=re.sub(r'data-index="\d+"',lambda _:f'data-index="{next(indices)}"',page)
position=page.index('posts/post11/index.html')
begin=page.rfind('<div class="quarto-post image-right"',0,position)
end=page.index('>',begin)
tag=page[begin:end]
encoded=base64.b64encode(b'Bayesian%20Analysis%2CMacroeconomics%2CMCMC').decode()
tag=re.sub(r'data-categories="[^"]*"',f'data-categories="{encoded}"',tag)
epoch=int(datetime.datetime(2026,12,8,tzinfo=datetime.timezone(datetime.timedelta(hours=-5))).timestamp()*1000)
tag=re.sub(r'data-listing-date-sort="[^"]*"',f'data-listing-date-sort="{epoch}"',tag)
tag=re.sub(r'data-listing-word-count-sort="[^"]*"',f'data-listing-word-count-sort="{words}"',tag)
page=page[:begin]+tag+page[end:]
listing.write_text(page)
listfile=site/'docs/listings.json'
listings=json.loads(listfile.read_text())
item='/blog/posts/post11/index.html'
if item not in listings[0]['items']:
    listings[0]['items'].insert(0,item)
listfile.write_text(json.dumps(listings,indent=2)+'\n')
searchfile=site/'docs/search.json'
search=json.loads(searchfile.read_text())
search=[row for row in search if not row.get('href','').startswith('blog/posts/post11/')]
search.append({'href':'blog/posts/post11/index.html','title':title,'section':'','text':re.sub('<[^>]+>',' ',body)})
searchfile.write_text(json.dumps(search,ensure_ascii=False,indent=2))
