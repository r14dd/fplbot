import sys,math; sys.path.insert(0,__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import backtest as B
from fplbot.model import Model
bs,fx,hist=B.load()
def rmse(rs,k): return math.sqrt(sum((r[k]-r["actual"])**2 for r in rs)/len(rs))
rows=[]
for g in range(4,15):
    m=Model(B.snapshot(bs,hist,g),fx); m.project([g])
    nf=m.team_fixtures(g)
    for p in m.players:
        if p.minutes<=0 or p.exp_mins<=0: continue
        past=[r for r in hist[p.id] if r["round"]<g]; now=[r for r in hist[p.id] if r["round"]==g]
        # recent minutes while available: last 3 team games' minutes
        l3=[r["minutes"] for r in past[-3:]]
        rec=sum(l3)/len(l3) if l3 else p.exp_mins
        am=sum(r["minutes"] for r in now)
        x=p.xpts_by_gw[g]; nfx=max(1,len(nf.get(p.team,[])))
        rows.append(dict(g=g,pos=p.pos,actual=sum(r["total_points"] for r in now),
          model=x, oracle=x*am/(p.exp_mins*nfx) if nfx else x,
          recent=x*rec/p.exp_mins, blend=x*(0.5*rec+0.5*p.exp_mins)/p.exp_mins,
          em=p.exp_mins, am=am, played=am>0))
pl=[r for r in rows if r["played"]]
for name,pop in(("all",rows),("played",pl)):
    print(name,len(pop),{k:round(rmse(pop,k),3) for k in("model","oracle","recent","blend")})
import collections
bk=collections.defaultdict(list)
for r in pl: bk[min(int(r["em"]//15),5)].append(r)
for k in sorted(bk): rs=bk[k]; print("exp_mins",k*15,"-",k*15+14,len(rs),"mean exp",round(sum(r["em"] for r in rs)/len(rs),1),"mean act",round(sum(r["am"] for r in rs)/len(rs),1))
print("--- unconditional calibration (all rows)")
bk=collections.defaultdict(list)
for r in rows: bk[min(int(r["em"]//15),5)].append(r)
for k in sorted(bk):
    rs=bk[k]; print(k*15,len(rs),"exp",round(sum(r["em"] for r in rs)/len(rs),1),"act",round(sum(r["am"] for r in rs)/len(rs),1),"zero-min share",round(sum(not r["played"] for r in rs)/len(rs),2),"bias",round(sum(r["model"]-r["actual"] for r in rs)/len(rs),2))
