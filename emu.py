#!/usr/bin/env python3
"""EmuPico8 - emulador minimo de cartuchos .p8 do PICO-8.
Requer: Python 3 e  pip install pillow lupa numpy sounddevice
Uso:    python emu.py [cartucho.p8] [--scale N] [--mute]
Teclas: setas | Z/C/N = O | X/V/M = X | Enter/P = menu | F5 = reiniciar | Esc = sair
Audio: sintetizador de sfx/musica (precisa de numpy e sounddevice). Sem suporte a fillp, clip e tline.
"""
import sys, os, re, math, time, json, random
from PIL import Image, ImageDraw
from lupa import LuaRuntime

PAL = ['000000', '1D2B53', '7E2553', '008751', 'AB5236', '5F574F', 'C2C3C7', 'FFF1E8',
       'FF004D', 'FFA300', 'FFEC27', '00E436', '29ADFF', '83769C', 'FF77A8', 'FFCCAA']
PAL += ['291814', '111D35', '422136', '125359', '742F29', '49333B', 'A28879', 'F3EF7D',
        'BE1250', 'FF6C24', 'A8E72E', '00B543', '065AB5', '754665', 'FF6E59', 'FF9D81']  # paleta secreta 128-143
RGB = [tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for h in PAL]
PCM_SR = 5512.5          # canal PCM do PICO-8 (serial 0x808), 8 bits sem sinal

# ---------------------------------------------------------------- fonte 3x5
_F = {
 'a': '.#./#.#/###/#.#/#.#', 'b': '##./#.#/##./#.#/##.', 'c': '.##/#../#../#../.##',
 'd': '##./#.#/#.#/#.#/##.', 'e': '###/#../##./#../###', 'f': '###/#../##./#../#..',
 'g': '.##/#../#.#/#.#/.##', 'h': '#.#/#.#/###/#.#/#.#', 'i': '###/.#./.#./.#./###',
 'j': '..#/..#/..#/#.#/.#.', 'k': '#.#/#.#/##./#.#/#.#', 'l': '#../#../#../#../###',
 'm': '#.#/###/###/#.#/#.#', 'n': '##./#.#/#.#/#.#/#.#', 'o': '.#./#.#/#.#/#.#/.#.',
 'p': '##./#.#/##./#../#..', 'q': '.#./#.#/#.#/###/.##', 'r': '##./#.#/##./#.#/#.#',
 's': '.##/#../.#./..#/##.', 't': '###/.#./.#./.#./.#.', 'u': '#.#/#.#/#.#/#.#/###',
 'v': '#.#/#.#/#.#/#.#/.#.', 'w': '#.#/#.#/###/###/#.#', 'x': '#.#/#.#/.#./#.#/#.#',
 'y': '#.#/#.#/.#./.#./.#.', 'z': '###/..#/.#./#../###',
 '0': '###/#.#/#.#/#.#/###', '1': '.#./##./.#./.#./###', '2': '##./..#/.#./#../###',
 '3': '##./..#/.#./..#/##.', '4': '#.#/#.#/###/..#/..#', '5': '###/#../##./..#/##.',
 '6': '.##/#../###/#.#/###', '7': '###/..#/.#./.#./.#.', '8': '###/#.#/###/#.#/###',
 '9': '###/#.#/###/..#/##.',
 '.': '.../.../.../.../.#.', ',': '.../.../.../.#./#..', ':': '.../.#./.../.#./...',
 ';': '.../.#./.../.#./#..', '!': '.#./.#./.#./.../.#.', '?': '##./..#/.#./.../.#.',
 '(': '.#./#../#../#../.#.', ')': '.#./..#/..#/..#/.#.', '-': '.../.../###/.../...',
 '+': '.../.#./###/.#./...', '=': '.../###/.../###/...', '/': '..#/..#/.#./#../#..',
 '>': '#../.#./..#/.#./#..', '<': '..#/.#./#../.#./..#', '_': '.../.../.../.../###',
 '%': '#.#/..#/.#./#../#.#', '*': '.../#.#/.#./#.#/...', "'": '.#./.#./.../.../...',
 '"': '#.#/#.#/.../.../...', '[': '##./#../#../#../##.', ']': '.##/..#/..#/..#/.##',
 '#': '#.#/###/#.#/###/#.#', '&': '.#./#.#/.#./#.#/.##', '@': '.#./#.#/###/#../.##',
 '|': '.#./.#./.#./.#./.#.', '~': '.../.##/##./.../...', '^': '.#./#.#/.../.../...',
 '$': '.##/##./.#./.##/##.', '{': '.##/.#./##./.#./.##', '}': '##./.#./.##/.#./##.',
 '\\': '#../#../.#./..#/..#', '`': '#../.#./.../.../...',
}
FONT = {k: [[c == '#' for c in row] for row in v.split('/')] for k, v in _F.items()}
# glifos especiais (7x5): botoes e setas
GLYPHS = {
    139: ('..###..', '.##.##.', '##..###', '.##.##.', '..###..'),  # esquerda
    145: ('..###..', '.##.##.', '###..##', '.##.##.', '..###..'),  # direita
    148: ('.#####.', '###.###', '##...##', '#######', '.#####.'),  # cima
    131: ('.#####.', '##...##', '###.###', '#######', '.#####.'),  # baixo
    142: ('.#####.', '##...##', '##.#.##', '##...##', '.#####.'),  # o
    151: ('.#####.', '##.#.##', '###.###', '##.#.##', '.#####.'),  # x
}


