"""Loopback-only telemetry. The control loop alone owns all tuning changes."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import queue
import secrets
import threading
import time

from actuators import motor_to_us
from control import centered_stick
from esc_profile import endpoints
from pwm import CHANNEL_PINS


class Dashboard:
    def __init__(self, dry, reverse, port=8765):
        self.dry, self.reverse = dry, reverse
        self.pending = queue.Queue(maxsize=1)
        self.snapshot = None
        self.last = self.peak = 0.
        self.key = secrets.token_urlsafe(24)
        self.page = Path(__file__).with_name("dashboard.html").read_bytes()
        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.server.panel = self
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        print(f"[DASHBOARD] http://127.0.0.1:{self.port}/  (SSH tunnel from Mac)")

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def tick(self, car, out, inputs, dt, now, stale, save):
        c = car.c
        raw, r2, l2, online, yaw, imu = inputs[:6]
        stick = centered_stick(raw, c.STICK_CENTER)
        level = car.level
        a = car.alignment
        ready = (online and not stale and not out.inhibited and not out.braking
                 and not any((out.motor_left, out.motor_right, out.speed_cmd, car.cmd))
                 and abs(stick) <= c.STICK_DEADZONE and max(r2,l2) <= c.TRIGGER_DEADZONE)
        self.peak = max(self.peak, dt)
        try:
            stamp, data, reply = self.pending.get_nowait()
        except queue.Empty:
            reply = None
        if reply is not None:
            if not ready or time.monotonic() - stamp > .35 or level != data['level']:
                result = 'Rejected. Centre controls at zero drive on the selected preset.'
            elif abs(data['bias']) > min(.5, c.TRIM_LIMIT):
                result = 'Bias exceeds the configured limit.'
            else:
                old = c.DIFFERENTIAL_GAIN, a.gain, a.offsets[level], a.manual[level], a.dirty
                c.DIFFERENTIAL_GAIN = a.gain = data['gain']
                a.offsets[level], a.manual[level], a.dirty = data['bias'], True, True
                car._reset_heading()
                try:
                    if not self.dry:
                        save()
                    result = 'Preview applied in memory.' if self.dry else 'Saved to race_trim.json.'
                except OSError:
                    c.DIFFERENTIAL_GAIN, a.gain, a.offsets[level], a.manual[level], a.dirty = old
                    result = 'Save failed. Previous tuning restored.'
        if reply is None and now - self.last < .095:
            return
        channels = [c.ESC_LEFT_CHANNEL, c.ESC_RIGHT_CHANNEL]
        commands = [out.motor_left, out.motor_right]
        self.snapshot = dict(key=self.key, dry=self.dry, reverse=self.reverse, level=level,
            ready=ready, online=online, stale=stale, track=out.tracking, brake=out.braking,
            inhibited=out.inhibited, stick=stick, r2=r2, l2=l2, yaw=yaw if imu else None,
            assist=out.assist, heading=car.heading, gain=c.DIFFERENTIAL_GAIN,
            bias=a.offsets[level], manual=a.manual[level], limit=min(.5,c.TRIM_LIMIT),
            offsets=a.offsets.copy(), cap=car.max_cmd(), base=out.speed_cmd,
            commands=commands, pulses=[motor_to_us(x,c,allow_reverse=self.reverse) for x in commands],
            trims=[c.LEFT_MOTOR_TRIM,c.RIGHT_MOTOR_TRIM], channels=channels,
            gpio=[CHANNEL_PINS[x][0] for x in channels], hz=c.PWM_FREQUENCY_HZ,
            loop=c.LOOP_HZ, peak=1000*self.peak, ends=endpoints(c), dead=c.ESC_START_DEADBAND,
            rpm=car.rpm_limit(), kv=c.MOTOR_KV, timestamp=time.monotonic())
        self.peak, self.last = 0., now
        if reply is not None:
            reply.put_nowait(result)


def validate(data):
    return (isinstance(data, dict) and set(data)=={'gain','bias','level'}
            and type(data['level']) is int and 0 <= data['level'] < 3
            and type(data['gain']) in (float,int) and .01 <= data['gain'] <= 1
            and type(data['bias']) in (float,int) and -.5 <= data['bias'] <= .5)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, value, code=200):
        page = isinstance(value, bytes)
        body = value if page else json.dumps(value,allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8" if page else "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def request_ok(self):
        host = self.headers.get('Host')
        return (host in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')
                and self.headers.get('Origin', 'http://'+host) == 'http://'+host)

    def do_GET(self):
        if not self.request_ok():
            return self.respond('Forbidden',403)
        p = self.server.panel
        if self.path == '/':
            return self.respond(p.page)
        if self.path != '/state':
            return self.respond('Missing',404)
        state = p.snapshot
        if not state or time.monotonic()-state['timestamp'] > .6:
            return self.respond('Offline',503)
        self.respond(state)

    def do_POST(self):
        p = self.server.panel
        if not self.request_ok() or self.path!='/tune' or self.headers.get('X-Pit-Key') != p.key:
            return self.respond('Forbidden',403)
        try:
            size = int(self.headers.get('Content-Length','0'))
            if not 0 < size <= 256:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not validate(data):
                raise ValueError
        except (TypeError, ValueError):
            return self.respond('Invalid settings',400)
        if not p.snapshot or not p.snapshot['ready']:
            return self.respond('Release controls first.',409)
        reply = queue.Queue(1)
        try:
            p.pending.put_nowait((time.monotonic(),data,reply))
            self.respond(reply.get(timeout=1))
        except (queue.Full,queue.Empty):
            self.respond('No confirmation. Check current settings.',409)
