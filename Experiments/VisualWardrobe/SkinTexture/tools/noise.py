import numpy as np, numba
_rng = np.random.RandomState(1729)
PERM = np.concatenate([_rng.permutation(256)]*2).astype(np.int64)
GRAD = np.array([[1,1,0],[-1,1,0],[1,-1,0],[-1,-1,0],[1,0,1],[-1,0,1],[1,0,-1],[-1,0,-1],
                 [0,1,1],[0,-1,1],[0,1,-1],[0,-1,-1],[1,1,0],[-1,1,0],[0,-1,1],[0,-1,-1]],np.float64)

@numba.njit(cache=True, inline='always')
def fade(t): return t*t*t*(t*(t*6-15)+10)

@numba.njit(cache=True)
def perlin(x,y,z,P,G):
    xi=int(np.floor(x)); yi=int(np.floor(y)); zi=int(np.floor(z))
    xf=x-xi; yf=y-yi; zf=z-zi
    xi&=255; yi&=255; zi&=255
    u=fade(xf); v=fade(yf); w=fade(zf)
    res=0.0
    acc=np.zeros(8)
    k=0
    for dz in range(2):
        for dy in range(2):
            for dx in range(2):
                h=P[P[P[xi+dx]+yi+dy]+zi+dz]&15
                acc[k]=G[h,0]*(xf-dx)+G[h,1]*(yf-dy)+G[h,2]*(zf-dz); k+=1
    x00=acc[0]+u*(acc[1]-acc[0]); x10=acc[2]+u*(acc[3]-acc[2])
    x01=acc[4]+u*(acc[5]-acc[4]); x11=acc[6]+u*(acc[7]-acc[6])
    y0=x00+v*(x10-x00); y1=x01+v*(x11-x01)
    return y0+w*(y1-y0)

@numba.njit(cache=True)
def fbm(x,y,z,octs,P,G):
    s=0.0; a=0.5; f=1.0; n=0.0
    for o in range(octs):
        s+=a*perlin(x*f+o*17.3,y*f+o*9.1,z*f+o*3.7,P,G); n+=a; a*=0.5; f*=2.03
    return s/n

@numba.njit(cache=True)
def hash3(i,j,k,P):
    return P[P[P[i&255]+(j&255)]+(k&255)]

@numba.njit(cache=True)
def worley(x,y,z,P):
    xi=int(np.floor(x)); yi=int(np.floor(y)); zi=int(np.floor(z))
    f1=9.0; f2=9.0; idv=0
    for dz in range(-1,2):
        for dy in range(-1,2):
            for dx in range(-1,2):
                cx=xi+dx; cy=yi+dy; cz=zi+dz
                h=hash3(cx,cy,cz,P)
                h2=hash3(cx+31,cy+57,cz+11,P); h3=hash3(cx+73,cy+19,cz+97,P)
                px=cx+h/255.0; py=cy+h2/255.0; pz=cz+h3/255.0
                d=(px-x)**2+(py-y)**2+(pz-z)**2
                if d<f1:
                    f2=f1; f1=d; idv=h
                elif d<f2: f2=d
    return np.sqrt(f1), np.sqrt(f2), idv