# ---------------------------------------------------------------- tradutor p8 -> lua
_OPS = ['>>>=', '<<>=', '>><=', '^^=', '...', '..=', '>>>', '<<>', '>><', '..', '==', '~=', '!=', '<=', '>=', '+=', '-=',
        '*=', '/=', '%=', '\\=', '|=', '&=', '^=', '^^', '<<', '>>']
_NUM = re.compile(r'0[xX][0-9a-fA-F]*\.?[0-9a-fA-F]*|0[bB][01]+\.?[01]*|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?')
_NAME = re.compile(r'[A-Za-z_][A-Za-z_0-9]*')
_VALID_ESC = set('abfnrtv\\"\'0123456789xzu\n')
COMP = {'+=': '+', '-=': '-', '*=': '*', '/=': '/', '%=': '%', '..=': '..', '^=': '^', '|=': '|', '&=': '&',
        '\\=': '//', '^^=': '~'}
BIN = {'+', '-', '*', '/', '%', '^', '..', '==', '~=', '<', '>', '<=', '>=', 'and', 'or', '&', '|', '~', '<<', '>>', '//'}
UNARY = {'-', 'not', '#', '~'}


def tokenize(src):
    toks, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c in ' \t\r\n':
            j = i
            while j < n and src[j] in ' \t\r\n': j += 1
            toks.append(('ws', src[i:j])); i = j
        elif src.startswith('--', i) or src.startswith('//', i):
            m = re.match(r'--\[(=*)\[', src[i:])
            if m:
                close = ']' + m.group(1) + ']'
                j = src.find(close, i)
                j = n if j < 0 else j + len(close)
            else:
                j = src.find('\n', i)
                j = n if j < 0 else j
            toks.append(('comment', src[i:j])); i = j
        elif c in '"\'':
            j, out = i + 1, [c]
            while j < n and src[j] != c:
                if src[j] == '\\' and j + 1 < n:
                    if src[j + 1] in _VALID_ESC:
                        out.append(src[j:j + 2])
                    else:
                        out.append('\\\\' + src[j + 1])
                    j += 2
                else:
                    out.append(src[j]); j += 1
            out.append(c)
            toks.append(('str', ''.join(out))); i = j + 1
        elif src.startswith('[[', i) or src.startswith('[=', i) and re.match(r'\[=*\[', src[i:]):
            m = re.match(r'\[(=*)\[', src[i:])
            close = ']' + m.group(1) + ']'
            j = src.find(close, i)
            j = n if j < 0 else j + len(close)
            toks.append(('str', src[i:j])); i = j
        else:
            m = _NUM.match(src, i) if (c.isdigit() or (c == '.' and i + 1 < n and src[i + 1].isdigit())) else None
            if m:
                t = m.group(0)
                if t[:2] in ('0b', '0B'):
                    a, _, b = t[2:].partition('.')
                    v = int(a, 2) + (int(b, 2) / 2 ** len(b) if b else 0)
                    t = repr(float(v)) if b else str(v)
                toks.append(('num', t)); i = m.end()
                continue
            m = _NAME.match(src, i)
            if m:
                toks.append(('name', m.group(0))); i = m.end(); continue
            for op in _OPS:
                if src.startswith(op, i):
                    toks.append(('op', op)); i += len(op); break
            else:
                toks.append(('op', c)); i += 1
    return toks


def _prev(toks, j):
    j -= 1
    while j >= 0 and toks[j][0] in ('ws', 'comment'): j -= 1
    return j


def _match_open(toks, j):
    d = 0
    while j >= 0:
        t = toks[j][1]
        if toks[j][0] == 'op':
            if t in (')', ']', '}'): d += 1
            elif t in ('(', '[', '{'):
                d -= 1
                if d == 0: return j
        j -= 1
    return 0


def p8_to_lua(src):
    toks = tokenize(src)
    for i, (k, t) in enumerate(toks):
        if k == 'op':
            if t == '!=': toks[i] = ('op', '~=')
            elif t == '\\': toks[i] = ('op', '//')
            elif t == '^^': toks[i] = ('op', '~')
    i = 0
    while i < len(toks):
        k, t = toks[i]
        if k == 'op' and t in COMP:
            j = _prev(toks, i)
            end_l = j
            while True:
                tt = toks[j][1]
                if toks[j][0] == 'name':
                    p = _prev(toks, j)
                    if p >= 0 and toks[p][1] in ('.', ':'):
                        j = _prev(toks, p); continue
                    start = j; break
                elif tt in (')', ']'):
                    o = _match_open(toks, j)
                    p = _prev(toks, o)
                    if p >= 0 and (toks[p][0] == 'name' or toks[p][1] in (')', ']')) and toks[p][1] not in ('and', 'or', 'not', 'then', 'do', 'else', 'return'):
                        j = p; continue
                    start = o; break
                else:
                    start = j; break
            lhs = ''.join(x[1] for x in toks[start:end_l + 1])
            # rhs
            k2, depth, expect = i + 1, 0, True
            while k2 < len(toks):
                kind, text = toks[k2]
                if kind in ('ws', 'comment'):
                    if '\n' in text and depth == 0 and not expect: break
                    k2 += 1; continue
                if depth > 0:
                    if kind == 'op' and text in ('(', '[', '{'): depth += 1
                    elif kind == 'op' and text in (')', ']', '}'):
                        depth -= 1
                        if depth == 0: expect = False
                    k2 += 1; continue
                if expect:
                    if text in UNARY and kind in ('op', 'name'): k2 += 1; continue
                    if kind == 'op' and text in ('(', '[', '{'): depth += 1; k2 += 1; continue
                    if kind in ('num', 'str') or (kind == 'name' and text not in ('end', 'else', 'elseif', 'then', 'do', 'until')):
                        expect = False; k2 += 1; continue
                    break
                else:
                    if text in BIN: expect = True; k2 += 1; continue
                    if kind == 'op' and text in ('.', ':'): expect = True; k2 += 1; continue
                    if kind == 'op' and text in ('(', '[', '{'): depth += 1; k2 += 1; continue
                    break
            r = k2
            while toks[r - 1][0] in ('ws', 'comment'): r -= 1
            rhs = ''.join(x[1] for x in toks[i + 1:r]).strip()
            new = [('code', '%s = %s %s (%s)' % (lhs, lhs, COMP[t], rhs))]
            toks[start:r] = new
            i = start + 1
            continue
        i += 1
    return ''.join(t for _, t in toks)


