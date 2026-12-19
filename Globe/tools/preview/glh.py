"""Tiny offscreen OpenGL (Mesa/EGL surfaceless) harness using ctypes only."""
import ctypes as C, numpy as np
from ctypes import c_void_p, c_int, c_uint, c_char_p, POINTER, byref, c_float

egl = C.CDLL("libEGL.so.1")
egl.eglGetProcAddress.restype = c_void_p
egl.eglGetProcAddress.argtypes = [c_char_p]
egl.eglGetPlatformDisplay.restype = c_void_p
egl.eglGetPlatformDisplay.argtypes = [c_uint, c_void_p, c_void_p]
egl.eglInitialize.argtypes = [c_void_p, POINTER(c_int), POINTER(c_int)]
egl.eglChooseConfig.argtypes = [c_void_p, POINTER(c_int), POINTER(c_void_p), c_int, POINTER(c_int)]
egl.eglCreateContext.restype = c_void_p
egl.eglCreateContext.argtypes = [c_void_p, c_void_p, c_void_p, POINTER(c_int)]
egl.eglMakeCurrent.argtypes = [c_void_p, c_void_p, c_void_p, c_void_p]
egl.eglCreatePbufferSurface.restype = c_void_p
egl.eglCreatePbufferSurface.argtypes = [c_void_p, c_void_p, POINTER(c_int)]

def init(w, h):
    d = egl.eglGetPlatformDisplay(0x31DD, None, None)  # EGL_PLATFORM_SURFACELESS_MESA
    assert d, "no display"
    mj, mn = c_int(), c_int()
    assert egl.eglInitialize(d, byref(mj), byref(mn))
    egl.eglBindAPI(0x30A2)  # OPENGL_API
    attrs = (c_int * 9)(0x3033, 1, 0x3040, 8, 0x3038, 0x3038, 0, 0, 0)  # surface type pbuffer, renderable GL bit
    attrs = (c_int * 7)(0x3040, 0x8, 0x3033, 0x1, 0x3038, 0, 0)
    cfg = c_void_p(); n = c_int()
    assert egl.eglChooseConfig(d, attrs, byref(cfg), 1, byref(n)) and n.value
    ctxa = (c_int * 7)(0x3098, 3, 0x30FB, 3, 0x30FD, 1, 0x3038)
    ctxa = (c_int * 9)(0x3098, 3, 0x30FB, 3, 0x30FD, 1, 0x3038, 0, 0)
    ctx = egl.eglCreateContext(d, cfg, None, ctxa)
    assert ctx, "no context"
    pb = (c_int * 5)(0x3057, w, 0x3056, h, 0x3038)
    surf = egl.eglCreatePbufferSurface(d, cfg, pb)
    assert egl.eglMakeCurrent(d, surf, surf, ctx)

_cache = {}
def gl(name, restype, *argtypes):
    key = name
    if key not in _cache:
        addr = egl.eglGetProcAddress(name.encode())
        assert addr, name
        _cache[key] = C.CFUNCTYPE(restype, *argtypes)(addr)
    return _cache[key]

GL_VERTEX_SHADER, GL_FRAGMENT_SHADER = 0x8B31, 0x8B30
def compile_shader(kind, src):
    s = gl("glCreateShader", c_uint, c_uint)(kind)
    b = src.encode()
    arr = (c_char_p * 1)(b)
    gl("glShaderSource", None, c_uint, c_int, POINTER(c_char_p), POINTER(c_int))(s, 1, arr, None)
    gl("glCompileShader", None, c_uint)(s)
    ok = c_int()
    gl("glGetShaderiv", None, c_uint, c_uint, POINTER(c_int))(s, 0x8B81, byref(ok))
    ln = c_int()
    gl("glGetShaderiv", None, c_uint, c_uint, POINTER(c_int))(s, 0x8B84, byref(ln))
    log = C.create_string_buffer(max(ln.value, 1))
    gl("glGetShaderInfoLog", None, c_uint, c_int, POINTER(c_int), c_char_p)(s, ln.value, None, log)
    return s, bool(ok.value), log.value.decode(errors="replace")

def link(vs, fs):
    p = gl("glCreateProgram", c_uint)()
    gl("glAttachShader", None, c_uint, c_uint)(p, vs)
    gl("glAttachShader", None, c_uint, c_uint)(p, fs)
    gl("glLinkProgram", None, c_uint)(p)
    ok = c_int()
    gl("glGetProgramiv", None, c_uint, c_uint, POINTER(c_int))(p, 0x8B82, byref(ok))
    ln = c_int()
    gl("glGetProgramiv", None, c_uint, c_uint, POINTER(c_int))(p, 0x8B84, byref(ln))
    log = C.create_string_buffer(max(ln.value, 1))
    gl("glGetProgramInfoLog", None, c_uint, c_int, POINTER(c_int), c_char_p)(p, ln.value, None, log)
    return p, bool(ok.value), log.value.decode(errors="replace")
