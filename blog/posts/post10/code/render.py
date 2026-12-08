"""Generate numerical prose, publication figures and the existing Pages article."""
from pathlib import Path
import base64,datetime,html,json,os,re,shutil,subprocess
os.environ.setdefault('MPLCONFIGDIR','/private/tmp/blog10-mpl')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'
s=json.loads((OUT/'summary.json').read_text())
metrics=pd.read_csv(OUT/'test_metrics.csv')
pred=pd.read_csv(OUT/'test_predictions.csv',parse_dates=['date'])
imp=pd.read_csv(OUT/'permutation_importance.csv').sort_values('mean')
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','svg.hashsalt':'blog10','figure.facecolor':'white','axes.labelcolor':'#25384b','text.color':'#25384b'})
colors={'Last week':'#78838d','Ridge':'#245b9e','Random forest':'#c76943'}

def save(fig,name):
    fig.savefig(OUT/(name+'.svg'),bbox_inches='tight',metadata={'Date':None})
    fig.savefig('/private/tmp/blog10-'+name+'.png',bbox_inches='tight',dpi=140)
    plt.close(fig)

fig,axes=plt.subplots(1,2,figsize=(9,3.7))
for ax,key,title in zip(axes,['mae','rmse'],['Average absolute error','Root mean squared error']):
    ax.barh(range(len(metrics)),metrics[key],color=[colors[x] for x in metrics.model])
    ax.set_yticks(range(len(metrics)),metrics.model)
    ax.invert_yaxis()
    ax.set(xlim=(0,2600),xlabel='Rentals per day',title=title)
    ax.grid(axis='x',alpha=.15)
    for i,value in enumerate(metrics[key]):
        ax.text(value+35,i,f'{value:,.0f}',va='center')
fig.suptitle('Ridge had the lowest average error across the 2012 test year',fontsize=13)
fig.tight_layout()
save(fig,'accuracy')

fig,axes=plt.subplots(1,2,figsize=(9,4.5),sharex=True,sharey=True)
for ax,name in zip(axes,['Ridge','Random forest']):
    ax.scatter(pred.actual,pred[name],s=16,alpha=.50,color=colors[name],edgecolor='none')
    ax.plot([0,9500],[0,9500],color='#6c747b',ls='--',lw=1,label='Perfect forecast')
    ax.set(title=name,xlabel='Actual daily rentals',xlim=(0,9500),ylim=(0,9500))
    ax.grid(alpha=.12)
axes[0].set_ylabel('Predicted daily rentals')
worst=s['worst_day']
axes[0].scatter([worst['actual']],[worst['prediction']],s=85,facecolor='none',edgecolor='#a3462e',lw=1.5)
axes[0].annotate('Oct 29\n22 rentals',xy=(worst['actual'],worst['prediction']),xytext=(1400,7600),arrowprops={'arrowstyle':'->','color':'#a3462e'},fontsize=10)
axes[1].legend(frameon=False,loc='upper left',fontsize=9)
fig.suptitle('The forest underestimated busy days; ridge missed an abrupt collapse',fontsize=13)
fig.tight_layout()
save(fig,'forecast_errors')

fig,ax=plt.subplots(figsize=(9,3.6))
ax.barh(imp.feature_group,imp['mean'],color='#245b9e')
ax.errorbar(imp['mean'],np.arange(len(imp)),xerr=imp['std'],fmt='none',ecolor='#273744',capsize=3)
for i,value in enumerate(imp['mean']):
    ax.text(max(value,0)+52,i,f'{value:,.0f}',va='center')
ax.axvline(0,color='#78838d',lw=.8)
ax.set(xlim=(-20,850),xlabel='Increase in mean absolute error (daily rentals)',title='Ridge depended most on recent demand and annual season')
ax.grid(axis='x',alpha=.13)
fig.tight_layout()
save(fig,'importance')