# ---------------------------------------------------------------- cartucho
def load_cart(path):
    sec, data = None, {'lua': [], 'gfx': [], 'gff': [], 'map': []}
    for line in open(path, encoding='utf8', errors='replace').read().split('\n'):
        line = line.rstrip('\r')
        m = re.match(r'^__(\w+)__$', line)
        if m:
            sec = m.group(1); data.setdefault(sec, []); continue
        if sec: data[sec].append(line)
    return data


PRELUDE = r'''
function flr(x) return math.floor(x) end
function ceil(x) return math.ceil(x) end
function sgn(x) if x<0 then return -1 end return 1 end
function abs(x) return math.abs(x) end
function max(a,b) if b==nil then b=0 end if a>b then return a end return b end
function min(a,b) if b==nil then b=0 end if a<b then return a end return b end
function mid(a,b,c) if a>b then a,b=b,a end if b>c then b=c end if a>b then b=a end return b end
function sqrt(x) return math.sqrt(x) end
function sin(x) return -math.sin(x*6.283185307179586) end
function cos(x) return math.cos(x*6.283185307179586) end
function atan2(dx,dy) return (math.atan(-dy,dx)/6.283185307179586)%1 end
function rnd(x)
  if type(x)=="table" then return x[math.random(1,#x)] end
  return math.random()*(x or 1)
end
function srand(x) math.randomseed(math.floor(x)) end
function shl(a,b) return a*2^b end
function shr(a,b) return math.floor(a/2^b) end
function band(a,b) return math.floor(a)&math.floor(b) end
function bor(a,b) return math.floor(a)|math.floor(b) end
function bxor(a,b) return math.floor(a)~math.floor(b) end
function bnot(a) return ~math.floor(a) end
function tostr(x)
  if type(x)=="number" then
    if x==math.floor(x) then return string.format("%d",x) end
    local s=string.format("%.4f",x) s=s:gsub("0+$","") return s
  end
  return tostring(x)
end
function tonum(x) if type(x)=="number" then return x end return tonumber(x) end
function sub(s,a,b)
  s=tostr(s) a=math.floor(a or 1) if b then b=math.floor(b) end
  return string.sub(s,a,b)
end
function chr(n) return string.char(n) end
function ord(s,i) return string.byte(s,i or 1) end
function add(t,v) t[#t+1]=v return v end
function del(t,v) for i=1,#t do if t[i]==v then table.remove(t,i) return v end end end
function deli(t,i) return table.remove(t,i) end
function count(t) return #t end
unpack=table.unpack
function all(t)
  local c={} for i=1,#t do c[i]=t[i] end
  local i=0
  return function() i=i+1 return c[i] end
end
function foreach(t,f) for v in all(t) do f(v) end end
function split(s,sep,conv)
  if conv==nil then conv=true end
  sep=sep or ","
  s=tostr(s)
  local out={}
  if type(sep)=="number" then
    for i=1,#s,sep do out[#out+1]=string.sub(s,i,i+sep-1) end
  else
    local i=1
    while true do
      local j=string.find(s,sep,i,true)
      if j then out[#out+1]=string.sub(s,i,j-1) i=j+#sep
      else out[#out+1]=string.sub(s,i) break end
    end
  end
  if conv then for i=1,#out do local n=tonumber(out[i]) if n then out[i]=n end end end
  return out
end
function t() return __frames/60 end
time=t
'''


# ---------------------------------------------------------------- audio
SR = 22050


def parse_sfx(lines):
    out = []
    for ln in lines[:64]:
        ln = ln.strip()
        if len(ln) < 168:
            out.append(None); continue
        spd = int(ln[2:4], 16) or 1
        ls, le = int(ln[4:6], 16), int(ln[6:8], 16)
        notes = []
        for i in range(32):
            n = ln[8 + i * 5: 13 + i * 5]
            notes.append((int(n[0:2], 16), int(n[2], 16) & 7, int(n[3], 16), int(n[4], 16)))
        out.append({'spd': spd, 'ls': ls, 'le': le, 'n': notes})
    return out


def parse_music(lines):
    out = []
    for ln in lines[:64]:
        try:
            f = int(ln[0:2], 16); ids = [int(ln[3 + i * 2: 5 + i * 2], 16) for i in range(4)]
        except Exception:
            f, ids = 0, [0x41, 0x42, 0x43, 0x44]
        out.append((f, [None if i & 0x40 else i & 0x3f for i in ids]))
    return out


class Chan:
    def __init__(self):
        self.sfx = None; self.i = 0; self.o = 0; self.ph = 0.0; self.pp = 0; self.seed = 0

    def start(self, sfx, off=0):
        self.sfx, self.i, self.o, self.ph, self.pp = sfx, int(off), 0, 0.0, 0


