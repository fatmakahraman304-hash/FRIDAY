"""Step 1: the head, its eyes and the speaking and blinking shapes, subdivided. Writes x.npz.

Run in a work folder holding the MakeHuman files named in README.md."""
import numpy as np
V=[];G={};g=None
for l in open('base.obj'):
    if l.startswith('v '): V.append([float(x) for x in l.split()[1:4]])
    elif l.startswith('g '): g=l.split()[1]; G.setdefault(g,[])
    elif l.startswith('f '): G[g].append([int(x.split('/')[0])-1 for x in l.split()[1:]])
V=np.array(V)
def tgt(f,w):
    for l in open(f):
        p=l.split()
        if len(p)==4 and p[0].isdigit(): V[int(p[0])]+=w*np.array([float(x) for x in p[1:]])
tgt('caucasian-female-young.target',.6);tgt('asian-female-young.target',.25);tgt('african-female-young.target',.15)
print([k for k in G if 'helper' in k])
e_=np.array([v for k in G if k in('helper-l-eye','helper-r-eye') for f in G[k] for v in f]);ey=V[e_][:,1].mean()
for sg in(1,-1): # corner lift
    d=((V[:,0]-sg*.21)/.09)**2+((V[:,1]-(ey-.62))/.07)**2;w=np.exp(-d)*(V[:,2]>.6);V[:,1]+=.034*w;V[:,0]+=sg*.012*w
body=np.array([f if len(f)==4 else f+[f[-1]] for f in G['body']])
print('y range',V[body].min((0,1)),V[body].max((0,1)))
top=V[body][...,1].max()
keep=lambda F,y:F[V[F][...,1].mean(1)>y]
head=keep(body,top-3.6)
eyes=np.array([f if len(f)==4 else f+[f[-1]] for k in G if k in('helper-l-eye','helper-r-eye') for f in G[k]])
def cc(V,F):
    nV=len(V);nF=len(F)
    fp=V[F].mean(1)
    E=np.stack([F,np.roll(F,-1,1)],-1).reshape(-1,2);Es=np.sort(E,1)
    U,inv,cnt=np.unique(Es,axis=0,return_inverse=True,return_counts=True);inv=inv.ravel()
    fi=np.repeat(np.arange(nF),4)
    s=np.zeros((len(U),3));np.add.at(s,inv,fp[fi])
    mid=V[U].mean(1);b=cnt!=2
    ep=np.where(b[:,None],mid,(V[U].sum(1)+s)/4)
    n=np.zeros(nV);Q=np.zeros((nV,3));np.add.at(Q,F.ravel(),fp[fi]);np.add.at(n,F.ravel(),1)
    R=np.zeros((nV,3));m=np.zeros(nV)
    for c in(0,1):np.add.at(R,U[:,c],mid);np.add.at(m,U[:,c],1)
    n1=np.maximum(n,1)[:,None];m1=np.maximum(m,1)[:,None]
    P=(Q/n1+2*R/m1+(n1-3)*V)/n1
    bv=np.zeros(nV,bool);bv[U[b].ravel()]=1
    B=np.zeros((nV,3));bm=np.zeros(nV)
    for c in(0,1):np.add.at(B,U[b][:,c],mid[b]);np.add.at(bm,U[b][:,c],1)
    P[bv]=B[bv]/bm[bv][:,None]*.5+V[bv]*.5
    P[n==0]=V[n==0]
    ei=inv.reshape(-1,4)+nV+nF; f0=np.arange(nF)+nV
    NF=np.stack([np.stack([F[:,i],ei[:,i],f0,ei[:,i-1]],1) for i in range(4)],1).reshape(-1,4)
    return np.concatenate([P,fp,ep]),NF
def compact(V,F):
    u,i=np.unique(F,return_inverse=True);return V[u],i.reshape(-1,4)

V0=V.copy()
quad=lambda k:np.array([f if len(f)==4 else f+[f[-1]] for f in G[k]])
teeth=quad('helper-upper-teeth');teeth_l=quad('helper-lower-teeth');tongue=quad('helper-tongue')
def delta(n):
    D=np.zeros_like(V0)
    for l in open(f'e_{n}.target'):
        p=l.split()
        if len(p)==4 and p[0].isdigit():D[int(p[0])]=[float(x) for x in p[1:]]
    return D
names=['mouth-open','mouth-part-later','mouth-pursing','mouth-protusion','mouth-retraction','mouth-corner-puller','mouth-parling','eye-left-closure','eye-right-closure']
D={n:delta(n) for n in names}
parts=[(head,3),(eyes,3),(teeth,2),(teeth_l,2),(tongue,2)]
def sub(Vx):
    VV=[];TT=[];GG=[];off=0
    for gi,(F,k) in enumerate(parts):
        u,ii=np.unique(F,return_inverse=True);v=Vx[u];f=ii.reshape(-1,4)
        for _ in range(k):v,f=cc(v,f)
        t=np.concatenate([f[:,[0,1,2]],f[:,[0,2,3]]]);VV.append(v);TT.append(t+off);GG.append(np.full(len(t),gi+1));off+=len(v)
    return np.concatenate(VV),np.concatenate(TT),np.concatenate(GG)
R,T,GG=sub(V0)
out={'V':R,'T':T,'G':GG}
for n in names: out['d_'+n]=(sub(V0+D[n])[0]-R).astype('f4');print(n,np.abs(D[n]).max())
np.savez('x.npz',**out);print(R.shape)
