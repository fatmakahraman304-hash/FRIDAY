"""Step 2: the head seen from the front, one file of surfaces per expression: at rest, nine mouths, three lids. See README.md."""
import ctypes,json,sys
import numpy as np
L=HL=ctypes.CDLL('./raster.so')
def buf(V,N,T,G,W,H,scale,cx,cy,yaw,pitch,center):
    ry=np.array([[np.cos(yaw),0,np.sin(yaw)],[0,1,0],[-np.sin(yaw),0,np.cos(yaw)]]);rx=np.array([[1,0,0],[0,np.cos(pitch),-np.sin(pitch)],[0,np.sin(pitch),np.cos(pitch)]])
    R=rx@ry;p=(V-center)@R.T;n=N@R.T
    k=1/(1-p[:,2]*.045)
    P=np.stack([cx+p[:,0]*scale*k,cy-p[:,1]*scale*k,p[:,2]],1).astype('f4')
    A=np.concatenate([n,V-center],1).astype('f4')
    Z=np.full((H,W),-1e9,'f4');O=np.zeros((H,W,6),'f4');M=np.zeros((H,W),'i4')
    q=lambda a:a.ctypes.data_as(ctypes.c_void_p)
    T=np.ascontiguousarray(T,'i4');G=np.ascontiguousarray(G,'i4')
    L.rast(W,H,len(T),q(P),q(A),q(T),q(G),q(Z),q(O),q(M))
    return P,Z,O,M
X_=np.load('x.npz');T,G=X_['T'],X_['G'];R0=X_['V']
def normals(V):
    a,b,c=V[T[:,0]],V[T[:,1]],V[T[:,2]];fn=np.cross(b-a,c-a);N=np.zeros_like(V)
    for i in range(3):
        for k in range(3):N[:,k]+=np.bincount(T[:,i],fn[:,k],len(V))
    return N/(np.linalg.norm(N,axis=1,keepdims=True)+1e-12)
N0=normals(R0)
e=R0[np.unique(T[G==2])];EL=e[e[:,0]>0].mean(0);ER=e[e[:,0]<0].mean(0)
C0=(EL+ER)/2;center=C0+np.array([0,-.35,0])
hv=R0[np.unique(T[G==1])];q=hv[(np.abs(hv[:,0])<.03)&(np.abs(hv[:,1]-center[1]+.36)<.05)];ZL=q[:,2].max()-center[2]
# inside of the mouth: skin vertices hidden behind the closed lips
_P,_Z,_O,_M=buf(R0,N0,T[G==1],G[G==1],900,900,400,450,450,0.,0.,center)
_rel=R0-center;_px=np.clip(_P[:,0].astype(int),0,899);_py=np.clip(_P[:,1].astype(int),0,899)
_in=(np.abs(_rel[:,0])<.36)&(_rel[:,1]<-.08)&(_rel[:,1]>-.50)&(np.abs(_rel[:,0])<.30-.25*np.clip(-.40-_rel[:,1],0,1))&(_Z[_py,_px]-_P[:,2]>.03)&(_rel[:,2]>-1.2)
_f=_in[T].all(1)&(G==1);G=np.where(_f,6,G);print('inner faces',_f.sum(),file=sys.stderr)
def expr(**k):
    V=R0.copy()
    for n,w in k.items(): V=V+w*X_['d_'+n.replace('_','-')]
    return V
W,H,SC,SS=470,680,268,3
LV=(.33,.66,1.)
def mouth(o,w):
    k=dict(mouth_open=.30*o)
    if w>0:k.update(mouth_retraction=.75*o+.1,mouth_part_later=.30*o)
    if w<0:k.update(mouth_pursing=.55+.25*o,mouth_protusion=.22*o,mouth_open=.30*o)
    if w==0:k.update(mouth_part_later=.12*o)
    return k
def geo(name,close,**k):
    if close: k.update(eye_left_closure=close,eye_right_closure=close)
    V=expr(**k);N=normals(V)
    P,Z,O,M=buf(V,N,T,G,W*SS,H*SS,SC*SS,W/2*SS,290*SS,0.,0.,center)
    n=O[...,:3]; n=n/(np.linalg.norm(n,axis=2,keepdims=True)+1e-6)
    np.savez(f'q_{name}.npz',n=n.astype('f4'),Z=Z,M=M.astype('u1'))
REST=.17
geo('open',REST)
for a,o in enumerate(LV):
    for b,w in enumerate((-1,0,1)): geo(f'm{a}{b}',REST,**mouth(o,w))
for a,c in enumerate((.45,.72,.98)): geo(f'l{a}',c)
pr=[]
for E0 in(ER,EL):
    rad=np.linalg.norm(e[(e[:,0]>0)==(E0[0]>0)]-E0,axis=1).max(); q=E0-center; k=1/(1-q[2]*.045); f=E0+np.array([0,0,rad])-center; kf=1/(1-f[2]*.045)
    pr.append([round(float(v),2) for v in (W/2+f[0]*SC*kf,290-f[1]*SC*kf,rad*SC*kf,W/2+q[0]*SC*k,290-q[1]*SC*k)])
json.dump(pr,open('eyes.json','w'));