class Audio:
    def __init__(self, sfx, music, stream=True):
        import numpy as np, threading
        self.np = np
        self.sfx, self.music = parse_sfx(sfx), parse_music(music)
        self.ch = [Chan() for _ in range(8)]     # 0-3 musica, 4-7 sfx
        self.mpat, self.mleft, self.lock = None, 0, threading.Lock()
        self.rng = np.random.default_rng(1)
        self.noise = self.rng.uniform(-1, 1, 4096)
        self.pcm = np.zeros(0, dtype=np.float32)   # ja reamostrado para SR (x4)
        self.pcm_last = 0.0
        self.stream = None
        if stream:
            import sounddevice as sd
            self.stream = sd.OutputStream(samplerate=SR, channels=1, dtype='int16', blocksize=512, callback=self._cb)
            self.stream.start()

    def close(self):
        if self.stream: self.stream.stop(); self.stream.close()

    def push_pcm(self, data):
        np = self.np
        x = (np.asarray(data, dtype=np.float32) - 128) / 128.0
        with self.lock:
            # interpolacao linear 5512 -> 22050 (repetir amostras soa aspero/metalico)
            r = int(SR / PCM_SR)
            xx = np.concatenate([[self.pcm_last], x])
            up = np.interp(np.arange(1, len(x) * r + 1) / r, np.arange(len(xx)), xx).astype(np.float32)
            self.pcm_last = float(x[-1]) if len(x) else self.pcm_last
            self.pcm = np.concatenate([self.pcm, up])[-int(SR):]

    def pcm_left(self):
        return len(self.pcm) / (SR / PCM_SR)

    # ---- comandos (thread principal)
    def play_sfx(self, n, ch=-1, off=0):
        with self.lock:
            if n == -1:
                for c in (self.ch[4:] if ch < 0 else [self.ch[ch]]): c.sfx = None
                return
            if n < 0 or n >= 64 or self.sfx[n] is None: return
            if 0 <= ch < 8: c = self.ch[ch]
            else:
                free = [c for c in self.ch[4:] if c.sfx is None]
                c = free[0] if free else self.ch[4 + (sum(1 for _ in self.ch[4:]) and min(range(4), key=lambda k: self.ch[4 + k].i))]
            c.start(self.sfx[n], off)

    def play_music(self, n):
        with self.lock:
            if n < 0:
                self.mpat = None
                for c in self.ch[:4]: c.sfx = None
                return
            self._pattern(n)

    def _pattern(self, n):
        n %= 64
        self.mpat = n
        flags, ids = self.music[n]
        master = None
        for k in range(4):
            sf = self.sfx[ids[k]] if ids[k] is not None else None
            self.ch[k].start(sf) if sf else setattr(self.ch[k], 'sfx', None)
            if sf and master is None and not sf['le'] > sf['ls']: master = sf
            if sf and master is None: master = sf
        self.mleft = (master['spd'] * 183 * 32) if master else 0
        if not master: self.mpat = None

    def _next_pattern(self):
        flags, _ = self.music[self.mpat]
        if flags & 4: self.mpat = None; return
        if flags & 2:
            n = self.mpat
            while n > 0 and not (self.music[n][0] & 1): n -= 1
            self._pattern(n)
        else:
            self._pattern(self.mpat + 1)

    # ---- sintese
    def _wave(self, w, p):
        np = self.np
        if w == 0: return 1 - 4 * np.abs(p - .5) * 1.0 - 0 if False else (np.abs(p * 4 - 2) - 1)
        if w == 1: return np.where(p < .875, p / .875 * 2 - 1, (1 - p) / .125 * 2 - 1) * .8
        if w == 2: return (p * 2 - 1) * .7
        if w == 3: return np.where(p < .5, .55, -.55)
        if w == 4: return np.where(p < .31, .55, -.55)
        if w == 5: return (np.abs(p * 4 - 2) - 1) * .5 + (np.abs(((p * 2) % 1) * 4 - 2) - 1) * .4
        if w == 6: return None
        return (np.abs(p * 4 - 2) - 1) * .5 + (np.abs(((p * 1.01) % 1) * 4 - 2) - 1) * .5

    def _render_chan(self, c, n):
        np = self.np
        out = np.zeros(n, dtype=np.float32)
        if c.sfx is None: return out
        sf = c.sfx; ns = sf['spd'] * 183
        pos = 0
        while pos < n and c.sfx is not None:
            if c.i >= 32:
                if sf['le'] > sf['ls']: c.i = sf['ls']
                else: c.sfx = None; break
            if sf['le'] > sf['ls'] and c.i >= sf['le']: c.i = sf['ls']
            pitch, w, vol, fx = sf['n'][c.i]
            m = min(n - pos, ns - c.o)
            k = c.o + np.arange(m)
            t = k / ns
            pit = np.full(m, float(pitch))
            if fx == 1 and c.pp: pit = c.pp + (pitch - c.pp) * t
            elif fx == 2: pit = pitch + .5 * np.sin(2 * np.pi * 7.5 * k / SR)
            elif fx in (6, 7):
                base = c.i & ~3
                step = ns / (4 if fx == 6 else 2)
                idx = (np.floor(k / step) % 4).astype(int)
                pit = np.array([sf['n'][base + j][0] for j in range(4)], dtype=float)[idx]
            freq = 65.406 * 2 ** ((pit - 24) / 12)
            if fx == 3: freq = freq * (1 - t)
            env = np.ones(m)
            if fx == 4: env = t
            elif fx == 5: env = 1 - t
            amp = vol / 7 * .28 * env
            ph = c.ph + np.cumsum(freq / SR)
            if w == 6:
                idx = (np.floor(ph * 2) % 4096).astype(int)
                sig = self.noise[idx] * .8
            else:
                sig = self._wave(w, ph % 1)
            c.ph = float(ph[-1]) % 1000
            if vol > 0: out[pos:pos + m] = sig * amp
            pos += m; c.o += m
            if c.o >= ns:
                c.o = 0; c.pp = pitch if vol > 0 else 0; c.i += 1
        return out

    def render(self, n):
        np = self.np
        mix = np.zeros(n, dtype=np.float32)
        with self.lock:
            done = 0
            while done < n:
                chunk = n - done
                if self.mpat is not None: chunk = min(chunk, max(1, self.mleft))
                for k in range(8):
                    if k < 4 and self.mpat is None: continue
                    mix[done:done + chunk] += self._render_chan(self.ch[k], chunk)
                done += chunk
                if self.mpat is not None:
                    self.mleft -= chunk
                    if self.mleft <= 0: self._next_pattern()
            k = min(n, len(self.pcm))
            if k:
                mix[:k] += self.pcm[:k] * 0.9
                self.pcm = self.pcm[k:]
        return np.clip(mix, -1, 1)

    def _cb(self, outdata, frames, time_info, status):
        try:
            outdata[:, 0] = (self.render(frames) * 32000).astype('int16')
        except Exception as e:
            outdata[:] = 0
            print('audio:', e, file=sys.stderr)



