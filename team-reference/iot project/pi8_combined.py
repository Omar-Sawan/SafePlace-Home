"""SafePlace sensor and read-only RFID demo. No actuator commands."""
import asyncio, getpass, json, math, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path


NODE = "raspberrypi8-v2"
URL = "wss://YOUR-SAFEPLACE-DOMAIN/ws/pi"
FILE = Path.home() / "safeplace-pi/demo-data/hardware/latest.json"

def frame(d, power, previous=None):
    stamp = datetime.fromisoformat(d["timestamp"])
    if d["source"] != "hardware" or d["device_id"] != "safeplace-01":
        raise ValueError("Unexpected sensor source")
    if abs((datetime.now(timezone.utc)-stamp).total_seconds()) > 8 or (previous and stamp <= previous):
        raise ValueError("Stale or repeated snapshot. Check sensor service and Pi clock")
    axes = d["acceleration_g"]
    def valid(v):
        return type(v) in (int,float) and math.isfinite(v)
    if d["accelerometer_ok"] is not True or not isinstance(axes,list) or len(axes)!=3 or not all(map(valid,axes)):
        raise ValueError("No valid accelerometer sample")
    xyz = dict(zip("xyz",axes))
    vib = d.get("vibration_rms_g")
    tilt = d.get("tilt_change_deg")
    if not valid(vib) or vib < 0: vib = None
    if not valid(tilt) or d.get("tilt_valid") is not True or d["alarms"]["suspected_earthquake"]: tilt = None
    sensors = dict(gas_adc_v=None,gas_alarm=None,vibration_rms_g=vib,tilt_change_deg=tilt,
                   vibration_alarm=None,tilt_alarm=None)
    legacy = {k:d[k] for k in ("source","device_id","timestamp","seq","schema_version")}
    legacy.update(acceleration_g=xyz,accelerometer_ok=True,vibration_rms_g=vib,tilt_change_deg=tilt,
                  tilt_valid=tilt is not None,gas_sensor_ok=False,gas_adc_v=None,gas_ready=False,gas_alarm_enabled=False)
    peak = d.get("vibration_peak_g")
    legacy["vibration_peak_g"] = peak if valid(peak) and peak >= 0 else None
    if type(d.get("calibration_valid")) is bool:
        legacy["calibration_valid"] = d["calibration_valid"]
    note = "Sensor demo only. Gas and alarms unavailable. Commands ignored. "
    if power != "throttled=0x0": note += "Power warning: "+power+"; readings may be unreliable. "
    note += "XYZ g: "+", ".join(str(round(v,4)) for v in axes)
    return stamp,dict(mode="hardware",measured_at=d["timestamp"],legacy=legacy,sensors=sensors,
                      diagnostics=note,events=[],receipts=[],
                      outputs={k:dict(commissioned=False,state="unknown") for k in ("fan","servo")})


import argparse
opts=argparse.ArgumentParser()
for name in ("rain","flame","pir","dht","online","rain-high","flame-high"):
    opts.add_argument("--"+name,action="store_true")
opts.add_argument('--folder',type=Path,default=FILE)
args=opts.parse_args()
FILE=args.folder/'latest.json' if args.folder.is_dir() else args.folder
inputs={}
dht=None
def setup():
    global dht
    if args.rain or args.flame or args.pir:
        import lgpio
        h=lgpio.gpiochip_open(0)
        for enabled,key,pin,high in [(args.rain,"water_detected",23,args.rain_high),(args.flame,"possible_flame",24,args.flame_high),(args.pir,"motion_detected",25,True)]:
            if enabled:
                lgpio.gpio_claim_input(h,pin)
                inputs[key]=(h,pin,high)
    if args.dht:
        import adafruit_dht, board
        try: dht=adafruit_dht.DHT11(board.D4,use_pulseio=True)
        except RuntimeError as e: print("DHT offline for this run:",e)

