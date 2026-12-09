import json
import math
import random
import sys
import ctypes
from ctypes import wintypes
from pathlib import Path

import pygame

# Pixel Fishing - compact desktop fishing game
# Based on the uploaded PixelFishing version.

WIDTH, HEIGHT = 160, 160
MIN_WINDOW_W, MIN_WINDOW_H = 100, 100
FPS = 60
ROUND_SECONDS = 1 * 60
SAVE_PATH = Path(__file__).parent / "data" / "save.json"

RODS = [
    {"name": "木质鱼竿", "capacity": 2.0, "price": 0, "reel_bonus": 0.00, "stability": 0.00},
    {"name": "玻璃纤维竿", "capacity": 5.0, "price": 100, "reel_bonus": 0.06, "stability": 0.15},
    {"name": "碳素鱼竿", "capacity": 10.0, "price": 300, "reel_bonus": 0.12, "stability": 0.30},
    {"name": "专业鱼竿", "capacity": 18.0, "price": 700, "reel_bonus": 0.18, "stability": 0.45},
    {"name": "传说鱼竿", "capacity": 30.0, "price": 1500, "reel_bonus": 0.25, "stability": 0.60},
]

FISH_TYPES = [
    {"name": "小鲫鱼", "min": 0.2, "max": 0.8, "price": 18, "color": (226, 190, 118), "rarity": 40},
    {"name": "鲤鱼", "min": 1.0, "max": 3.0, "price": 24, "color": (222, 133, 75), "rarity": 30},
    {"name": "鲈鱼", "min": 2.0, "max": 5.0, "price": 32, "color": (125, 180, 135), "rarity": 18},
    {"name": "金枪鱼", "min": 5.0, "max": 12.0, "price": 38, "color": (105, 160, 196), "rarity": 9},
    {"name": "巨型鱼", "min": 12.0, "max": 25.0, "price": 48, "color": (184, 139, 205), "rarity": 3},
]

SKY = (190, 220, 214)
GRASS = (82, 132, 79)
GRASS_DARK = (54, 99, 61)
WATER_TOP = (53, 139, 159)
WATER_MID = (36, 112, 143)
WATER_DARK = (25, 78, 111)
WATER_DEEP = (17, 58, 88)
WHITE = (245, 245, 226)
INK = (31, 45, 49)
GOLD = (246, 205, 91)


def load_save():
    default = {"coins": 0, "rod_level": 0, "best_income": 0, "caught": 0}
    try:
        SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
        if SAVE_PATH.exists():
            data = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
            for key, value in default.items():
                data.setdefault(key, value)
            data["rod_level"] = max(0, min(int(data["rod_level"]), len(RODS) - 1))
            data["coins"] = max(0, int(data["coins"]))
            return data
    except (OSError, ValueError, TypeError):
        pass
    return default


def save_data(data):
    SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SAVE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def weighted_fish():
    return random.choices(FISH_TYPES, weights=[f["rarity"] for f in FISH_TYPES], k=1)[0]


def draw_pixel_fish(surface, x, y, scale, color, facing=1):
    s = max(1, int(scale))
    body_w, body_h = 8 * s, 4 * s
    bx, by = int(x - body_w / 2), int(y - body_h / 2)
    pygame.draw.rect(surface, color, (bx, by, body_w, body_h))
    tail_x = bx - 2 * s if facing == 1 else bx + body_w
    pygame.draw.rect(surface, color, (tail_x, by + s, 2 * s, 2 * s))
    darker = tuple(max(0, c - 35) for c in color)
    pygame.draw.rect(surface, darker, (bx + 2 * s, by + 3 * s, 4 * s, s))
    eye_x = bx + body_w - s if facing == 1 else bx + s
    pygame.draw.rect(surface, INK, (eye_x, by + s, s, s))


class FishSprite:
    def __init__(self):
        self.reset()

    def reset(self):
        self.x = random.uniform(8, WIDTH - 8)
        self.y = random.uniform(76, 143)
        self.speed = random.choice([-1, 1]) * random.uniform(7, 18)
        self.scale = random.choice([1, 1, 2])
        self.phase = random.random() * math.tau
        self.fish_type = weighted_fish()
        self.weight = round(random.uniform(self.fish_type["min"], self.fish_type["max"]), 1)
        self.bomb = random.random() < 0.35
        # Bomb fish use the same species, color and sprite as ordinary fish.
        self.color = self.fish_type["color"]

    def update(self, dt):
        self.x += self.speed * dt
        self.phase += dt * 3
        self.y += math.sin(self.phase) * 2 * dt
        if self.x < -15 or self.x > WIDTH + 15:
            self.reset()
            self.x = 0 if self.speed > 0 else WIDTH

    def draw(self, surface):
        draw_pixel_fish(surface, self.x, self.y, self.scale, self.color,
                        1 if self.speed > 0 else -1)