class Pico:
    def __init__(self, path, audio=None):
        self.path = os.path.abspath(path)
        self.cart = load_cart(path)
        self.audio = None
        if audio:
            try: self.audio = Audio(self.cart.get('sfx', []), self.cart.get('music', []))
            except Exception as e: print('sem audio:', e, file=sys.stderr)
        self.frames = 0
        self.mem = {}
        self.pcm_virtual = 0.0     # fila PCM simulada (sem audio)
        self.scan, self.scan_tap = set(), set()   # teclado cru (stat(28,scancode sdl))
        self.pcm_log = None        # lista -> registra todo o PCM enviado (testes)
        self.menu = []
        self.hold = [0] * 6
        self.seen = [False] * 6
        self.down = [False] * 6
        self.src_screen = False
        self.error = None
        self.cursor_xy = (0, 0)
        self.col = 6
        self.cam = (0, 0)
        self.reset_pal()
        self.screen = Image.new('L', (128, 128), 0)
        self.d = ImageDraw.Draw(self.screen)
        self.sheet = Image.new('L', (128, 128), 0)
        for y, line in enumerate(self.cart['gfx'][:128]):
            for x, ch in enumerate(line[:128]):
                self.sheet.putpixel((x, y), int(ch, 16))
        self.flags = [0] * 256
        for i, ch in enumerate(''.join(self.cart['gff'])):
            pass
        g = ''.join(self.cart['gff'])
        for i in range(0, min(len(g), 512), 2):
            self.flags[i // 2] = int(g[i:i + 2], 16)
        self.map = [[0] * 128 for _ in range(64)]
        for y, line in enumerate(self.cart['map'][:32]):
            for x in range(0, min(len(line), 256), 2):
                self.map[y][x // 2] = int(line[x:x + 2], 16)
        self.cache = {}
        self.save_path = self.path + '.sav.json'
        try: self.save = {int(k): v for k, v in json.load(open(self.save_path)).items()}
        except Exception: self.save = {}
        self.setup_lua()

    def close(self):
        if self.audio: self.audio.close(); self.audio = None

    # ----- lua
    def setup_lua(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True, encoding='latin-1')
        L = self.lua
        L.execute(PRELUDE)
        g = L.globals()
        g['__frames'] = 0
        for name in ('cls pset pget line rect rectfill circ circfill oval ovalfill spr sspr map mget mset fget fset sget '
                     'sset print cursor color pal palt camera clip fillp sfx music peek poke memcpy memset cartdata '
                     'dget dset menuitem btn btnp stat printh stop extcmd reload flip serial').split():
            g[name] = getattr(self, 'api_' + name)
        code = '\n'.join(self.cart['lua'])
        self.lua_src = p8_to_lua(code).encode('utf8').decode('latin-1')
        try:
            L.execute(self.lua_src)
        except Exception as e:
            self.error = 'ERRO AO CARREGAR:\n' + str(e)
            print(self.error, file=sys.stderr)
        self.has = lambda n: g[n] is not None
        self.g = g
        self.call('_init')

    def call(self, name):
        if self.error: return
        f = self.g[name]
        if f is None: return
        try:
            f()
        except Exception as e:
            self.error = 'ERRO EM %s:\n%s' % (name, e)
            print(self.error, file=sys.stderr)

    # ----- ciclo
    def set_keys(self, down):
        for i in range(6): self.down[i] = bool(down[i])

    def step(self):
        # em jogos de 30 fps (_update) os botoes so avancam nos quadros de update;
        # um toque entre dois updates nao se perde (como no PICO-8)
        self.frames += 1
        tick = self.g['_update60'] is not None or self.frames % 2 == 0
        for i in range(6):
            self.seen[i] = self.seen[i] or self.down[i]
            if tick:
                self.hold[i] = self.hold[i] + 1 if self.seen[i] else 0
                self.seen[i] = False
        self.pcm_virtual = max(0.0, self.pcm_virtual - PCM_SR / 60)
        self.g['__frames'] = self.frames
        if self.g['_update60'] is not None:
            self.call('_update60')
        elif self.g['_update'] is not None and self.frames % 2 == 0:
            self.call('_update')
            self.scan_tap.clear()
        if self.g['_draw'] is not None and (self.g['_update60'] is not None or self.frames % 2 == 0):
            self.call('_draw')

    def rgb(self, dispal=None):
        im = self.screen.copy()
        flat = []
        for i in range(256):
            flat += RGB[self.dispal[i]] if i < 16 else (0, 0, 0)
        im.putpalette(flat)
        return im.convert('RGB')

    # ----- paleta
    def reset_pal(self):
        self.dpal = list(range(16)) + [0] * 240
        self.dispal = list(range(16))
        self.transp = [True] + [False] * 15
        self.pkey = None

    def pk(self):
        if self.pkey is None:
            self.pkey = (tuple(self.dpal[:16]), tuple(self.transp))
        return self.pkey

    def C(self, c):
        if c is not None: self.col = int(c) % 16
        return self.dpal[self.col]

    def XY(self, x, y):
        return int(math.floor(x - self.cam[0])), int(math.floor(y - self.cam[1]))

    # ----- api grafica
    def api_cls(self, c=0):
        self.d.rectangle([0, 0, 127, 127], fill=int(c) % 16)
        self.cursor_xy = (0, 0)

    def api_camera(self, x=0, y=0): self.cam = (x or 0, y or 0)
    def api_clip(self, *a): pass
    def api_fillp(self, *a): pass
    def api_flip(self): pass
    def api_color(self, c=0): self.col = int(c) % 16

    def api_pset(self, x, y, c=None):
        x, y = self.XY(x, y)
        if 0 <= x < 128 and 0 <= y < 128: self.screen.putpixel((x, y), self.C(c))

    def api_pget(self, x, y):
        x, y = self.XY(x, y)
        return self.screen.getpixel((x, y)) if 0 <= x < 128 and 0 <= y < 128 else 0

    def api_line(self, x0, y0, x1=None, y1=None, c=None):
        if x1 is None: x1, y1 = x0, y0
        a = self.XY(x0, y0); b = self.XY(x1, y1)
        self.d.line([a, b], fill=self.C(c))

    def _box(self, x0, y0, x1, y1):
        x0, y0 = self.XY(x0, y0); x1, y1 = self.XY(x1, y1)
        return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]

    def api_rect(self, x0, y0, x1, y1, c=None): self.d.rectangle(self._box(x0, y0, x1, y1), outline=self.C(c))
    def api_rectfill(self, x0, y0, x1, y1, c=None): self.d.rectangle(self._box(x0, y0, x1, y1), fill=self.C(c))

    def _cbox(self, x, y, r):
        x, y = self.XY(x, y); r = int(max(r, 0))
        return [x - r, y - r, x + r, y + r]

    def api_circ(self, x, y, r=4, c=None):
        b = self._cbox(x, y, r)
        if b[0] == b[2]: self.d.point((b[0], b[1]), fill=self.C(c))
        else: self.d.ellipse(b, outline=self.C(c))

    def api_circfill(self, x, y, r=4, c=None):
        self.d.ellipse(self._cbox(x, y, r), fill=self.C(c))

    def api_oval(self, x0, y0, x1, y1, c=None): self.d.ellipse(self._box(x0, y0, x1, y1), outline=self.C(c))
    def api_ovalfill(self, x0, y0, x1, y1, c=None): self.d.ellipse(self._box(x0, y0, x1, y1), fill=self.C(c))

    def tile(self, sx, sy, sw, sh, fx, fy, from_screen=False):
        sx, sy, sw, sh = int(sx), int(sy), int(sw), int(sh)
        key = None
        if not from_screen:
            key = (sx, sy, sw, sh, fx, fy, self.pk())
            hit = self.cache.get(key)
            if hit: return hit
        src = self.screen if from_screen else self.sheet
        crop = src.crop((sx, sy, sx + sw, sy + sh))
        lut = [self.dpal[i] if i < 16 else 0 for i in range(256)]
        mlut = [(0 if (i < 16 and self.transp[i]) else 255) for i in range(256)]
        img, mask = crop.point(lut), crop.point(mlut)
        if fx: img, mask = img.transpose(Image.FLIP_LEFT_RIGHT), mask.transpose(Image.FLIP_LEFT_RIGHT)
        if fy: img, mask = img.transpose(Image.FLIP_TOP_BOTTOM), mask.transpose(Image.FLIP_TOP_BOTTOM)
        if key:
            if len(self.cache) > 5000: self.cache.clear()
            self.cache[key] = (img, mask)
        return img, mask

    def api_spr(self, n, x, y, w=1, h=1, fx=False, fy=False):
        n = int(n)
        img, mask = self.tile((n % 16) * 8, (n // 16) * 8, int(w * 8), int(h * 8), fx, fy)
        self.screen.paste(img, self.XY(x, y), mask)

    def api_sspr(self, sx, sy, sw, sh, dx, dy, dw=None, dh=None, fx=False, fy=False):
        dw = sw if dw is None else dw; dh = sh if dh is None else dh
        img, mask = self.tile(sx, sy, sw, sh, fx, fy, self.src_screen)
        w2, h2 = int(abs(dw)), int(abs(dh))
        if w2 < 1 or h2 < 1: return
        if (w2, h2) != img.size:
            img, mask = img.resize((w2, h2), Image.NEAREST), mask.resize((w2, h2), Image.NEAREST)
        self.screen.paste(img, self.XY(dx, dy), mask)

    def api_map(self, cx, cy, sx, sy, cw, ch, layer=None):
        for j in range(int(ch)):
            for i in range(int(cw)):
                n = self.map[int(cy) + j][int(cx) + i] if 0 <= int(cy) + j < 64 and 0 <= int(cx) + i < 128 else 0
                if n and (layer is None or self.flags[n] & int(layer) == int(layer)):
                    self.api_spr(n, sx + i * 8, sy + j * 8)

    def api_mget(self, x, y):
        x, y = int(x), int(y)
        return self.map[y][x] if 0 <= y < 64 and 0 <= x < 128 else 0

    def api_mset(self, x, y, v):
        x, y = int(x), int(y)
        if 0 <= y < 64 and 0 <= x < 128: self.map[y][x] = int(v)

    def api_fget(self, n, f=None):
        v = self.flags[int(n) % 256]
        return v if f is None else bool(v & (1 << int(f)))

    def api_fset(self, n, f, v=None):
        if v is None: self.flags[int(n) % 256] = int(f)
        elif v: self.flags[int(n) % 256] |= 1 << int(f)
        else: self.flags[int(n) % 256] &= ~(1 << int(f))

    def api_sget(self, x, y):
        x, y = int(x), int(y)
        return self.sheet.getpixel((x, y)) if 0 <= x < 128 and 0 <= y < 128 else 0

    def api_sset(self, x, y, c=None):
        x, y = int(x), int(y)
        if 0 <= x < 128 and 0 <= y < 128:
            self.sheet.putpixel((x, y), int(self.col if c is None else c) % 16); self.cache.clear()

    def api_print(self, s, x=None, y=None, c=None):
        if s is None: s = 'nil'
        if isinstance(s, bool): s = 'true' if s else 'false'
        elif isinstance(s, (int, float)):
            s = str(int(s)) if s == int(s) else ('%.4f' % s).rstrip('0')
        s = str(s)
        if x is None: x, y = self.cursor_xy
        elif y is None: y = self.cursor_xy[1]
        col = self.C(c)
        px, py = self.XY(x, y)
        ox = px
        for ch in s:
            if ch == '\n':
                px, py = ox, py + 6; continue
            code = ord(ch)
            if code >= 128 or ch in '\x80\x8e\x97':
                for yy, row in enumerate(GLYPHS.get(code, ('.###.', '#####', '#####', '#####', '.###.'))):
                    for xx, v in enumerate(row):
                        if v == '#' and 0 <= px + xx < 128 and 0 <= py + yy < 128: self.screen.putpixel((px + xx, py + yy), col)
                px += 8; continue
            g = FONT.get(ch.lower())
            if g:
                for yy, row in enumerate(g):
                    for xx, v in enumerate(row):
                        if v and 0 <= px + xx < 128 and 0 <= py + yy < 128: self.screen.putpixel((px + xx, py + yy), col)
            px += 4
        self.cursor_xy = (int(ox + self.cam[0]), int(y + 6))
        return px + self.cam[0]

    def api_cursor(self, x=0, y=0, c=None):
        self.cursor_xy = (x, y)
        if c is not None: self.col = int(c) % 16

    def api_pal(self, a=None, b=None, p=0):
        self.pkey = None
        if a is None:
            self.reset_pal(); return
        if not isinstance(a, (int, float)):  # tabela
            p = b or 0
            for k, v in a.items(): self._setpal(int(k), int(v), p)
            return
        if b is None: return
        self._setpal(int(a), int(b), p)

    def _setpal(self, a, b, p):
        a %= 16
        b = 16 + (b - 128) % 16 if b >= 128 else b % 16
        if p == 1: self.dispal[a] = b
        else: self.dpal[a] = b % 16

    def api_palt(self, c=None, t=None):
        self.pkey = None
        if c is None: self.transp = [True] + [False] * 15
        else: self.transp[int(c) % 16] = bool(t)

    # ----- memoria (minima)
    def api_peek(self, a, n=1):
        a = int(a)
        if 0x5f00 <= a < 0x5f10: return self.dpal[a - 0x5f00]
        if 0x6000 <= a < 0x8000:
            o = a - 0x6000; y, x = o // 64, (o % 64) * 2
            return self.screen.getpixel((x, y)) | (self.screen.getpixel((x + 1, y)) << 4)
        return self.mem.get(a, 0)

    def api_poke(self, a, v=0, *rest):
        a, v = int(a), int(v)
        if a == 0x5f54: self.src_screen = (v == 0x60); return
        if 0x6000 <= a < 0x8000:
            o = a - 0x6000; y, x = o // 64, (o % 64) * 2
            self.screen.putpixel((x, y), v & 15); self.screen.putpixel((x + 1, y), (v >> 4) & 15); return
        self.mem[a] = v

    def api_memcpy(self, *a): pass
    def api_memset(self, *a): pass
    def api_reload(self, *a): pass
    def api_extcmd(self, *a): pass
    def api_stop(self, *a): pass
    def api_printh(self, s, *a): print(s)
    def api_sfx(self, n, ch=-1, off=0, ln=0):
        if self.audio: self.audio.play_sfx(int(n), -1 if ch is None else int(ch), int(off or 0))

    def api_music(self, n, fade=0, mask=0):
        if self.audio: self.audio.play_music(int(n))

    def api_stat(self, n, *a):
        n = int(n)
        if n == 108: return int(self.audio.pcm_left() if self.audio else self.pcm_virtual)
        if n == 109: return 512
        if n == 28: return (int(a[0]) in self.scan or int(a[0]) in self.scan_tap) if a else False
        return {7: 60, 8: 60, 1: 0, 0: 0}.get(n, 0)

    def api_serial(self, ch, addr, n=0):
        if int(ch) != 0x808: return 0
        addr, n = int(addr), int(n)
        data = [self.mem.get(addr + i, 0) & 255 for i in range(n)]
        if self.pcm_log is not None: self.pcm_log.extend(data)
        if self.audio: self.audio.push_pcm(data)
        else: self.pcm_virtual = min(2048, self.pcm_virtual + n)
        return n

    # ----- input / save
    def api_btn(self, i=None):
        if i is None: return sum(1 << k for k in range(6) if self.hold[k] > 0)
        return self.hold[int(i)] > 0

    def api_btnp(self, i=None):
        def p(k): h = self.hold[k]; return h == 1 or (h > 15 and (h - 15) % 4 == 0)
        if i is None: return sum(1 << k for k in range(6) if p(k))
        return p(int(i))

    def api_cartdata(self, name): self.cd = name

    def api_dget(self, i): return self.save.get(int(i), 0)

    def api_dset(self, i, v):
        self.save[int(i)] = v
        try: json.dump(self.save, open(self.save_path, 'w'))
        except Exception: pass

    def api_menuitem(self, i, label=None, cb=None):
        self.menu = [m for m in self.menu if m[0] != i]
        if label: self.menu.append((i, label, cb))
        self.menu.sort(key=lambda m: m[0])


# ---------------------------------------------------------------- janela
def run_gui(path, scale, mute=False):
    import tkinter as tk
    from PIL import ImageTk
    root = tk.Tk()
    root.title('EmuPico8 - ' + os.path.basename(path))
    root.resizable(False, False)
    size = 128 * scale
    label = tk.Label(root, bd=0)
    label.pack()
    state = {'pico': Pico(path, not mute), 'tap': set(), 'keys': set(), 'menu': False, 'sel': 0, 'last': time.time(), 'acc': 0.0}
    KEYMAP = {'left': 0, 'right': 1, 'up': 2, 'down': 3, 'z': 4, 'c': 4, 'n': 4, 'x': 5, 'v': 5, 'm': 5}

    def kdown(e):
        k = e.keysym.lower()
        if k in ('return', 'p') and not e.keysym.isupper() or k == 'return':
            state['menu'] = not state['menu']; state['sel'] = 0
        elif k == 'escape': root.destroy()
        elif k == 'f5': restart()
        if len(k) == 1 and 'a' <= k <= 'z':
            state['pico'].scan.add(ord(k) - 93); state['pico'].scan_tap.add(ord(k) - 93)
        if k in KEYMAP:
            state['keys'].add(KEYMAP[k]); state['tap'].add(KEYMAP[k])

    def kup(e):
        k = e.keysym.lower()
        if k in KEYMAP: state['keys'].discard(KEYMAP[k])
        if len(k) == 1 and 'a' <= k <= 'z': state['pico'].scan.discard(ord(k) - 93)

    def restart():
        state['pico'].close()
        state['pico'] = Pico(path, not mute)
        return state['pico']

    root.bind('<KeyPress>', kdown)
    root.bind('<KeyRelease>', kup)
    photo = ImageTk.PhotoImage(Image.new('RGB', (size, size)))
    label.configure(image=photo)

    def draw_menu(img):
        d = ImageDraw.Draw(img)
        p = state['pico']
        items = ['continuar'] + [m[1] for m in p.menu] + ['reiniciar cartucho']
        h = len(items) * 8 + 8
        d.rectangle([14 * scale, 40 * scale, 114 * scale, (40 + h) * scale], fill=(0, 0, 0), outline=(255, 255, 255))
        # texto simples via fonte do emulador
        for n, it in enumerate(items):
            col = (255, 241, 232) if n == state['sel'] else (95, 87, 79)
            for ci, ch in enumerate(('> ' if n == state['sel'] else '  ') + it):
                g = FONT.get(ch.lower())
                if not g: continue
                for yy, row in enumerate(g):
                    for xx, v in enumerate(row):
                        if v:
                            X, Y = (20 + ci * 4 + xx) * scale, (46 + n * 8 + yy) * scale
                            d.rectangle([X, Y, X + scale - 1, Y + scale - 1], fill=col)
        return items

    def tick():
        p = state['pico']
        now = time.time()
        state['acc'] += min(now - state['last'], 0.1)
        state['last'] = now
        steps = 0
        while state['acc'] >= 1 / 60 and steps < 3:
            state['acc'] -= 1 / 60; steps += 1
            down = [i in state['keys'] or i in state['tap'] for i in range(6)]
            state['tap'].clear()
            if state['menu']:
                items = ['continuar'] + [m[1] for m in p.menu] + ['reiniciar cartucho']
                for i in range(6): p.hold[i] = p.hold[i] + 1 if down[i] else 0
                if p.hold[2] == 1: state['sel'] = (state['sel'] - 1) % len(items)
                if p.hold[3] == 1: state['sel'] = (state['sel'] + 1) % len(items)
                if p.hold[4] == 1 or p.hold[5] == 1:
                    n = state['sel']; state['menu'] = False
                    if n == len(items) - 1: p = restart()
                    elif n > 0:
                        cb = p.menu[n - 1][2]
                        if cb:
                            try: cb()
                            except Exception as ex: print(ex, file=sys.stderr)
            else:
                p.set_keys(down)
                p.step()
        img = p.rgb().resize((size, size), Image.NEAREST)
        if p.error:
            d = ImageDraw.Draw(img)
            d.rectangle([0, 0, size, 60], fill=(120, 0, 0))
            d.text((6, 4), p.error[:400], fill=(255, 255, 255))
        if state['menu']: draw_menu(img)
        photo.paste(img)
        root.after(8, tick)

    tick()
    root.mainloop()
    state['pico'].close()


def main():
    args = sys.argv[1:]
    scale = 4
    if '--scale' in args:
        i = args.index('--scale'); scale = int(args[i + 1]); del args[i:i + 2]
    mute = '--mute' in args
    args = [a for a in args if a != '--mute']
    path = args[0] if args else None
    if not path:
        import tkinter as tk
        from tkinter import filedialog
        r0 = tk.Tk()
        r0.withdraw()
        path = filedialog.askopenfilename(title='Abrir cartucho .p8', filetypes=[('PICO-8', '*.p8')])
        r0.destroy()
        if not path: return
    run_gui(path, scale, mute)


if __name__ == '__main__':
    main()
