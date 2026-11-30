"""Host reference framing only. NOT MCU firmware or a safety controller."""
import binascii,json,struct
H=struct.Struct('<BBBBQQIHH')
MAX_PAYLOAD=128
def cobs_encode(data):
    out=bytearray([0]);start=0;code=1
    for b in data:
        if b==0:
            out[start]=code;start=len(out);out.append(0);code=1
        else:
            out.append(b);code+=1
            if code==255:
                out[start]=code;start=len(out);out.append(0);code=1
    out[start]=code
    return bytes(out)
def cobs_decode(data):
    out=bytearray();i=0
    while i<len(data):
        code=data[i];i+=1
        if not code or i+code-1>len(data):raise ValueError('COBS')
        out.extend(data[i:i+code-1]);i+=code-1
        if code!=255 and i<len(data):out.append(0)
    return bytes(out)
def encode(opcode,payload,boot=1,session=2,seq=1,lease=250,kind=0):
    p=json.dumps(payload,separators=(',',':'),sort_keys=True,allow_nan=False).encode('utf-8')
    if len(p)>MAX_PAYLOAD or not isinstance(payload,dict):raise ValueError('PAYLOAD')
    data=H.pack(1,kind,opcode,0,boot,session,seq,lease,len(p))+p
    return cobs_encode(data+struct.pack('<H',binascii.crc_hqx(data,0xffff)))+b'\0'
def pairs(items):
    d={}
    for k,v in items:
        if k in d:raise ValueError('DUPLICATE_JSON_KEY')
        d[k]=v
    return d
def decode(frame):
    if not frame.endswith(b'\0') or len(frame)>160:raise ValueError('FRAME')
    data=cobs_decode(frame[:-1])
    if len(data)<H.size+2:raise ValueError('LENGTH')
    if binascii.crc_hqx(data[:-2],0xffff)!=struct.unpack('<H',data[-2:])[0]:raise ValueError('CRC')
    version,kind,op,flags,boot,session,seq,lease,n=H.unpack(data[:H.size])
    if version!=1 or flags or kind>3:raise ValueError('VERSION_FLAGS_KIND')
    if n>MAX_PAYLOAD or len(data)!=H.size+n+2:raise ValueError('LENGTH')
    if lease>250:raise ValueError('LEASE')
    def bad_constant(x):raise ValueError('NONFINITE')
    p=json.loads(data[H.size:-2],object_pairs_hook=pairs,parse_constant=bad_constant)
    if not isinstance(p,dict):raise ValueError('JSON_OBJECT')
    return dict(version=version,kind=kind,opcode=op,boot=boot,session=session,sequence=seq,lease_ms=lease,payload=p)
def self_test():
    assert H.size==28
    assert binascii.crc_hqx(b'123456789',0xffff)==0x29b1
    for d in [b'',b'\0',bytes(range(256)),b'x'*300,b'\0'*158]:assert cobs_decode(cobs_encode(d))==d
    f=encode(0x11,{'x_um':100000,'v_um_s':25000,'a_um_s2':100000})
    assert decode(f)['payload']['x_um']==100000
    maximum=encode(1,{'x':'z'*120})
    assert len(maximum)<=160 and decode(maximum)['payload']['x']=='z'*120
    def raw_frame(p,**kwargs):
        data=H.pack(kwargs.get('version',1),0,1,0,1,2,1,250,kwargs.get('size',len(p)))+p
        return cobs_encode(data+struct.pack('<H',binascii.crc_hqx(data,0xffff)))+b'\0'
    for invalid in [raw_frame(b'{"x":1,"x":2}'),raw_frame(b'{}',version=2),raw_frame(b'{}',size=9),raw_frame(b'{"x":NaN}')]:
        try:decode(invalid);raise AssertionError('invalid frame accepted')
        except ValueError:pass
    corrupted=bytearray(cobs_decode(f[:-1]));corrupted[-3]^=1
    try:decode(cobs_encode(corrupted)+b'\0');raise AssertionError('bad CRC accepted')
    except ValueError:pass
    try:decode(f[:-1]);raise AssertionError('missing delimiter accepted')
    except ValueError:pass
    try:encode(1,{'x':'z'*129});raise AssertionError('oversize accepted')
    except ValueError:pass
    return {'crc_check':'29B1','header_bytes':H.size,'max_frame_bytes':160,'example_move_hex':f.hex(),'checks':'CRC known answer; COBS zeros/254 boundary; maxpayload roundtrip; CRC/delimiter/size/version/duplicate-key/nonfinite rejection','scope':'HOST_CODEC_ONLY; sequence/state/lease authority and HIL NOT IMPLEMENTED'}
if __name__=='__main__':
    from pathlib import Path
    r=self_test();p=Path(__file__).resolve().parents[1]/'verification';p.mkdir(exist_ok=True)
    (p/'protocol-reference-checks.json').write_text(json.dumps(r,indent=2),encoding='utf-8');print(json.dumps(r))
