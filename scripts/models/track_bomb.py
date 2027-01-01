"""Volgt een lagedrukkern terug in de tijd door de archiefruns en toetst de bomgrens.

Per tijdstap de kortste termijn (laatste run op of voor dat uur). Bomgrens: 24 hPa/24 u op 60 graden,
geschaald met sin(breedte)/sin(60). Startpunt en eindtijd staan onderaan en in go() (storm Eric).
Gebruik: python track_bomb.py ecmwf_ifs025|ncep_gfs025|ukmo_global_deterministic_10km|cmc_gem_gdps_15km 3
"""
import re,sys,tempfile,urllib.request,numpy as np,omfiles
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
from scipy.ndimage import gaussian_filter,minimum_filter
B="https://openmeteo.s3.amazonaws.com/data_spatial/"
def fld(m,run,t):
    try:
        with tempfile.NamedTemporaryFile(suffix=".om") as q:
            urllib.request.urlretrieve(f"{B}{m}/{run:%Y/%m/%d/%H}00Z/{t:%Y-%m-%dT%H}00.om",q.name); r=omfiles.OmFileReader.from_path(q.name)
            a0,o0,a1,o1=map(float,re.search(r"BBOX\[([^\]]*)\]",r.get_child_by_name("crs_wkt").read_scalar()).group(1).split(",")); a=r.get_child_by_name("pressure_msl")[:]
        a=a/100 if np.nanmax(a)>2000 else a; la=np.linspace(a0,a1,a.shape[0]); lo=np.linspace(o0,o1,a.shape[1]); i=(la>33)&(la<62); j=(lo>-65)&(lo<15); return la[i],lo[j],a[np.ix_(i,j)]
    except Exception as e: return None
def go(m,step,end,nfc):
    T=[end-timedelta(hours=step*k) for k in range(int(48/step)+1)]
    def best(t):   # kortste termijn: laatste run op of voor t
        run=t-timedelta(hours=t.hour%6)
        if m=="ecmwf_ifs025" and run>datetime(2027,1,1,0): run=datetime(2027,1,1,0)
        for k in range(3):
            f=fld(m,run-timedelta(hours=6*k),t)
            if f is not None and np.isfinite(f[2]).all(): return t,run-timedelta(hours=6*k),f
        return t,None,None
    R=list(ThreadPoolExecutor(6).map(best,T)); p=(51.3,1.0); out=[]
    for t,run,f in R:
        if f is None: print("geen veld",t); continue
        la,lo,a=f; g=gaussian_filter(a,1); mn=(minimum_filter(g,9)==g); mn[[0,-1]]=mn[:,[0,-1]]=False; c=[(la[y],lo[x],a[max(0,y-2):y+3,max(0,x-2):x+3].min()) for y,x in zip(*np.where(mn))]
        d=[np.hypot(q[0]-p[0],(q[1]-p[1])*np.cos(np.radians(p[0]))) for q in c]; c=[q for _,q in sorted(zip(d,c))]; d.sort()
        lim=1.05*step+1.6
        if not c or d[0]>lim: print("  kern niet meer te volgen op",t,"dichtste:",c[0] if c else None,"afstand %.1f graden"%(d[0] if d else 99)); break
        p=c[0][:2]; out.append((t,c[0][2],*p,run))
    out=out[::-1]; print("\n"+m)
    for t,v,y,x,r in out: print("  %s UTC  %.1f hPa  %.1fN %.1fE  (run %s)"%(t.strftime("%d/%m %H"),v,y,x,r.strftime("%d %HZ")))
    D={t:(v,y) for t,v,y,x,r in out}; z=[]
    for t in D:
        u=t+timedelta(hours=24)
        if u in D: dp=D[t][0]-D[u][0]; lat=(D[t][1]+D[u][1])/2; need=24*np.sin(np.radians(lat))/np.sin(np.radians(60)); z.append((dp/need,dp,need,t,u,lat))
    for q in sorted(z,reverse=True)[:3]: print("  24u %s -> %s: daling %.1f, nodig %.1f (gem. %.0fN) = %.2f bergeron"%(q[3].strftime("%d/%m %H"),q[4].strftime("%d/%m %H"),q[1],q[2],q[5],q[0]))
    for h in (6,12):
        w=[(D[t][0]-D[t+timedelta(hours=h)][0],t) for t in D if t+timedelta(hours=h) in D]
        if w: a=max(w); print("  snelste %du: %.1f hPa vanaf %s"%(h,a[0],a[1].strftime("%d/%m %H")))
go(sys.argv[1],int(sys.argv[2]),datetime(2027,1,1,15),0)