m={r['model']:r for r in s['metrics']}
gain=(1-m['Ridge']['mae']/m['Last week']['mae'])*100
low,high=-s['paired_block_ci95'][1],-s['paired_block_ci95'][0]
article=f'''---
title: "Can Tomorrow’s Bike Demand Beat a Last-Week Guess?"
subtitle: "A year held out for testing favors a regularized linear model over a random forest."
author: "Yixuan Wang"
date: "2026-12-07"
categories: [Machine Learning, Forecasting, Transportation]
image: results/accuracy.svg
---

A bike-share operator needs an estimate of tomorrow’s rentals before the day begins. A reasonable starting point is the number rented on the same weekday last week. Can machine learning improve that guess enough to help plan system-wide staffing and availability?

I test that question using **731 daily Capital Bikeshare records from Washington, D.C., during 2011–2012**, distributed by UCI. The outcome is total daily rentals. A rental count measures trips, so the forecast informs overall demand planning. Station-by-station bicycle placement would require location-level data.

## Keep tomorrow out of the inputs

The prediction is made after the preceding day closes. Inputs include yesterday’s and last week’s rental counts, trailing seven- and 28-day averages, yesterday’s temperature, humidity and wind, plus tomorrow’s known calendar. An annual seasonal cycle and elapsed-time variable allow broader patterns.

Current-day casual and registered rental counts add up to the target and would reveal the answer. I exclude them and use only lagged weather observations. This makes sudden weather changes harder to anticipate, but preserves the information available when the forecast is made. After the 28-day warm-up, **337 days in 2011** remain for training. **All 366 days of 2012** form the final test.

Within 2011, three expanding-window validation splits each predict the following 60 days. Scaling is fitted separately inside each training fold. I compare **ridge regression**, which shrinks linear coefficients, and a **random forest**, which averages decision trees. Four penalty strengths are tested for ridge, and four depth/leaf-size combinations for the forest. The simple benchmark repeats last week’s count.

Validation selects ridge with penalty **10** and a 300-tree forest with unrestricted depth and at least **10 observations per leaf**. Ridge also wins the model choice before the 2012 test. Both algorithms are then fitted on all available 2011 training days and kept fixed. During testing, observed counts become available for the following day’s inputs, matching daily one-step forecasting.

## The simpler model predicted better

![Figure 1. Both measures cover the same 366 test days. Lower is better. RMSE gives larger misses more weight.](results/accuracy.svg)

Ridge’s average absolute error is **{m['Ridge']['mae']:,.0f} rentals per day**, compared with **{m['Last week']['mae']:,.0f}** for last week’s count and **{m['Random forest']['mae']:,.0f}** for the forest. That is a **{gain:.1f}% reduction** against the benchmark. Ridge also has the lowest root mean squared error, **{m['Ridge']['rmse']:,.0f} rentals**.

A paired seven-day block bootstrap puts ridge’s average improvement over the benchmark at roughly **{low:,.0f}–{high:,.0f} rentals per day** in this test year. Resampling consecutive blocks allows nearby forecast errors to move together. This approximate interval describes uncertainty within the historical comparison.

![Figure 2. Each point is one test day. The dashed diagonal marks an exact forecast. The highlighted date is ridge’s largest absolute miss across the full year.](results/forecast_errors.svg)

The forest underpredicts busy days. Its average signed error is **{m['Random forest']['mean_error']:,.0f} rentals**, while daily demand rises from about **{s['annual_mean_count']['2011']:,.0f} in 2011 to {s['annual_mean_count']['2012']:,.0f} in 2012**. Trees average outcomes in their training leaves, which limits extrapolation into a busier period.

Ridge also has substantial failures. On **October 29, 2012**, it predicts about **{worst['prediction']:,.0f} rentals** when the observed count is **{worst['actual']:,.0f}**. Recent demand alone gives little warning of that abrupt collapse. An average error improvement leaves room for severe daily planning mistakes.

## What did ridge learn?

![Figure 3. Each feature group is shuffled jointly across test days 30 times. Bars show the mean increase in ridge’s absolute error. Whiskers show one standard deviation across shuffles, rather than confidence intervals.](results/importance.svg)

Shuffling the four recent-demand inputs together increases error by about **{s['top_importance']['mean']:,.0f} rentals per day**. Annual season is the next-largest source of predictive information. Yesterday’s weather and calendar day type add much less under this diagnostic.

These are measures of model reliance. Correlated inputs can substitute for each other, and shuffling can produce unusual combinations. The results describe prediction associations rather than the causal effects of changing demand or weather.

I would choose **ridge** for a monitored day-ahead trial because training-period validation selected it and the untouched test supports that choice. It improves on a credible benchmark with transparent inputs. Operational use would still need checks on extreme-day errors, recent data, and forecast-weather or event information. A system-wide demand forecast is a planning input whose value ultimately depends on the decisions it improves.

## Sources and replication

Data and documentation are available from [UCI Bike Sharing](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset), DOI [10.24432/C5W894](https://doi.org/10.24432/C5W894). Dataset publication: Hadi Fanaee-T and João Gama, [“Event labeling combining ensemble detectors and background knowledge”](https://doi.org/10.1007/s13748-013-0040-3). Methods follow [time-ordered validation](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) and [permutation importance](https://scikit-learn.org/stable/modules/permutation_importance.html). [Code, frozen data, full tuning results, and replication instructions](https://github.com/ywang818-max/website/tree/main/blog/posts/post10).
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
dest=site/'docs/blog/posts/post10'
dest.mkdir(parents=True,exist_ok=True)
shell=(site/'docs/blog/posts/post9/index.html').read_text()
start=shell.index('<header id="title-block-header"')
end=shell.index('</main>',start)
title='Can Tomorrow’s Bike Demand Beat a Last-Week Guess?'
subtitle='A year held out for testing favors a regularized linear model over a random forest.'
header=f'<header id="title-block-header" class="quarto-title-block default"><div class="quarto-title"><h1 class="title">{title}</h1><p class="subtitle lead">{subtitle}</p><div class="quarto-categories"><div class="quarto-category">Machine Learning</div><div class="quarto-category">Forecasting</div><div class="quarto-category">Transportation</div></div></div><div class="quarto-title-meta"><div><div class="quarto-title-meta-heading">Author</div><div class="quarto-title-meta-contents"><p>Yixuan Wang</p></div></div><div><div class="quarto-title-meta-heading">Published</div><div class="quarto-title-meta-contents"><p class="date">December 7, 2026</p></div></div></div></header>'
shell=shell[:start]+header+body+shell[end:]
shell=re.sub(r'<title>.*?</title>',f'<title>{title} – Yixuan Wang</title>',shell)
shell=shell.replace('2026-11-09','2026-12-07')
shell=re.sub(r'<meta name="description"[^>]*>','<meta name="description" content="A chronological bike-demand test compares ridge, random forest and last week’s count.">',shell)
(dest/'index.html').write_text(shell)
(dest/'results').mkdir(exist_ok=True)
for path in OUT.glob('*.svg'):
    shutil.copy2(path,dest/'results'/path.name)

listing=site/'docs/blog/index.html'
page=listing.read_text()
if 'posts/post10/index.html' not in page:
    first=page.index('<div class="quarto-post image-right"')
    next_card=page.index('<div class="quarto-post image-right"',first+1)
    card=page[first:next_card]
    card=card.replace('post9','post10').replace('results/investment.svg','results/accuracy.svg')
    card=card.replace('Can a Simpler Stock Model Beat Its Classroom Version?',title)
    card=card.replace('Better forecasts and better investments are different tests.',subtitle)
    card=card.replace('A classroom stock game leads to a held-out test of simpler gradient boosting.','A chronological bike-demand test compares ridge, random forest and last week’s count.')
    card=card.replace('Nov 9, 2026','Dec 7, 2026')
    page=page[:first]+card+page[first:]
indices=iter(range(100))
page=re.sub(r'data-index="\d+"',lambda _:f'data-index="{next(indices)}"',page)
position=page.index('posts/post10/index.html')
begin=page.rfind('<div class="quarto-post image-right"',0,position)
end=page.index('>',begin)
tag=page[begin:end]
encoded=base64.b64encode(b'Machine%20Learning%2CForecasting%2CTransportation').decode()
tag=re.sub(r'data-categories="[^"]*"',f'data-categories="{encoded}"',tag)
epoch=int(datetime.datetime(2026,12,7,tzinfo=datetime.timezone(datetime.timedelta(hours=-5))).timestamp()*1000)
tag=re.sub(r'data-listing-date-sort="[^"]*"',f'data-listing-date-sort="{epoch}"',tag)
tag=re.sub(r'data-listing-word-count-sort="[^"]*"',f'data-listing-word-count-sort="{words}"',tag)
page=page[:begin]+tag+page[end:]
listing.write_text(page)
listfile=site/'docs/listings.json'
listings=json.loads(listfile.read_text())
item='/blog/posts/post10/index.html'
if item not in listings[0]['items']:
    listings[0]['items'].insert(0,item)
listfile.write_text(json.dumps(listings,indent=2)+'\n')
searchfile=site/'docs/search.json'
search=json.loads(searchfile.read_text())
search=[row for row in search if not row.get('href','').startswith('blog/posts/post10/')]
search.append({'href':'blog/posts/post10/index.html','title':title,'section':'','text':re.sub('<[^>]+>',' ',body)})
searchfile.write_text(json.dumps(search,ensure_ascii=False,indent=2))
