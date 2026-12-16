#!/usr/bin/env python3
"""Visual calibration station. No PWM. Use --demo without a Pi or gamepad."""
import argparse
import math
import os
import time
from types import SimpleNamespace

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame as pg

import config as cfg
from control import CarController, centered_stick
from pit_setup import GUIDE, Setup, devices, save_profile, summary

BG, PANEL, LINE = "#0a111c", "#101d2d", "#263b50"
INK, MUTED, MINT, RED, GOLD = "#edf4fc", "#98aec4", "#55e6be", "#ff574d", "#ffcb71"
BUTTON = pg.Rect(676, 510, 232, 49)
SIZE = (948, 612)


class Board:
    def __init__(self, screen):
        self.s = screen
        self.fonts = {}

    def label(self, at, value, size=21, colour=INK, center=False):
        font = self.fonts.setdefault(size, None)
        if font is None:
            font = self.fonts[size] = pg.font.Font(None, size)
        text = font.render(str(value), True, colour)
        rect = text.get_rect(**({"center": at} if center else {"topleft": at}))
        self.s.blit(text, rect)

    def chassis(self, degrees):
        cx, cy = 247, 277
        for radius in (64, 108, 148):
            pg.draw.circle(self.s, LINE, (cx, cy), radius, 1)
        for i in range(60):
            r = math.radians(i * 6)
            unit = math.sin(r), math.cos(r)
            def point(d):
                return round(cx + d * unit[0]), round(cy - d * unit[1])
            pg.draw.line(self.s, MUTED if i % 5 == 0 else LINE,
                         point(136 if i % 5 == 0 else 143), point(148), 2)
        pg.draw.line(self.s, MINT, (cx, cy - 154), (cx, cy - 129), 3)
        a = math.radians(degrees)
        def polygon(points, color):
            pg.draw.polygon(self.s, color,
                            [(cx+x*math.cos(a)+y*math.sin(a), cy+y*math.cos(a)-x*math.sin(a))
                             for x, y in points])
        def block(x, y, w, h, color):
            polygon([(x,y), (x+w,y), (x+w,y+h), (x,y+h)], color)
        for y in (-58, 56):
            block(-50, y-3, 100, 6, MUTED)
            for x in (-52, 34):
                block(x, y-21, 18, 42, "#04080d")
                for j in range(-16, 20, 6):
                    block(x+2, y+j, 14, 2, LINE)
        block(-43, -86, 86, 10, RED)
        block(-40, 77, 80, 12, RED)
        polygon([(-7,-92),(7,-92),(16,-25),(30,0),(19,73),(-19,73),(-30,0),(-16,-25)], RED)
        polygon([(-13,-9),(0,-26),(13,-9),(10,23),(-10,23)], BG)
        block(-3, -80, 6, 42, INK)
        block(-3, 35, 6, 34, INK)
        self.label((67, cy), "L", 23, MUTED, True)
        self.label((428, cy), "R", 23, MUTED, True)

    def draw(self, setup, demo, pad, yaw, heading, out, limit, message, saved, stick):
        self.s.fill(BG)
        for x in (25, 35, 45):
            pg.draw.polygon(self.s, RED, [(x,46),(x+10,23),(x+16,23),(x+6,46)])
        self.label((74, 21), "REDFORMULA", 35)
        self.label((277, 28), "PIT  /  ALIGNMENT", 21, MUTED)
        self.label((694, 28), "DEMO   /   NO PWM" if demo else "LIVE INPUTS   /   NO PWM", 22, MINT)
        for rect in [(22,70,450,389), (486,70,440,389), (22,474,904,105)]:
            pg.draw.rect(self.s, PANEL, rect, border_radius=14)
        self.label((44, 91), "CHASSIS   /   TOP VIEW", 20, MUTED)
        self.label((329, 89), f"{heading:+7.1f} deg", 24, INK)
        self.chassis(heading)
        self.label((247, 440), f"Yaw   {yaw:+6.1f} deg/s", 22, MINT, True)
        self.label((508, 91), "COMMAND PREVIEW   /   GREEN", 20, MUTED)
        for i, (name, value) in enumerate((("Left front", out.motor_left), ("Right front", out.motor_right))):
            y = 130 + 74*i
            self.label((508,y), name, 26)
            self.label((814,y), f"{value:6.2%}", 26, MINT)
            pg.draw.rect(self.s, LINE, (508,y+31,393,12), border_radius=5)
            width = round(393 * value / limit)
            if width:
                pg.draw.rect(self.s, MINT, (508,y+31,width,12), border_radius=5)
        pg.draw.line(self.s, LINE, (508,274), (901,274))
        self.label((508,294), "DualSense", 22, MUTED)
        self.label((745,294), "Connected" if pad[3] else "Waiting for pad", 22, MINT if pad[3] else GOLD)
        self.label((508,329), "Stick   /   R2   /   L2", 22, MUTED)
        self.label((745,329), f"{stick:+.2f}   {pad[1]:.0%}   {pad[2]:.0%}", 22)
        self.label((508,364), "Tracking   /   assist", 22, MUTED)
        self.label((745,364), f"{out.tracking.upper()}   {out.assist:+.3f}", 22)
        self.label((508,414), "Bars show commands relative to the preset cap.", 20, MUTED)
        if setup.result:
            title = "PROFILE SAVED" if saved else "CHECK COMPLETE"
            desc = summary(setup.result)
            action = "Restart  [R]" if saved or demo else "Save profile  [S]"
        else:
            title = ("01   NEUTRAL", "02   LEFT", "03   RIGHT")[setup.step]
            desc = GUIDE[setup.step]
            action = "Recording..." if setup.active else "Start  [Space]"
        self.label((44,492), title, 22, MINT)
        self.label((44,522), message or desc, 20, GOLD if message else INK)
        pg.draw.rect(self.s, LINE, (44,551,592,5))
        if setup.active or setup.result:
            pg.draw.rect(self.s, MINT, (44,551,int(592*setup.progress),5))
        pg.draw.rect(self.s, LINE if setup.active else MINT, BUTTON, border_radius=9)
        self.label(BUTTON.center, action, 24, INK if setup.active else BG, True)
        self.label((26,590), "R  Restart    /    Z  Zero view    /    Esc  Exit", 18, MUTED)
        self.label((485,590), "Demo runs turns automatically" if demo else "Disconnect motor power before setup", 18, GOLD)


