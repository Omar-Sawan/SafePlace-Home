"""Standalone RC522 detection only. No tag writes or network."""
import time
import RPi.GPIO as GPIO
from mfrc522 import MFRC522

def main():
    reader=MFRC522(bus=0,device=0,pin_mode=GPIO.BOARD,pin_rst=12)
    try:
        version=reader.Read_MFRC522(0x37)
        print("Reader version register:",hex(version))
        if version in (0,255):
            raise SystemExit("No reliable reply. Check SPI and wiring with power disconnected.")
        print("Present the card, remove it, then present the fob. Ctrl+C stops.")
        tags={}
        last=None
        while True:
            status,_=reader.MFRC522_Request(reader.PICC_REQIDL)
            if status==reader.MI_OK:
                status,data=reader.MFRC522_Anticoll()
                if status==reader.MI_OK and data:
                    key=tuple(data)
                    if key!=last:
                        print("Detected tag",tags.setdefault(key,len(tags)+1),flush=True)
                        last=key
            else:
                last=None
            time.sleep(.2)
    finally:
        reader.spi.close()
        GPIO.cleanup(12)
if __name__=='__main__':
    try: main()
    except KeyboardInterrupt: pass