def extras():
    values={}
    for k,(h,pin,high) in inputs.items():
        import lgpio
        bit=lgpio.gpio_read(h,pin)
        values[k]=(bit==int(high)) if bit in (0,1) else None
        print("GPIO",pin,"raw",bit,k,values[k],flush=True)
    if dht:
        try:
            t,r=dht.temperature,dht.humidity
            if t is None or r is None or not (0<=t<=50 and 0<=r<=100): raise RuntimeError("Invalid sample")
            values.update(temperature_c=t,humidity_pct=r)
            print(t,"C",r,"% RH",flush=True)
        except RuntimeError as e:
            print("DHT unavailable:",e,flush=True)
            values.update(temperature_c=None,humidity_pct=None)
    return values

def sample(prev=None):
    power = subprocess.check_output(["vcgencmd","get_throttled"],text=True,timeout=5).strip()
    ts,p = frame(json.loads(FILE.read_text()),power,prev)
    p["sensors"].update(extras())
    print(p["measured_at"],p["diagnostics"],"Vibration g:",p["sensors"]["vibration_rms_g"],
          "Tilt deg:",p["sensors"]["tilt_change_deg"],flush=True)
    return ts,p


import hashlib, uuid
reader=None
pending=[]
last={}
def scan():
    status,_=reader.MFRC522_Request(reader.PICC_REQIDL)
    if status!=reader.MI_OK: return
    status,data=reader.MFRC522_Anticoll()
    if status!=reader.MI_OK or len(data)!=5: return
    uid=int.from_bytes(bytes(data),"big")
    key=hashlib.sha256(str(uid).encode()).hexdigest()
    now=asyncio.get_running_loop().time()
    if now-last.get(key,-100)<10: return
    last[key]=now
    pending.append(dict(id=uuid.uuid4().hex,timestamp=datetime.now(timezone.utc).isoformat(),
        type="access",mode="hardware",tag_hash=key,authorized=False,
        message="RFID demo scan only. No access granted."))
    print("RFID scan queued:",key[:8],flush=True)

async def main():
    global reader
    import RPi.GPIO as GPIO
    from mfrc522 import MFRC522
    reader=MFRC522(bus=0,device=0,pin_mode=GPIO.BOARD,pin_rst=12)
    if reader.Read_MFRC522(0x37) in (0,255): raise RuntimeError("Check RFID connection")

    setup()
    if not args.online:
        for _ in range(30):
            extras()
            for _ in range(15):
                scan()
                await asyncio.sleep(.16)
            pending.clear()
        return
    prev,_ = sample()
    await asyncio.sleep(3)
    prev,_ = sample(prev)

    token = getpass.getpass("Private Pi token for "+NODE+" (hidden): ").strip()
    if len(token)<=8: raise ValueError("Use the private node token")
    from websockets.asyncio.client import connect
    async with connect(URL,open_timeout=15,max_size=64000) as ws:
        await ws.send(json.dumps(dict(node_id=NODE,token=token)))
        await asyncio.sleep(2)
        while True:
            prev,p = sample(prev)
            p["events"]=pending.copy()
            await ws.send(json.dumps(p,allow_nan=False))
            reply = json.loads(await asyncio.wait_for(ws.recv(),15))
            if not isinstance(reply,dict) or "rule" not in reply or reply.get("error"):
                raise ValueError("Dashboard did not acknowledge the frame")
            print("Dashboard replied. Commands ignored.",flush=True)
            pending.clear()
            until=asyncio.get_running_loop().time()+5
            while asyncio.get_running_loop().time()<until:
                scan()
                await asyncio.sleep(.15)

if __name__=="__main__":
    try: asyncio.run(main())
    except KeyboardInterrupt: pass
    except Exception as exc: sys.exit("Stopped: "+type(exc).__name__+" "+str(exc))

    finally:
        if reader:
            import RPi.GPIO as GPIO
            reader.spi.close()
            GPIO.cleanup(12)
        if dht: dht.exit()
