import json,sys,re
from tools.jib.zh_cli import zh_json
FORB=["SEALED","b2/run","/run/","sealed/","blinded_all","objective_scores","agents_r","graders_r","tokens_r","Get_GetNote","WebFetch","WebSearch","firecrawl","b2/cards","kbsearch"]
p,own=sys.argv[1],sys.argv[2]
bad=[];n=0
for line in open(p):
  try:e=json.loads(line)
  except:continue
  c=(e.get("message") or {}).get("content")
  if isinstance(c,list):
    for x in c:
      if x.get("type")=="tool_use":
        n+=1;s=json.dumps(x.get("input",{}),ensure_ascii=False)
        for f in FORB:
          if f in s: bad.append((f,s[:150]))
        for m in re.findall(r"packet_(\d)",s):
          if m!=own: bad.append(("other packet "+m,s[:150]))
print(zh_json({"tool_calls":n,"violations":bad[:10],"n":len(bad)},ensure_ascii=False))