def demo_data(setup, now):
    rate = 0.
    if setup.active and setup.step and .35 < now - setup.start < 2.35:
        rate = 30 if setup.step == 1 else -30
    elif setup.result:
        rate = 9 * math.sin(now*1.8)
    return (.085, .55 if setup.result else 0., 0., True, []), (0,0,1), (0,0,rate)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    demo = parser.parse_args().demo
    sensor = None
    try:
        if not demo:
            pad, sensor = devices()
        pg.display.init()
        pg.font.init()
        screen = pg.display.set_mode(SIZE)
        pg.display.set_caption("RedFormula   /   Pit alignment")
        board, clock = Board(screen), pg.time.Clock()
        settings = SimpleNamespace(**{k: v for k, v in vars(cfg).items() if k.isupper()})
        settings.AUTO_TRIM_ENABLED = False
        setup, car = Setup(), CarController(settings)
        last, heading, saved, message = time.monotonic(), 0., False, ""
        while True:
            now = time.monotonic()
            dt, last = max(.0001, now - last), now
            for event in pg.event.get():
                if event.type == pg.QUIT:
                    return
                if event.type == pg.MOUSEBUTTONDOWN and event.button == 1 and BUTTON.collidepoint(event.pos):
                    key = pg.K_SPACE if not setup.result else pg.K_r if saved or demo else pg.K_s
                elif event.type == pg.KEYDOWN:
                    key = event.key
                else:
                    continue
                if key in (pg.K_ESCAPE, pg.K_q):
                    return
                if key == pg.K_r:
                    setup, car = Setup(), CarController(settings)
                    saved, heading, message = False, 0., ""
                elif key == pg.K_z:
                    heading = 0.
                elif key == pg.K_SPACE and not setup.active and not setup.result:
                    message = ""
                    setup.begin(now)
                elif key == pg.K_s and setup.result and not demo:
                    try:
                        save_profile(setup.result)
                        saved, message = True, ""
                    except OSError:
                        message = "Save failed. Check write access to the project folder."
            if demo:
                values, accel, gyro = demo_data(setup, now)
            else:
                values = pad.read()
                accel, gyro = sensor.read()
            try:
                setup.sample(now, values, accel, gyro)
                if setup.step:
                    settings.YAW_AXIS, settings.YAW_SIGN = setup.up
                    settings.STICK_CENTER = setup.center
            except ValueError as exc:
                message, setup, heading = str(exc), Setup(), 0.
            yaw = gyro[settings.YAW_AXIS] * settings.YAW_SIGN
            heading = (heading + yaw*min(dt,.1) + 180) % 360 - 180
            out = car.update(*values[:4], yaw, True, dt, now)
            board.draw(setup, demo, values, yaw, heading, out, car.max_cmd(), message, saved,
                       centered_stick(values[0], settings.STICK_CENTER))
            pg.display.flip()
            clock.tick(60)
    finally:
        if sensor:
            sensor.bus.close()
        pg.quit()


if __name__ == "__main__":
    main()
