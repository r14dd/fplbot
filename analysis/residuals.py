import sys,math,collections; sys.path.insert(0,__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import backtest as B
from fplbot.model import Model
bs,fx,hist=B.load()
teams={t["id"]:t["short_name"] for t in bs["teams"]}
rows=[]
for g in range(4,15):
    m=Model(B.snapshot(bs,hist,g),fx); m.project([g]); tf=m.team_fixtures(g)
    for p in m.players:
        if p.minutes<=0: continue
        now=[r for r in hist[p.id] if r["round"]==g]
        f=tf.get(p.team,[])
        if len(f)!=1: continue
        past=[r for r in hist[p.id] if r["round"]<g]
        rows.append(dict(g=g,id=p.id,pos=p.pos,team=teams[p.team],home=f[0][1],fdr=f[0][2],price=p.price,
          x=p.xpts_by_gw[g],a=sum(r["total_points"] for r in now),played=any(r["minutes"]>0 for r in now),
          pp90=p.pp90, nin=p.minutes/90))
def line(name,rs):
    if len(rs)<30: return
    b=sum(r["x"]-r["a"] for r in rs)/len(rs); rm=math.sqrt(sum((r["x"]-r["a"])**2 for r in rs)/len(rs))
    print(f"  {name:<14}{len(rs):>5}  bias {b:+.2f}  rmse {rm:.2f}")
print("HOME/AWAY"); [line(k,[r for r in rows if r["home"]==k]) for k in (True,False)]
print("FDR"); [line(k,[r for r in rows if r["fdr"]==k]) for k in range(1,6)]
print("POS x HOME"); [line(f"{p}/{h}",[r for r in rows if r["pos"]==p and r["home"]==h]) for p in (1,2,3,4) for h in (True,False)]
print("CALIBRATION by predicted xP (all)"); 
for lo,hi in [(0,1),(1,2),(2,3),(3,4),(4,5),(5,6),(6,99)]: line(f"{lo}-{hi}",[r for r in rows if lo<=r["x"]<hi])
print("CALIBRATION top, by position")
for p in (1,2,3,4): line(f"pos{p} x>=4.5",[r for r in rows if r["pos"]==p and r["x"]>=4.5])
print("TEAM bias (n>=30)"); 
T=collections.defaultdict(list); [T[r["team"]].append(r) for r in rows]
res=sorted(((sum(r["x"]-r["a"] for r in v)/len(v),k,len(v)) for k,v in T.items()))
print("  most under-predicted:",[(k,round(b,2)) for b,k,n in res[:5]]); print("  most over-predicted:",[(k,round(b,2)) for b,k,n in res[-5:]])
print("DATA DEPTH (nineties so far)"); [line(f"{lo}-{hi}",[r for r in rows if lo<=r["nin"]<hi]) for lo,hi in [(0,3),(3,6),(6,10),(10,15),(15,30)]]
print("PLAYER-LEVEL persistence: corr of mean resid (even GWs) vs (odd GWs), players with >=6 played rows")
P=collections.defaultdict(lambda:[[],[]]); 
for r in rows:
    if r["played"]: P[r["id"]][r["g"]%2].append(r["a"]-r["x"])
xs=[(sum(v[0])/len(v[0]),sum(v[1])/len(v[1])) for v in P.values() if len(v[0])>=3 and len(v[1])>=3]
mx=sum(a for a,b in xs)/len(xs); my=sum(b for a,b in xs)/len(xs)
c=sum((a-mx)*(b-my) for a,b in xs)/math.sqrt(sum((a-mx)**2 for a,b in xs)*sum((b-my)**2 for a,b in xs))
print(f"  n={len(xs)} corr={c:.2f}")
print("\nPLAYED-ONLY calibration (removes absentee artefact, but conditions on playing)")
pl=[r for r in rows if r["played"]]
for lo,hi in [(0,2),(2,3),(3,4),(4,5),(5,99)]: line(f"{lo}-{hi}",[r for r in pl if lo<=r["x"]<hi])
print("\nLINEAR RECALIBRATION a+b*x, fit GW4-8 -> hold GW9-14 (all-pop, per position)")
def fit(rs):
    n=len(rs); mx=sum(r["x"] for r in rs)/n; ma=sum(r["a"] for r in rs)/n
    b=sum((r["x"]-mx)*(r["a"]-ma) for r in rs)/sum((r["x"]-mx)**2 for r in rs); return ma-b*mx,b
def rm(rs,f): return math.sqrt(sum((f(r)-r["a"])**2 for r in rs)/len(rs))
F=[r for r in rows if r["g"]<=8]; H=[r for r in rows if r["g"]>=9]
print(f"  hold rmse raw {rm(H,lambda r:r['x']):.3f}")
a,b=fit(F); print(f"  global a={a:.2f} b={b:.2f} hold {rm(H,lambda r:a+b*r['x']):.3f}")
cal={p:fit([r for r in F if r['pos']==p]) for p in (1,2,3,4)}
print("  per-pos",{p:(round(a,2),round(b,2)) for p,(a,b) in cal.items()}, f"hold {rm(H,lambda r:cal[r['pos']][0]+cal[r['pos']][1]*r['x']):.3f}")
print("\nTOP PLAYERS by total actual points GW4-14: mean predicted vs mean actual per GW played")
S=collections.defaultdict(list); [S[r["id"]].append(r) for r in rows]
nm={e["id"]:e["web_name"] for e in bs["elements"]}
for pid,v in sorted(S.items(),key=lambda kv:-sum(r["a"] for r in kv[1]))[:12]:
    print(f"  {nm[pid]:<12}{len(v):>3} GWs  pred {sum(r['x'] for r in v)/len(v):.2f}  actual {sum(r['a'] for r in v)/len(v):.2f}")
