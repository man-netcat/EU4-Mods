"""Renders the Globe shader library in software OpenGL (Mesa/EGL) over a map of land and sea.

    python3 tools/preview/render.py FOCUS_X FOCUS_Z CAMERA_HEIGHT PITCH_DEG out.png

e.g. Europe from space: 3150 1250 2500 68.   Needs numpy and Pillow (EU4_GAME as in build.py).
It compiles gfx/FX/globe.fxh and globe_sky.fxh with a real GLSL compiler, so it also
catches typos.  It cannot run the game's own shaders; check those in game.
"""
import os, sys, math, re, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import glh
from ctypes import c_int, c_uint, c_float, c_void_p, byref, POINTER, c_char_p
import ctypes as C
from PIL import Image

MOD = os.path.dirname(os.path.dirname(HERE)) + "/"
GAME = os.environ.get("EU4_GAME", "/mnt/data/SteamLibrary/steamapps/common/Europa Universalis IV")
def fxh(name):
    t = open(MOD + "gfx/FX/" + name).read()
    return t.split("[[", 1)[1].rsplit("]]", 1)[0]

PRELUDE = """#version 330
#define float4 vec4
#define float3 vec3
#define float2 vec2
#define float4x4 mat4
#define static
#define lerp mix
#define frac fract
float saturate(float x){return clamp(x,0.0,1.0);}
vec2 saturate(vec2 x){return clamp(x,0.0,1.0);}
vec3 saturate(vec3 x){return clamp(x,0.0,1.0);}
vec4 saturate(vec4 x){return clamp(x,0.0,1.0);}
#define clip( X ) if ( (X) < 0.0 ) { discard; }
#define MAP_SIZE_X 5632.0f
#define MAP_SIZE_Y 2048.0f
uniform vec3 vCamPos;
uniform vec3 vCamLookAtDir;
uniform mat4 ViewProjectionMatrix;
uniform mat4 InvViewProjMatrix;
"""
LIB = PRELUDE + fxh("globe.fxh")
SKY = LIB + fxh("globe_sky.fxh")

VS = LIB + """
in vec2 pos; out vec3 flat_; 
void main(){ float h = 19.0; flat_ = vec3(pos.x, h, pos.y); gl_Position = ViewProjectionMatrix * vec4(GlobeWarp(flat_),1.0);}
"""
FS = LIB + """
in vec3 flat_; out vec4 col; uniform sampler2D tex;
void main(){
  clip(GlobeVisible(flat_));
  vec4 t = texture(tex, vec2(flat_.x/5632.0, 1.0-flat_.z/2048.0));
  vec3 c = t.rgb;
  if (t.a < 0.5) c = GlobeWater(c, flat_, 0.4f); else c = GlobeShade(c, flat_);
  col = vec4(c,1.0);
}"""
SVS = """#version 330
in vec2 p; out vec3 wp; uniform mat4 InvViewProjMatrix;
void main(){ gl_Position=vec4(p,1.0,1.0); vec4 q=InvViewProjMatrix*gl_Position; wp=q.xyz/q.w; }"""
SFS = SKY + """
in vec3 wp; out vec4 col;
void main(){ vec3 ray = normalize(wp - vCamPos); col = vec4(GlobeSky(vec3(0.0), ray),1.0); }"""
SFS = SFS.replace("uniform mat4 InvViewProjMatrix;","")  # declared in VS only? keep both
def land_mask():
    cache = os.path.join(os.environ.get("TMPDIR", "/tmp"), "globe_land_mask.npy")
    if os.path.exists(cache):
        return np.load(cache)
    from PIL import Image
    m = GAME + "/map/"
    prov = np.array(Image.open(m + "provinces.bmp").convert("RGB")).astype(np.int64)
    key = (prov[:, :, 0] << 16) | (prov[:, :, 1] << 8) | prov[:, :, 2]
    txt = re.sub(r"#.*", "", open(m + "default.map", encoding="latin1").read())
    water = set()
    for name in ("sea_starts", "lakes"):
        hit = re.search(name + r"\s*=\s*\{([^}]*)\}", txt)
        if hit:
            water |= {int(x) for x in hit.group(1).split()}
    lut = {}
    for line in open(m + "definition.csv", encoding="latin1"):
        p = line.split(";")
        if len(p) > 3 and p[0].isdigit():
            lut[(int(p[1]) << 16) | (int(p[2]) << 8) | int(p[3])] = int(p[0])
    uniq, inv = np.unique(key, return_inverse=True)
    ids = np.array([lut.get(int(k), 0) for k in uniq])[inv].reshape(key.shape)
    land = ~(np.isin(ids, list(water)) | (ids == 0))
    np.save(cache, land)
    return land