class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Pixel Fishing")
        self.window = pygame.display.set_mode(
            (WIDTH, HEIGHT), pygame.RESIZABLE
        )
        self.apply_window_buttons()
        self.canvas = pygame.Surface((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()

        self.font = self.get_font(8)
        self.small_font = self.get_font(7)
        self.big_font = self.get_font(13)

        self.save = load_save()
        self.fish_sprites = [FishSprite() for _ in range(7)]

        self.menu_open = False
        self.menu_rects = []
        self.round_active = True
        self.round_left = ROUND_SECONDS
        self.round_income = 0
        self.round_caught = 0

        # waiting -> casting -> catching -> reeling / broken / exploding -> ended
        self.phase = "waiting"
        self.phase_timer = 0.0
        self.current_catch = None
        self.mouse_held = False
        self.catch_progress = 0.0
        self.catch_duration = 0.0
        self.struggle_timer = 0.0
        self.struggle_flash = 0.0
        self.message = "按住鼠标左键下竿"
        self.message_timer = 2.0

        # Gold-miner style continuous pendulum swing.
        # A sine wave reverses direction smoothly at both ends instead of
        # stopping at a target and waiting for another random timer.
        self.rod_angle = 0.0
        self.rod_swing_phase = random.uniform(0.0, math.tau)
        self.rod_swing_amplitude = random.uniform(0.78, 0.98)
        self.rod_swing_frequency = random.uniform(1.25, 1.55)

        self.line_length = 0.0
        self.line_max = 95.0
        self.floaters = []
        self.water_time = 0.0

        self.explosion_time = 0.0
        self.explosion_x = WIDTH // 2
        self.explosion_y = 100
        self.running = True
        self.window_size = (WIDTH, HEIGHT)

    def apply_window_buttons(self):
        """Keep the native close button and resize border, hide minimize/maximize."""
        if sys.platform != "win32":
            return
        try:
            hwnd = pygame.display.get_wm_info().get("window")
            if not hwnd:
                return
            user32 = ctypes.windll.user32
            user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.GetWindowLongW.restype = ctypes.c_long
            user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
            user32.SetWindowLongW.restype = ctypes.c_long
            user32.SetWindowPos.argtypes = [
                wintypes.HWND, wintypes.HWND,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                wintypes.UINT
            ]
            user32.SetWindowPos.restype = wintypes.BOOL

            hwnd = wintypes.HWND(hwnd)
            GWL_STYLE = -16
            WS_MINIMIZEBOX = 0x00020000
            WS_MAXIMIZEBOX = 0x00010000
            WS_THICKFRAME = 0x00040000
            WS_SYSMENU = 0x00080000
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            style &= ~(WS_MINIMIZEBOX | WS_MAXIMIZEBOX)
            style |= (WS_THICKFRAME | WS_SYSMENU)
            user32.SetWindowLongW(hwnd, GWL_STYLE, style)
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOZORDER = 0x0004
            SWP_FRAMECHANGED = 0x0020
            user32.SetWindowPos(
                hwnd, None, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED
            )
        except Exception as exc:
            print("Window style adjustment skipped:", exc)

    def get_font(self, size):
        candidates = [
            Path("C:/Windows/Fonts/msyh.ttc"),
            Path("C:/Windows/Fonts/simhei.ttf"),
            Path("C:/Windows/Fonts/simsun.ttc"),
            Path("C:/Windows/Fonts/arial.ttf"),
        ]
        for path in candidates:
            try:
                if path.is_file():
                    return pygame.font.Font(str(path), size)
            except (OSError, pygame.error):
                pass
        return pygame.font.Font(None, size)

    def text(self, surface, value, pos, color=WHITE, font=None, anchor="topleft"):
        img = (font or self.font).render(str(value), True, color)
        rect = img.get_rect()
        setattr(rect, anchor, pos)
        surface.blit(img, rect)

    def set_message(self, msg, duration=2.0):
        self.message = msg
        self.message_timer = duration

    def start_new_round(self):
        self.round_active = True
        self.round_left = ROUND_SECONDS
        self.round_income = 0
        self.round_caught = 0
        self.phase = "waiting"
        self.phase_timer = 0.0
        self.current_catch = None
        self.line_length = 0
        self.mouse_held = False
        self.catch_progress = 0.0
        self.catch_duration = 0.0
        self.struggle_timer = 0.0
        self.explosion_time = 0
        self.set_message("按住鼠标左键下竿", 2.0)

    def begin_cast(self):
        if not self.round_active or self.menu_open or self.phase != "waiting":
            return
        self.mouse_held = True
        self.phase = "casting"
        self.line_length = 0.0
        self.current_catch = None
        self.set_message("下竿中……", 1.0)

    def cancel_cast(self):
        if self.phase in ("casting", "catching"):
            self.phase = "waiting"
            self.line_length = 0.0
            self.current_catch = None
            self.catch_progress = 0.0
            self.catch_duration = 0.0
            self.mouse_held = False
            self.set_message("鱼儿逃走了", 1.2)

    def rod_tip(self):
        pivot_x, pivot_y = WIDTH // 2, 31
        rod_length = 34
        tip_x = pivot_x + math.sin(self.rod_angle) * rod_length
        tip_y = pivot_y + math.cos(self.rod_angle) * rod_length
        return pivot_x, pivot_y, tip_x, tip_y

    def hook_fish(self, sprite):
        """Attach the fish touched by the hook; bomb identity stays hidden."""
        self.current_catch = {
            "fish": sprite.fish_type,
            "weight": sprite.weight,
            "bomb": sprite.bomb,
            "sprite_color": sprite.color,
        }
        sprite.reset()

        self.catch_progress = 0.0
        weight = self.current_catch["weight"]
        if self.current_catch["bomb"]:
            self.catch_duration = random.uniform(2.0, 4.0)
        elif weight <= 1.0:
            self.catch_duration = 1.5
        elif weight <= 5.0:
            self.catch_duration = 2.5
        else:
            self.catch_duration = 4.0

        self.struggle_timer = random.uniform(0.65, 1.05)
        self.struggle_flash = 0.0
        self.phase = "catching"
        self.set_message("钓中了！继续按住左键", self.catch_duration)

    def complete_catch(self):
        if not self.current_catch:
            return

        fish = self.current_catch["fish"]
        weight = self.current_catch["weight"]
        is_bomb = self.current_catch["bomb"]

        _, _, tip_x, tip_y = self.rod_tip()
        self.explosion_x = int(tip_x)
        self.explosion_y = int(min(HEIGHT - 22, tip_y + self.line_length))

        if is_bomb:
            self.phase = "exploding"
            self.explosion_time = 0.0
            self.phase_timer = 1.35
            self.set_message("炸弹！", 1.0)
            self.mouse_held = False
            return

        capacity = RODS[self.save["rod_level"]]["capacity"]
        if weight > capacity:
            self.phase = "broken"
            self.phase_timer = 1.8
            self.set_message(f"{fish['name']}太重，鱼竿断了！", 2.0)
            self.save["rod_level"] = max(0, self.save["rod_level"] - 1)
            save_data(self.save)
            self.mouse_held = False
            return

        value = max(1, int(weight * fish["price"]))
        self.round_income += value
        self.round_caught += 1
        self.save["coins"] += value
        self.save["caught"] += 1
        self.save["best_income"] = max(self.save["best_income"], self.round_income)
        save_data(self.save)

        self.phase = "reeling"
        self.phase_timer = 1.6
        self.set_message(f"{fish['name']} {weight:.1f}kg  +{value}G", 2.0)
        self.floaters.append([f"+{value}G", WIDTH // 2, 76, 1.2])
        self.mouse_held = False

    def update_rod(self, dt):
        if self.phase in ("casting", "catching", "reeling", "broken", "exploding", "ended"):
            return

        # Continuous pendulum motion: no target pauses and no abrupt direction
        # changes. The sine curve naturally slows at each end and turns around.
        self.rod_swing_phase = (
            self.rod_swing_phase + self.rod_swing_frequency * dt
        ) % math.tau
        self.rod_angle = (
            math.sin(self.rod_swing_phase) * self.rod_swing_amplitude
        )

    def update(self, dt):
        self.water_time += dt
        for fish in self.fish_sprites:
            fish.update(dt)

        if self.message_timer > 0:
            self.message_timer -= dt

        for floater in self.floaters[:]:
            floater[2] -= 12 * dt
            floater[3] -= dt
            if floater[3] <= 0:
                self.floaters.remove(floater)

        self.update_rod(dt)

        if not self.round_active or self.menu_open:
            return

        self.round_left -= dt
        if self.round_left <= 0:
            self.round_left = 0
            self.round_active = False
            self.phase = "ended"
            self.mouse_held = False
            self.set_message("时间到！本局结束", 999)
            save_data(self.save)
            return

        if self.phase == "casting":
            self.line_length = min(self.line_max, self.line_length + 58 * dt)
            _, _, tip_x, tip_y = self.rod_tip()
            hook_x = tip_x
            hook_y = min(HEIGHT - 5, tip_y + self.line_length)

            for sprite in self.fish_sprites:
                if math.hypot(sprite.x - hook_x, sprite.y - hook_y) <= 8:
                    self.hook_fish(sprite)
                    break

            if self.line_length >= self.line_max and self.phase == "casting":
                self.set_message("没有钓到鱼，收竿再试", 1.0)
                self.phase = "reeling"
                self.phase_timer = 0.55
                self.mouse_held = False

        elif self.phase == "catching":
            rod = RODS[self.save["rod_level"]]
            rate = (1.0 + rod["reel_bonus"]) / max(0.1, self.catch_duration)
            self.catch_progress += rate * dt

            if self.current_catch and self.current_catch["weight"] > 5.0:
                self.struggle_timer -= dt
                if self.struggle_timer <= 0:
                    strength = 0.045 * (1.0 - rod["stability"])
                    self.catch_progress = max(0.0, self.catch_progress - strength)
                    self.struggle_flash = 0.18
                    self.struggle_timer = random.uniform(0.7, 1.15)

            self.struggle_flash = max(0.0, self.struggle_flash - dt)
            if self.catch_progress >= 1.0:
                self.catch_progress = 1.0
                self.complete_catch()

        elif self.phase in ("reeling", "broken"):
            self.phase_timer -= dt
            self.line_length = max(0, self.line_length - 75 * dt)
            if self.phase_timer <= 0:
                self.phase = "waiting"
                self.current_catch = None
                self.line_length = 0
                self.catch_progress = 0.0
                self.set_message("按住鼠标左键下竿", 1.4)

        elif self.phase == "exploding":
            self.explosion_time += dt
            self.phase_timer -= dt
            if self.phase_timer <= 0:
                self.phase = "ended"
                self.round_active = False
                self.mouse_held = False
                self.set_message("炸弹爆炸！本局结束", 999)
                save_data(self.save)

    def draw_background(self):
        s = self.canvas
        s.fill(SKY)

        pygame.draw.rect(s, GRASS, (0, 47, WIDTH, 14))
        pygame.draw.rect(s, GRASS_DARK, (0, 60, WIDTH, 4))
        for x in range(0, WIDTH, 13):
            h = 2 + ((x * 7) % 5)
            pygame.draw.rect(s, (65, 113, 67), (x, 46 - h, 2, h))

        pygame.draw.rect(s, WATER_TOP, (0, 64, WIDTH, 28))
        pygame.draw.rect(s, WATER_MID, (0, 92, WIDTH, 35))
        pygame.draw.rect(s, WATER_DARK, (0, 127, WIDTH, 33))

        for i in range(8):
            x = int((i * 23 + self.water_time * 13) % (WIDTH + 15)) - 8
            y = 69 + (i * 11) % 75
            col = (91, 174, 183) if y < 92 else (48, 132, 157)
            pygame.draw.rect(s, col, (x, y, 7 + i % 3 * 3, 1))

    def draw_rod(self):
        s = self.canvas
        pivot_x, pivot_y, tip_x, tip_y = self.rod_tip()

        # Small central support and rod.
        pygame.draw.rect(s, (93, 69, 47), (68, 45, 24, 3))
        pygame.draw.rect(s, (135, 93, 55), (77, 39, 6, 9))
        pygame.draw.line(s, (82, 54, 37), (pivot_x, pivot_y), (int(tip_x), int(tip_y)), 3)
        pygame.draw.line(s, (194, 145, 86), (pivot_x, pivot_y), (int(tip_x), int(tip_y)), 1)
        pygame.draw.circle(s, (235, 198, 126), (pivot_x, pivot_y), 3)

        line_end_x = tip_x
        line_end_y = tip_y + self.line_length

        if self.phase in ("catching", "reeling"):
            line_end_y = max(67, tip_y + self.line_length)
        elif self.phase == "broken":
            line_end_y = min(145, tip_y + 35)
        elif self.phase == "exploding":
            line_end_y = min(145, tip_y + self.line_max)

        pygame.draw.line(
            s, (224, 231, 213),
            (int(tip_x), int(tip_y)),
            (int(line_end_x), int(line_end_y)), 1
        )

        # Hook / bobber
        pygame.draw.circle(s, (224, 76, 64), (int(line_end_x), int(line_end_y)), 2)
        pygame.draw.circle(s, WHITE, (int(line_end_x), int(line_end_y) + 2), 1)

        if self.phase in ("catching", "reeling") and self.current_catch:
            fish = self.current_catch["fish"]
            draw_pixel_fish(s, int(line_end_x), int(line_end_y) - 7, 2, fish["color"], 1)

        if self.phase == "broken":
            pygame.draw.line(s, (235, 225, 190),
                             (int(tip_x), int(tip_y)),
                             (int(tip_x) + 8, int(tip_y) + 9), 1)

    def draw_catch_progress(self):
        if self.phase != "catching":
            return
        s = self.canvas
        x, y, w, h = 31, 132, 98, 8
        pygame.draw.rect(s, (20, 43, 49), (x - 1, y - 1, w + 2, h + 2))
        fill_w = int(w * max(0.0, min(1.0, self.catch_progress)))
        fill_color = (255, 190, 82) if self.struggle_flash > 0 else (111, 218, 151)
        if fill_w > 0:
            pygame.draw.rect(s, fill_color, (x, y, fill_w, h))
        pygame.draw.rect(s, WHITE, (x, y, w, h), 1)
        percent = int(self.catch_progress * 100)
        self.text(s, f"{percent}%", (WIDTH // 2, 122), WHITE, self.small_font, "center")

    def draw_explosion(self):
        s = self.canvas
        t = self.explosion_time
        x, y = self.explosion_x, self.explosion_y
        radius = int(5 + min(1.0, t / 0.8) * 22)
        if t < 0.75:
            pygame.draw.circle(s, (255, 225, 115), (x, y), radius)
            pygame.draw.circle(s, (255, 135, 55), (x, y), max(2, radius - 4))
            pygame.draw.circle(s, (255, 245, 205), (x, y), max(1, radius // 3))
            for i in range(8):
                a = i * math.tau / 8 + t * 2
                x2 = x + math.cos(a) * (radius + 4)
                y2 = y + math.sin(a) * (radius + 4)
                pygame.draw.line(s, (255, 220, 120), (x, y), (int(x2), int(y2)), 1)

    def draw_hud(self):
        s = self.canvas
        pygame.draw.rect(s, (31, 45, 49), (0, 0, WIDTH, 15))
        mins = int(self.round_left) // 60
        secs = int(self.round_left) % 60
        self.text(s, f"{mins:02d}:{secs:02d}", (4, 4), WHITE, self.small_font)
        self.text(s, f"G:{self.save['coins']}", (47, 4), GOLD, self.small_font)
        self.text(s, f"Lv{self.save['rod_level'] + 1}", (111, 4), WHITE, self.small_font)
        # Native title bar provides only the close button.
        self.text(s, "MENU", (133, 4), (190, 205, 195), self.small_font)

    def draw_message(self):
        if self.message_timer <= 0 and self.phase != "ended":
            return
        s = self.canvas
        panel = pygame.Surface((WIDTH - 12, 14), pygame.SRCALPHA)
        panel.fill((22, 49, 55, 205))
        s.blit(panel, (6, HEIGHT - 19))
        self.text(s, self.message[:23], (10, HEIGHT - 16), WHITE, self.small_font)

    def draw_menu(self):
        s = self.canvas
        panel = pygame.Rect(8, 19, 144, 139)
        pygame.draw.rect(s, (20, 38, 43), panel)
        pygame.draw.rect(s, (150, 190, 175), panel, 1)
        self.text(s, "PIXEL FISHING", (14, 24), GOLD, self.small_font)
        mins, secs = int(self.round_left) // 60, int(self.round_left) % 60
        self.text(s, f"TIME {mins:02d}:{secs:02d}", (14, 37), WHITE, self.small_font)
        self.text(s, f"COINS {self.save['coins']} G", (14, 49), WHITE, self.small_font)
        rod = RODS[self.save["rod_level"]]
        self.text(s, f"{rod['name']} {rod['capacity']:g}kg", (14, 61), WHITE, self.small_font)
        self.text(s, f"收线 +{int(rod['reel_bonus']*100)}% 稳定 {int(rod['stability']*100)}%", (14, 71), GOLD, self.small_font)

        self.menu_rects = []
        y = 83
        if self.save["rod_level"] < len(RODS) - 1:
            nxt = RODS[self.save["rod_level"] + 1]
            label = f"升级鱼竿 {nxt['price']}G"
            rect = pygame.Rect(13, y, 134, 16)
            pygame.draw.rect(s, (68, 111, 91) if self.save["coins"] >= nxt["price"] else (75, 78, 76), rect)
            self.text(s, label, (17, y + 4), WHITE, self.small_font)
            self.menu_rects.append(("upgrade", rect))
        y += 19
        rect = pygame.Rect(13, y, 134, 16)
        pygame.draw.rect(s, (73, 92, 105), rect)
        self.text(s, "重新开始", (17, y + 4), WHITE, self.small_font)
        self.menu_rects.append(("restart", rect))
        y += 19
        rect = pygame.Rect(13, y, 134, 16)
        pygame.draw.rect(s, (73, 92, 105), rect)
        self.text(s, "关闭菜单", (17, y + 4), WHITE, self.small_font)
        self.menu_rects.append(("close", rect))
        y += 19
        rect = pygame.Rect(13, y, 134, 16)
        pygame.draw.rect(s, (115, 69, 64), rect)
        self.text(s, "退出游戏", (17, y + 4), WHITE, self.small_font)
        self.menu_rects.append(("quit", rect))

    def handle_click(self, pos):
        if not self.menu_open:
            return
        for action, rect in self.menu_rects:
            if rect.collidepoint(pos):
                if action == "upgrade":
                    if self.save["rod_level"] < len(RODS) - 1:
                        nxt = RODS[self.save["rod_level"] + 1]
                        if self.save["coins"] >= nxt["price"]:
                            self.save["coins"] -= nxt["price"]
                            self.save["rod_level"] += 1
                            save_data(self.save)
                            self.set_message("鱼竿升级成功", 2)
                        else:
                            self.set_message("金币不足", 2)
                elif action == "restart":
                    self.start_new_round()
                elif action == "quit":
                    self.running = False
                self.menu_open = False
                return

    def draw(self):
        self.draw_background()

        for fish in self.fish_sprites:
            fish.draw(self.canvas)

        self.draw_rod()
        self.draw_catch_progress()

        if self.phase == "exploding":
            self.draw_explosion()

        for msg, x, y, life in self.floaters:
            self.text(self.canvas, msg, (x, y), GOLD, self.small_font, "center")

        self.draw_hud()
        self.draw_message()

        if self.menu_open:
            self.draw_menu()

        # Scale the 160x160 game canvas to the current resizable window.
        win_w, win_h = self.window.get_size()
        scaled = pygame.transform.scale(self.canvas, (max(1, win_w), max(1, win_h)))
        self.window.blit(scaled, (0, 0))
        pygame.display.flip()

    def event_to_game_pos(self, pos):
        win_w, win_h = self.window.get_size()
        return (
            int(pos[0] * WIDTH / max(1, win_w)),
            int(pos[1] * HEIGHT / max(1, win_h))
        )

    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False

                elif event.type == pygame.VIDEORESIZE:
                    new_w = max(MIN_WINDOW_W, event.w)
                    new_h = max(MIN_WINDOW_H, event.h)
                    self.window = pygame.display.set_mode(
                        (new_w, new_h), pygame.RESIZABLE
                    )
                    self.apply_window_buttons()

                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
                    self.menu_open = not self.menu_open
                    if self.menu_open:
                        self.cancel_cast()

                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    game_pos = self.event_to_game_pos(event.pos)
                    if self.menu_open:
                        self.handle_click(game_pos)
                    else:
                        self.begin_cast()

                elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                    self.mouse_held = False
                    if self.phase in ("casting", "catching"):
                        self.cancel_cast()

                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.menu_open = False

            self.update(dt)
            self.draw()

        save_data(self.save)
        pygame.quit()
        sys.exit()


if __name__ == "__main__":
    Game().run()
