"""Step 2: light the head and write the pictures of it; step 3: pack them. See README.md."""
import ctypes,json,os,sys
import cv2,numpy as np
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
def smooth(a,b,x): t=np.clip((x-a)/(b-a),0,1);return t*t*(3-2*t)
_KD={}
def render(V,N,W,H,scale,cx,cy,yaw,pitch,close=0.):
    rng=np.random.default_rng(4)
    P,Z,O,M=buf(V,N,T,G,W,H,scale,cx,cy,yaw,pitch,center)
    n=O[...,:3].copy();n/=np.linalg.norm(n,axis=2,keepdims=True)+1e-6;pos=O[...,3:]
    on=M>0
    ry=np.array([[np.cos(yaw),0,np.sin(yaw)],[0,1,0],[-np.sin(yaw),0,np.cos(yaw)]]);rx=np.array([[1,0,0],[0,np.cos(pitch),-np.sin(pitch)],[0,np.sin(pitch),np.cos(pitch)]]);R=rx@ry
    nz=lambda v:np.array(v)/np.linalg.norm(v)
    dif=lambda l,w=0:np.clip((n@nz(l)+w)/(1+w),0,1)
    fz=np.where(on,Z,Z[on].min());
    small=cv2.resize(fz.astype('f4'),None,fx=.25,fy=.25,interpolation=cv2.INTER_AREA)
    ao=np.ones_like(fz)
    for sg,k in((scale*.02,2.6),(scale*.06,1.0)):
        b=cv2.resize(cv2.GaussianBlur(small,(0,0),sg),(W,H));ao*=np.clip(1-k*np.clip(b-fz,0,.4),.25,1)
    f=1-np.clip(n[...,2],0,1);
    ICE=np.array([.62,.87,1.]);BLU=np.array([.10,.36,.62]);AMB=np.array([1.,.44,.15])
    key=dif([-.62,.42,.62],.05)**1.7; fill=dif([.2,-.1,1],.3)
    rimL=smooth(.45,1,f)*np.clip(n@nz([-1,.25,-.1]),0,1); rimR=smooth(.3,.95,f)*np.clip(n@nz([1,.3,-.15]),0,1)
    hv=nz(nz([-.42,.42,.8])+np.array([0,0,1]));sp=np.clip(n@hv,0,1)**38
    col=np.zeros((H,W,3),'f4')
    col+=BLU*(fill*.30*ao)[...,None]+ICE*(key*.56*ao)[...,None]+ICE*(sp*.24)[...,None]+ICE*(rimL*1.0*ao)[...,None]+AMB*(rimR*1.9*ao**2)[...,None]
    warm=dif([.95,.1,.25])**1.6;col+=AMB*(warm*.34*ao**1.5)[...,None]
    # lips
    y=pos[...,1]; x=pos[...,0]; z=pos[...,2]
    # contour lines, only drawn away from the face centre
    r=np.sqrt((x/1.0)**2+((y+.25)/1.25)**2)
    edge=smooth(-.72,-1.15,y)
    ph=(y*1.0+z*.35)*15; g=np.abs(((ph%1)+1)%1-.5)*2; gy=np.abs(np.gradient(ph.astype('f4'),axis=0))+np.abs(np.gradient(ph.astype('f4'),axis=1))+1e-5
    ln=np.clip(1.5-(1-g)/gy/1.6,0,1)
    lum=col.mean(2)
    col+=(ln*edge*(.10+.75*lum)*on)[...,None]*np.array([.6,.9,1.])*.55
    col*=(1-.9*smooth(.80,.90,y-.35*0-.0+.0*x))[...,None] if False else 1
    scalp=smooth(1.0,1.12,y+.035*np.sin(x*9))*(M==1);col*=(1-.88*scalp)[...,None]
    # inside of the mouth
    win=(np.abs(x)<.42)&(y<-.12)&(y>-1.0)
    cav=(M==6);col[cav]=np.array([.10,.17,.24])*(.5*ao[cav]*smooth(.40,.05,ZL-z[cav]))[:,None]
    tee=((M==3)|(M==4));tw=np.where(M[tee]==3,1.,.45);col[tee]=(ICE*1.5*(.25+.75*ao[tee]**2)[:,None]*(smooth(.21,.09,np.abs(x[tee]))*tw)[:,None])
    ton=M==5;col[ton]=np.array([.16,.13,.17])*(.2+.4*ao[ton])[:,None]
    col[on&(n[...,2]<-.02)&win]*=.05
    em=(M==2);ed=cv2.GaussianBlur(em.astype('f4'),(0,0),scale*.016);HOLE=em.astype('f4');SHADE=.25+.75*smooth(.45,.95,ed)
    col[em]=0
    # upper lid line
    em=(M==2).astype('f4');s=max(1,int(scale*.012));upm=np.roll(cv2.GaussianBlur(em,(0,0),scale*.007),-s,0)*(1-em);col*=(1-.8*np.clip(upm*1.5,0,1))[...,None]
    col[~on]=0
    I=col.astype('f4')
    # ---- strands
    def proj(p):
        q=(p-center)@R.T;k=1/(1-q[...,2]*.045)
        return np.stack([cx+q[...,0]*scale*k,cy-q[...,1]*scale*k,q[...,2]],-1),q
    def draw(p,base,al,wd,lit=1.):
        s,q=proj(p);t=np.gradient(q,axis=1);t/=np.linalg.norm(t,axis=2,keepdims=True)+1e-9
        def ks(l,pw):
            hh=nz(nz(l)+np.array([0,0,1]));c=t@hh;return np.sqrt(np.clip(1-c*c,0,1))**pw
        side=q[...,0:1]
        jit=rng.uniform(.25,1.15,(len(p),1,1))
        c=base*(.10+.16*ks([0,.3,1],2))[...,None]+ICE*((ks([-.5,.75,.6],50)*1.3+ks([-.5,.25,.6],120)*.9))[...,None]*jit*smooth(1.5,-.6,side)
        c=c+AMB*(ks([.9,.35,.1],14)*.55+ks([.7,.8,.5],60)*1.7)[...,None]*smooth(.15,1.25,side)*jit
        c=np.concatenate([c*lit,np.broadcast_to(al[...,None],c.shape[:2]+(1,))],-1).astype('f4')
        s=np.ascontiguousarray(s,'f4');q8=lambda a:a.ctypes.data_as(ctypes.c_void_p);wd=np.ascontiguousarray(wd,'f4')
        c=np.ascontiguousarray(c);HL.hair(W,H,p.shape[0],p.shape[1],q8(s),q8(c),q8(wd),q8(Z),q8(I),None)
    head=R0[np.unique(T[G==1])];sk=head[head[:,1]>C0[1]+.5]
    topy=head[:,1].max();hc=np.array([0,topy-1.08,(sk[:,2].max()+sk[:,2].min())/2-.02]);
    rxh=np.quantile(sk[:,0],.985);rzf=(sk[:,2].max()-sk[:,2].min())/2
    n_=9000;mm=110;u=np.linspace(0,1,mm)[None]
    sd=np.where(rng.random(n_)<.54,1,-1)[:,None];dep=rng.random((n_,1))        # 0 front,1 back
    lay=rng.random((n_,1))**.7
    px=.20                                                             # parting offset
    ph=-1.0+2.45*dep                                                      # angle along the part, front to back
    # parting curve on ellipsoid
    TH=u*2.9
    th=np.minimum(TH,1.62)
    off=.015+.11*lay
    ax=rxh+off+.05;ay=1.08+off;az=rzf+off
    sweep=.10+.62*np.exp(-(dep/.35)**2)                                     # front strands sweep back
    phi=ph+sweep*smooth(0,1.5,th)
    lx=np.sin(th)*sd; ty=np.cos(th)
    X=(px+rng.normal(0,.03,(n_,1)))*(1-smooth(0,1.0,th))+ax*lx*np.cos(np.where(phi>0,phi*.85,phi*.5))
    Y=hc[1]+ay*ty*np.cos(np.where(phi<0,phi*1.05,phi*.84))
    ZZ=hc[2]-az*np.sin(phi)*(.93+.07*ty)
    # fall
    fall=np.maximum(TH-1.62,0)/(2.9-1.62);ln_=1.75+.35*rng.random((n_,1))+.25*dep
    wav=.06*np.sin(fall*7+dep*5+sd+rng.normal(0,.25,(n_,1)))
    Y=Y-fall*ln_
    X=X+sd*(.10*np.sin(np.pi*fall**1.3)**2-.10*fall**2+wav*fall)+rng.normal(0,.03,(n_,1))*fall
    ZZ=ZZ+.22*fall**1.5*np.exp(-(dep/.4)**2)+wav*fall*.5
    clump=.03*np.sin(dep*90+sd*3)*smooth(.5,1.6,TH);X+=sd*clump
    from scipy.ndimage import gaussian_filter1d
    from scipy.spatial import cKDTree
    hi=np.unique(T[G==1]);hi=hi[R0[hi][:,1]>C0[1]-.3];tr0=cKDTree(R0[hi]);k_=TH[0]<1.9;P0=np.stack([X,Y,ZZ],-1)
    q0=P0[:,k_].reshape(-1,3)
    if 'q' not in _KD:
        for _ in range(2):
            dd,ii=tr0.query(q0);nn_=N0[hi[ii]];sdv=((q0-R0[hi[ii]])*nn_).sum(1);tgt_=np.repeat((.02+.09*lay)[:,0],k_.sum());q0=q0+nn_*(np.clip(tgt_-sdv,0,None)*np.repeat(smooth(2.0,1.4,TH[0][k_])[None],n_,0).ravel())[:,None]
        _KD['q']=q0
    q0=_KD['q']
    P0[:,k_]=q0.reshape(n_,-1,3);X,Y,ZZ=P0[...,0],P0[...,1],P0[...,2]
    p=gaussian_filter1d(np.stack([X,Y,ZZ],-1),6,axis=1,mode='nearest')
    al=np.broadcast_to(1-.95*smooth(.55,1,fall)*rng.random((n_,1))**.5,X.shape)*np.ones_like(X)
    al=al*smooth(0,.03,u)
    order=np.argsort(proj(p)[1][:,mm//2,2])
    draw(p[order],np.array([.10,.26,.42]),al[order],(rng.uniform(.5,1.0,n_)*scale/520)[order])
    # brows
    face=head
    from scipy.spatial import cKDTree
    fr=R0[np.unique(T[G==1])];fr=fr[(fr[:,2]>C0[2]-.6)&(np.abs(fr[:,0])<1.1)&(fr[:,1]>C0[1]+.06)&(fr[:,1]<C0[1]+1)];tr=cKDTree(fr[:,:2])
    for s_,E0 in((1,EL),(-1,ER)):
        q=rng.random(520);ex=E0[0]*s_
        bx=ex-.185+q*.40;by=E0[1]+.150+.062*np.sin(q*2.3)-.035*q**3+rng.normal(0,1,520)*.013*(1.1-q*.8)
        dx=.04+.02*q;dy=.036*(1-q*1.5);tt=np.linspace(0,1,8)
        xx=bx[:,None]+dx[:,None]*tt if False else bx[:,None]+dx.reshape(-1,1)*tt;yy=by[:,None]+dy[:,None]*tt
        zz=fr[tr.query(np.stack([xx.ravel()*s_,yy.ravel()],1))[1],2].reshape(xx.shape)+.022
        draw(np.stack([xx*s_,yy,zz],-1),np.array([.05,.15,.25]),np.broadcast_to(np.sin(np.pi*np.linspace(.12,.95,8)),xx.shape)*.8,np.full(520,.32*scale/520),.3)
    # lashes
    em=((M==2)*255).astype('u1');lay_=np.zeros((H,W),'f4')
    nl,lb,st,_=cv2.connectedComponentsWithStats(em)
    for k in range(1,nl):
        x0,y0,w0,h0,ar=st[k]
        if ar<scale*scale*.0006: continue
        cx_=x0+w0/2;xs=np.linspace(x0+1,x0+w0-2,58)
        for xx in xs:
            c=np.where(lb[:,int(xx)]==k)[0]
            if not len(c):continue
            t=(xx-cx_)/(w0/2);side=1 if cx_>W/2*0+cx else -1
            Lh=scale*.040*(.55+.45*max(0,t*side)+.35*(1-t*t))*rng.uniform(.8,1.15)
            pts=[(xx+t*Lh*.75*v+side*Lh*.15*v,(c[0]-scale*.004)-(1-1.7*close)*Lh*(v*.35+.65*v*v)) for v in np.linspace(0,1,7)]
            pt=(np.array(pts)*16).round().astype('i4');tmp=lay_
            for a_,b_,w_ in zip(pt[:-1],pt[1:],(.95,.9,.85,.7,.5,.3)):cv2.line(tmp,tuple(int(i) for i in a_),tuple(int(i) for i in b_),float(w_),max(1,int(scale/520)),cv2.LINE_AA,4)
    lay_=cv2.GaussianBlur(lay_,(0,0),max(.4,scale/1400))
    I=I*(1-.93*np.clip(lay_*1.25,0,1))[...,None]
    return I,Z,M,HOLE,SHADE,R
def grade(I):
    L=I@np.array([.3,.55,.15],'f4');k=(L/(L+.52))**1.35
    J=I*(.10+1.9*k)[...,None]*np.array([.86,1.0,1.06],'f4')
    return J
def bloom(J):
    h,w=J.shape[:2];s=cv2.resize(J,(w//4,h//4),interpolation=cv2.INTER_AREA);b=0
    for sg,a in((3,.20),(12,.16),(40,.14)):b=b+a*cv2.GaussianBlur(np.maximum(s-.12,0),(0,0),sg)
    return J+cv2.resize(b.astype('f4'),(w,h))
def noise(h,w,sg,seed):
    g=np.random.default_rng(seed).standard_normal((h//4,w//4)).astype('f4');g=cv2.GaussianBlur(g,(0,0),sg/4);g/=g.std();return cv2.resize(g,(w,h),interpolation=cv2.INTER_CUBIC)
S=270;CW,CH=1056,848;FX,FY=500,412;SS=3
YAWS=[-.30+.012*(i-5) for i in range(11)]
NN=(noise(CH*2,CW*2,18,1)*.5+noise(CH*2,CW*2,4.4,2)*.5);NN=cv2.resize(NN,(CW,CH),interpolation=cv2.INTER_AREA)
def tone(o): return np.clip(1-np.exp(-o*1.45),0,1)**(1/1.9)
def frame(yaw,close=0.,**ex):
    V=expr(**ex);N=normals(V)
    I,Z,M,HO,SH,R=render(V,N,CW*SS,CH*SS,S*SS,FX*SS,FY*SS,yaw,.03,close)
    dn=lambda a:cv2.resize(a.astype('f4'),(CW,CH),interpolation=cv2.INTER_AREA)
    a=dn(Z>-1e8);ho=dn(HO);sh=dn(HO*SH)/np.maximum(ho,1e-3);J=grade(dn(I))
    yy,xx=np.mgrid[0:CH,0:CW].astype('f4')
    q=smooth(FX+S*.95,FX+S*1.65,xx)*smooth(FY-S*.3,FY+S*1.6,yy)+smooth(FY+S*1.25,FY+S*2.3,yy)*.9*smooth(S*.3,S*1.3,np.abs(xx-FX))
    keep=smooth(-.25,.25,NN*.45+.75-q*1.5);keep=1-(1-keep)*smooth(.02,.2,q)
    keep=keep*(1-smooth(FY+S*.95,FY+S*1.52,yy))*smooth(0,60,xx)*smooth(CW,CW-60,xx)
    J=J*keep[...,None];o=bloom(J)
    edge=np.minimum.reduce([smooth(0,50,xx),smooth(CW-1,CW-50,xx),smooth(0,14,yy),smooth(CH-1,CH-50,yy)])
    o=J+(o-J)*edge[...,None];c=tone(o)
    al=np.clip(a*keep,0,1);al=al*(1-ho*sh)            # eye opening: only the lid shadow stays
    body=smooth(.35,.6,a*keep);low=smooth(560,700,yy)   # her glow must die out before the edge of the picture
    side=smooth(30,300,xx)*smooth(CW-30,CW-260,xx);side=side*(1-low)+low
    c=c*(body+(1-body)*.8*side*smooth(0,110,yy))[...,None]
    al=np.maximum(al,c.max(2))                          # light around her becomes coverage
    return c,al,R
def save(name,c,al):
    b=np.dstack([c[...,::-1]/np.maximum(al,1e-3)[...,None],al]);cv2.imwrite(name,np.clip(b*255+.5,0,255).astype('u1'))
MO=(330,378,376,376)                                    # x,y,w,h lower face
EY=(318,232,336,132)
LV=(.33,.66,1.)
def mouth(o,w):
    k=dict(mouth_open=.40*o)
    if w>0:k.update(mouth_retraction=.75*o+.1,mouth_part_later=.30*o)
    if w<0:k.update(mouth_pursing=.55+.25*o,mouth_protusion=.22*o,mouth_open=.30*o)
    if w==0:k.update(mouth_part_later=.12*o)
    return k
def one(i):
    yaw=YAWS[i];c,al,R=frame(yaw);save(f'out/b{i}.png',c,al)
    for a_,o in enumerate(LV):
        for b_,w in enumerate((-1,0,1)):
            cc,aa,_=frame(yaw,**mouth(o,w));x,y,w_,h=MO
            fe=cv2.GaussianBlur(np.pad(np.ones((h-28,w_-28),'f4'),14),(0,0),6)
            fe=np.clip((fe-.5)*2,0,1)if 0 else smooth(.02,.9,fe)
            s_=np.s_[y:y+h,x:x+w_];save(f'out/m{i}_{a_}{b_}.png',c[s_]*(1-fe[...,None])+cc[s_]*fe[...,None],al[s_]*(1-fe)+aa[s_]*fe)
    for a_,cl in enumerate((.35,.65,.96)):
        cc,aa,_=frame(yaw,cl,eye_left_closure=cl,eye_right_closure=cl);x,y,w_,h=EY;s_=np.s_[y:y+h,x:x+w_]
        fe=smooth(.02,.9,cv2.GaussianBlur(np.pad(np.ones((h-20,w_-20),'f4'),10),(0,0),4))
        save(f'out/e{i}_{a_}.png',c[s_]*(1-fe[...,None])+cc[s_]*fe[...,None],al[s_]*(1-fe)+aa[s_]*fe)
    pr=[]
    for E0 in(ER,EL):
        rad=np.linalg.norm(e[(e[:,0]>0)==(E0[0]>0)]-E0,axis=1).max();gg=R.T@np.array([0,0,1.])*.8+np.array([0,0,.2]);gg/=np.linalg.norm(gg)
        q=(E0+rad*gg-center)@R.T;k=1/(1-q[2]*.045);qc=(E0-center)@R.T;kc=1/(1-qc[2]*.045)
        pr.append([round(float(v),2) for v in(FX+q[0]*S*k,FY-q[1]*S*k,rad*S*k,FX+qc[0]*S*kc,FY-qc[1]*S*kc)])
    json.dump(pr,open(f'out/p{i}.json','w'))
def eyes():
    n_=192;yy,xx=np.mgrid[0:n_,0:n_].astype('f4');dx=(xx+.5-n_/2)/(n_/2);dy=-(yy+.5-n_/2)/(n_/2);r=np.hypot(dx,dy)
    g=lambda c:tone(grade(c.astype('f4')))
    a=np.arcsin(np.clip(r,0,1));an=np.arctan2(dy,dx)
    sc=np.array([.40,.56,.68])*.62*(.55+.45*smooth(.35,-.25,dy))[...,None];save('out/sclera.png',g(sc),smooth(1.0,.94,r))
    ir=smooth(.50,.46,a);fib=.62+.38*np.sin(an*31+3*np.sin(an*7))*np.sin(a*40)
    c=np.array([.30,.86,1.])*(fib*(.35+1.3*smooth(.18,.44,a)*smooth(.52,.42,a)))[...,None]*(.7+.9*smooth(.3,-.4,dy))[...,None]
    pu=smooth(.25,.21,a)[...,None];c=c*(1-pu)+np.array([.01,.03,.05])*pu;save('out/iris.png',g(c),ir)
    hl=np.exp(-((dx+.16)**2+(dy-.17)**2)/.0035);save('out/glint.png',np.ones((n_,n_,3))*hl[...,None],hl)

MW,MH=MO[2:];LW,LH=EY[2:]
def pack(dst):
    """Gather out/ into the sheets FRIDAY ships: head on top, 3x3 mouths under it, then the blinks."""
    from PIL import Image
    os.makedirs(dst,exist_ok=True)
    rd=lambda n:cv2.imread(f'out/{n}.png',-1)
    def wr(n,im,q=93): Image.fromarray(cv2.cvtColor(im,cv2.COLOR_BGRA2RGBA)).save(f'{dst}/{n}.webp',quality=q,alpha_quality=95,method=6)
    w=max(CW,3*MW);eyes_=[]
    def crown(im):                                      # calm the ragged ends of hair on top of the head
        f=im.astype('f4');f[...,:3]*=f[...,3:]/255;b=cv2.GaussianBlur(f,(0,0),2.2);k=np.clip((34-np.arange(len(f)))/14,0,1)[:,None,None]
        f=f*(1-k)+b*k;f[...,:3]/=np.maximum(f[...,3:],1)/255;return np.clip(f+.5,0,255).astype('u1')
    for i in range(len(YAWS)):
        sh=np.zeros((CH+3*MH+LH,w,4),'u1');sh[:CH,:CW]=crown(rd(f'b{i}'))
        for a in range(3):
            for b in range(3):sh[CH+a*MH:CH+(a+1)*MH,b*MW:(b+1)*MW]=rd(f'm{i}_{a}{b}')
            sh[CH+3*MH:,a*LW:(a+1)*LW]=rd(f'e{i}_{a}')
        wr(f'turn{i:02d}',sh);eyes_.append(json.load(open(f'out/p{i}.json')))
    for n in('sclera','iris','glint'):wr(n,cv2.resize(rd(n),(96,96),interpolation=cv2.INTER_AREA),95)
    json.dump(dict(frame=[0,0,CW,CH],sheet=[0,0,w,CH+3*MH+LH],top=12,height=800,centre=535,mouth=MO,mouths_at=[0,CH],
                   lids=EY,lids_at=[0,CH+3*MH],eyes=eyes_),open(f'{dst}/face.json','w'))
if __name__=='__main__':
    os.makedirs('out',exist_ok=True)
    if sys.argv[1]=='eyes':eyes()
    elif sys.argv[1]=='pack':pack(sys.argv[2])
    else:
        for i in map(int,sys.argv[1:]):one(i)
