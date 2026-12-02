"""Lectura de los archivos del juego Dream League Soccer (First Touch): .pak, texturas .ftc, textos .xlc y fuentes .fnt."""
import struct, zlib, io
import zstandard

def read_pak(path_or_bytes):
    """Devuelve {nombre: bytes} de un .pak (cabecera 'KPX'). Funciona con game.pak, text.pak, fe.pak y playerphotos*.pak."""
    d = path_or_bytes if isinstance(path_or_bytes, bytes) else open(path_or_bytes, 'rb').read()
    ndir, cnt, ns = struct.unpack_from('<III', d, 4)
    table = 16 + 20 * ndir                 # tabla de carpetas (20 bytes c/u), después la de archivos (24 bytes c/u)
    names_at = table + 24 * cnt
    names = d[names_at:names_at + ns]
    out = {}
    for k in range(cnt):
        no, us, off, method, _, cs = struct.unpack_from('<6I', d, table + 24 * k)
        name = names[no:names.find(b'\x00', no)].decode('latin1')
        data = d[off:off + (cs if method else us)]
        if method == 1:
            data = zlib.decompress(data)
            while data[:1] == b'\x78':
                try: data = zlib.decompress(data)
                except zlib.error: break
        elif method == 2:
            data = zstandard.ZstdDecompressor().decompress(data, max_output_size=max(us, 1) * 4)
        out[name] = data
    return out

def ftc_image(b):
    """Textura FTC5 -> PIL.Image RGBA."""
    import texture2ddecoder as T
    from PIL import Image
    assert b[:4] == b'FTC5'
    us, _, w, h, fmt, _ = struct.unpack_from('<IIHHHH', b, 4)
    raw = zstandard.ZstdDecompressor().decompress(b[20:], max_output_size=max(us, w * h * 4) + 64)
    pw, ph = (w + 3) // 4 * 4, (h + 3) // 4 * 4
    if fmt == 3:  return Image.frombytes('RGBA', (w, h), raw[:w * h * 4])
    if fmt == 8:  return Image.frombytes('L', (w, h), raw[:w * h]).convert('RGBA')
    if fmt == 33: return Image.frombytes('RGBA', (pw, ph), T.decode_etc2a8(raw[:pw * ph], pw, ph), 'raw', 'BGRA').crop((0, 0, w, h))
    if fmt in (30, 31, 32, 34): return Image.frombytes('RGBA', (pw, ph), T.decode_etc2(raw[:pw * ph // 2], pw, ph), 'raw', 'BGRA').crop((0, 0, w, h))
    raise ValueError(f'formato de textura {fmt} no soportado')

def _strs(b, start, end):
    out, cur = [], []
    for i in range(start, end - 1, 2):
        c = struct.unpack_from('<H', b, i)[0]
        if c == 0: out.append(''.join(cur)); cur = []
        else: cur.append(chr(c) if c < 0xD800 or c > 0xDFFF else '')
    return out

def read_xlc(b, lang=0):
    """Archivo de textos .xlc -> {clave: texto} en el idioma pedido (0 = inglés)."""
    n, key_size = struct.unpack_from('<I', b, 16)[0], struct.unpack_from('<I', b, 24)[0]
    kstart = b.find('TXT_'.encode('utf-16le'))
    langs = [struct.unpack_from('<II', b, 32 + 8 * i) for i in range((kstart - 32) // 8)]
    keys = _strs(b, kstart, kstart + key_size)[:n]
    pos = kstart + key_size
    for size, lid in langs:
        if lid == lang: return dict(zip(keys, _strs(b, pos, pos + size)))
        pos += size
    return {}
