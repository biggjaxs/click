import json,glob,re
from screen_test import T,BOX,point,hit
for f in sorted(glob.glob("screen_results/*.json")):
    d=json.load(open(f)); print("\n##",d["model"],d["way"])
    for i,(r,(p,q,t)) in enumerate(zip(d["rows"],T),1):
        if not isinstance(t,str):
            if not r["ok"]: print(i,"READ WRONG",q,"->",r["a"])
            continue
        b=BOX[p][t]; pts=[(float(x)*1.28,float(y)*.8) for x,y in re.findall(r'"x":\s*(\d+)[^"]*"y":\s*(\d+)',r["a"])]
        allin=[b[0]-4<=x<=b[2]+4 and b[1]-4<=y<=b[3]+4 for x,y in pts]
        pt=point(r["a"])
        if not r["ok"] or len(pts)!=1 or len(r["a"])>60:
            near=[k for k,v in BOX[p].items() if pt and v[0]-4<=pt[0]*1.28<=v[2]+4 and v[1]-4<=pt[1]*.8<=v[3]+4]
            print(i,"OK" if r["ok"] else "MISS",q,"| box",[round(v) for v in b],"| px",pt and (round(pt[0]*1.28),round(pt[1]*.8)),"| landed on",near,"| points ok",allin,"|",repr(r["a"][:700]))
