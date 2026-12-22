"""Write site/src/film.json: where the camera is on every frame."""
import sys,json,re,math
src=open('scene.py').read()
ns={'math':math}
exec(re.search(r'N_FRAMES = .*',src).group(0),ns); exec(re.search(r'KEYS = \[.*?\]\n',src,re.S).group(0),ns); exec(re.search(r'def pchip.*?(?=\n\ndef )',src,re.S).group(0),ns)
N,K,p=ns['N_FRAMES'],ns['KEYS'],ns['pchip']; xs=[k[0] for k in K]
out={'frames':N,'chapters':[round(k[0]*(N-1)) for k in K],
 'dist':[round(math.exp(p(i/(N-1),xs,[math.log(k[1]) for k in K])),4) for i in range(N)],
 'height':[round(p(i/(N-1),xs,[k[2] for k in K]),4) for i in range(N)],
 'horizon':[round(0.5-p(i/(N-1),xs,[k[3] for k in K]),4) for i in range(N)]}
json.dump(out,open('../../site/src/film.json','w'))
print(out['chapters'],out['dist'][::24],out['horizon'][::24])
