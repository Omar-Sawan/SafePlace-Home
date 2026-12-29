"""Actual Pi agent with in-memory GPIO/DHT/RFID drivers, not physical hardware."""
import asyncio
import json
import os
import sys
import types
from pathlib import Path

WORK = Path(__file__).resolve().parent
config_file = Path(sys.argv[1])
config = json.loads(config_file.read_text())
signals_file = config_file.parent / 'signals.json'
outputs_file = config_file.parent / 'outputs.json'
outputs = {'fan': False, 'servo_angle': None, 'operations': []}


def signals():
    return json.loads(signals_file.read_text())


def record(key, value):
    outputs[key] = value
    outputs['operations'].append({'output': key, 'value': value})
    temporary = outputs_file.with_suffix('.next')
    temporary.write_text(json.dumps(outputs))
    os.replace(temporary, outputs_file)


class Output:
    def __init__(self, pin, **kw):
        self.key = {18: 'fan', 17: 'led', 27: 'buzzer'}[pin]
        self.value = False
        record(self.key, False)

    def on(self):
        self.value = True
        record(self.key, True)

    def off(self):
        self.value = False
        record(self.key, False)


class Input:
    def __init__(self, pin, **kw):
        self.key = {5: 'motion_detected', 6: 'water_detected', 13: 'possible_flame'}[pin]

    @property
    def value(self):
        return signals().get(self.key, False)


class Servo:
    def __init__(self, pin, **kw):
        self._angle = None

    @property
    def angle(self):
        return self._angle

    @angle.setter
    def angle(self, value):
        self._angle = value
        record('servo_angle', value)


class DHT:
    def __init__(self, *args, **kwargs):
        pass

    @property
    def temperature(self):
        return signals().get('temperature_c')

    @property
    def humidity(self):
        return signals().get('humidity_pct')


class RFID:
    def read_no_block(self):
        return signals().get('tag'), ''


gpio = types.ModuleType('gpiozero')
gpio.OutputDevice, gpio.DigitalInputDevice, gpio.AngularServo = Output, Input, Servo
board = types.ModuleType('board')
board.D4 = 4
dht = types.ModuleType('adafruit_dht')
dht.DHT11 = DHT
rfid = types.ModuleType('mfrc522')
rfid.SimpleMFRC522 = RFID
sys.modules.update(gpiozero=gpio, board=board, adafruit_dht=dht, mfrc522=rfid)
sys.path.insert(0, str(WORK / 'snapshot'))
from edge.agent import Agent

record('fan', False)
print('EMULATED GPIO ONLY: isolated Pi agent started.', flush=True)
asyncio.run(Agent(config).run())