def build(vsrc, fsrc):
    vs, ok, log = glh.compile_shader(glh.GL_VERTEX_SHADER, vsrc)
    if not ok: print("VS FAIL\n", log); sys.exit(1)
    fs, ok, log = glh.compile_shader(glh.GL_FRAGMENT_SHADER, fsrc)
    if not ok: print("FS FAIL\n", log); sys.exit(1)
    p, ok, log = glh.link(vs, fs)
    if not ok: print("LINK FAIL\n", log); sys.exit(1)
    return p

def perspective(fovy, aspect, n, f):
    t = 1/math.tan(fovy/2)
    return np.array([[t/aspect,0,0,0],[0,t,0,0],[0,0,(f+n)/(n-f),2*f*n/(n-f)],[0,0,-1,0]],dtype=np.float64)
def lookat(eye, tgt, up=(0,1,0)):
    f = np.array(tgt,float)-eye; f/=np.linalg.norm(f)
    s = np.cross(f, up); s/=np.linalg.norm(s); u = np.cross(s,f)
    m = np.eye(4); m[0,:3]=s; m[1,:3]=u; m[2,:3]=-f
    m[:3,3] = -m[:3,:3]@eye
    return m

def main(fx, fz, height, pitch_deg, out, W=1280, H=720, fov=45):
    glh.init(W, H)
    prog = build(VS, FS); sprog = build(SVS, SFS)
    # map texture: land green / sea blue(alpha 0)
    land = land_mask()
    im = Image.fromarray((land*255).astype(np.uint8)).resize((2816,1024), Image.BILINEAR)
    m = np.array(im).astype(np.float32)/255
    tex = np.zeros((1024,2816,4),np.uint8)
    tex[...,0] = (60+60*m); tex[...,1] = (90+70*m); tex[...,2] = (50+0*m)
    tex[...,3] = (m>0.5)*255
    tex[...,:3][m<=0.5] = (20,70,120)
    tex = np.ascontiguousarray(tex)
    gl = glh.gl
    tid = c_uint(); gl("glGenTextures",None,c_int,POINTER(c_uint))(1,byref(tid))
    gl("glBindTexture",None,c_uint,c_uint)(0x0DE1,tid)
    gl("glTexImage2D",None,c_uint,c_int,c_int,c_int,c_int,c_int,c_uint,c_uint,c_void_p)(0x0DE1,0,0x8058,2816,1024,0,0x1908,0x1401,tex.ctypes.data_as(c_void_p))
    gl("glTexParameteri",None,c_uint,c_uint,c_int)(0x0DE1,0x2801,0x2601); gl("glTexParameteri",None,c_uint,c_uint,c_int)(0x0DE1,0x2800,0x2601)
    gl("glTexParameteri",None,c_uint,c_uint,c_int)(0x0DE1,0x2802,0x812F); gl("glTexParameteri",None,c_uint,c_uint,c_int)(0x0DE1,0x2803,0x812F)
    # fbo
    fbo=c_uint(); gl("glGenFramebuffers",None,c_int,POINTER(c_uint))(1,byref(fbo)); gl("glBindFramebuffer",None,c_uint,c_uint)(0x8D40,fbo)
    ct=c_uint(); gl("glGenTextures",None,c_int,POINTER(c_uint))(1,byref(ct)); gl("glBindTexture",None,c_uint,c_uint)(0x0DE1,ct)
    gl("glTexImage2D",None,c_uint,c_int,c_int,c_int,c_int,c_int,c_uint,c_uint,c_void_p)(0x0DE1,0,0x8058,W,H,0,0x1908,0x1401,None)
    gl("glFramebufferTexture2D",None,c_uint,c_uint,c_uint,c_uint,c_int)(0x8D40,0x8CE0,0x0DE1,ct,0)
    rb=c_uint(); gl("glGenRenderbuffers",None,c_int,POINTER(c_uint))(1,byref(rb)); gl("glBindRenderbuffer",None,c_uint,c_uint)(0x8D41,rb)
    gl("glRenderbufferStorage",None,c_uint,c_uint,c_int,c_int)(0x8D41,0x81A6,W,H)
    gl("glFramebufferRenderbuffer",None,c_uint,c_uint,c_uint,c_uint)(0x8D40,0x8D00,0x8D41,rb)
    gl("glViewport",None,c_int,c_int,c_int,c_int)(0,0,W,H)
    gl("glClearColor",None,c_float,c_float,c_float,c_float)(0,0,0,1)
    gl("glClear",None,c_uint)(0x4100); gl("glEnable",None,c_uint)(0x0B71)
    # camera: sits `height` above the sea, tilted back by pitch, looking at focus
    pitch = math.radians(pitch_deg)
    look = np.array([0, -math.sin(pitch), math.cos(pitch)])   # looking north-ish, down
    focus = np.array([fx, 19.0, fz])
    dist = (height-19.0)/math.sin(pitch)
    eye = focus - look*dist
    V = lookat(eye, focus); P = perspective(math.radians(fov), W/H, 5.0, 20000.0)
    VP = (P@V)
    def uni(prog, name, kind, arr):
        loc = gl("glGetUniformLocation",c_int,c_uint,c_char_p)(prog,name.encode())
        if loc<0: return
        if kind=="3": gl("glUniform3f",None,c_int,c_float,c_float,c_float)(loc,*arr)
        else: gl("glUniformMatrix4fv",None,c_int,c_int,c_uint,POINTER(c_float))(loc,1,0,(c_float*16)(*np.asarray(arr,np.float32).T.flatten()))
    def setall(prog):
        gl("glUseProgram",None,c_uint)(prog)
        uni(prog,"vCamPos","3",eye); uni(prog,"vCamLookAtDir","3",look)
        uni(prog,"ViewProjectionMatrix","m",VP); uni(prog,"InvViewProjMatrix","m",np.linalg.inv(VP))
    # sky first
    setall(sprog)
    quad = np.array([-1,-1,1,-1,-1,1,1,1],np.float32)
    vao=c_uint(); gl("glGenVertexArrays",None,c_int,POINTER(c_uint))(1,byref(vao)); gl("glBindVertexArray",None,c_uint)(vao)
    vbo=c_uint(); gl("glGenBuffers",None,c_int,POINTER(c_uint))(1,byref(vbo)); gl("glBindBuffer",None,c_uint,c_uint)(0x8892,vbo)
    gl("glBufferData",None,c_uint,C.c_ssize_t,c_void_p,c_uint)(0x8892,quad.nbytes,quad.ctypes.data_as(c_void_p),0x88E4)
    loc = gl("glGetAttribLocation",c_int,c_uint,c_char_p)(sprog,b"p")
    gl("glEnableVertexAttribArray",None,c_uint)(loc); gl("glVertexAttribPointer",None,c_uint,c_int,c_uint,C.c_ubyte,c_int,c_void_p)(loc,2,0x1406,0,0,None)
    gl("glDisable",None,c_uint)(0x0B71)
    gl("glDrawArrays",None,c_uint,c_int,c_int)(5,0,4)
    gl("glEnable",None,c_uint)(0x0B71); gl("glClear",None,c_uint)(0x100)
    # map grid
    step = 16
    xs = np.arange(0, 5632+1, step, dtype=np.float32); zs = np.arange(0, 2048+1, step, dtype=np.float32)
    gx, gz = np.meshgrid(xs, zs)
    verts = np.stack([gx,gz],-1).reshape(-1,2).astype(np.float32)
    nx = len(xs); idx=[]
    for j in range(len(zs)-1):
        a = np.arange(nx-1)+j*nx
        idx.append(np.stack([a,a+1,a+nx,a+1,a+nx+1,a+nx],-1).reshape(-1))
    idx = np.concatenate(idx).astype(np.uint32)
    setall(prog)
    gl("glBindTexture",None,c_uint,c_uint)(0x0DE1,tid)
    vbo2=c_uint(); gl("glGenBuffers",None,c_int,POINTER(c_uint))(1,byref(vbo2)); gl("glBindBuffer",None,c_uint,c_uint)(0x8892,vbo2)
    gl("glBufferData",None,c_uint,C.c_ssize_t,c_void_p,c_uint)(0x8892,verts.nbytes,verts.ctypes.data_as(c_void_p),0x88E4)
    loc = gl("glGetAttribLocation",c_int,c_uint,c_char_p)(prog,b"pos")
    gl("glEnableVertexAttribArray",None,c_uint)(loc); gl("glVertexAttribPointer",None,c_uint,c_int,c_uint,C.c_ubyte,c_int,c_void_p)(loc,2,0x1406,0,0,None)
    ebo=c_uint(); gl("glGenBuffers",None,c_int,POINTER(c_uint))(1,byref(ebo)); gl("glBindBuffer",None,c_uint,c_uint)(0x8893,ebo)
    gl("glBufferData",None,c_uint,C.c_ssize_t,c_void_p,c_uint)(0x8893,idx.nbytes,idx.ctypes.data_as(c_void_p),0x88E4)
    gl("glDrawElements",None,c_uint,c_int,c_uint,c_void_p)(4,len(idx),0x1405,None)
    buf = (C.c_ubyte*(W*H*4))()
    gl("glReadPixels",None,c_int,c_int,c_int,c_int,c_uint,c_uint,c_void_p)(0,0,W,H,0x1908,0x1401,buf)
    img = np.frombuffer(buf,np.uint8).reshape(H,W,4)[::-1,:,:3]
    Image.fromarray(img).save(out); print("saved",out)

if __name__=="__main__":
    a=sys.argv
    main(float(a[1]),float(a[2]),float(a[3]),float(a[4]),a[5])
