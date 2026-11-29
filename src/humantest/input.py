import random
import string


class BrowserInput:
    def __init__(self, page, human):
        self.page = page
        self.human = human
        self.position = (0.0, 0.0)

    def pause(self):
        if self.human:
            self.page.wait_for_timeout(random.randint(75, 210))

    def click(self, target):
        target.scroll_into_view_if_needed()
        box = target.bounding_box()
        if box is None:
            raise ValueError("target has no visible bounding box")
        end_x = box["x"] + box["width"] / 2
        end_y = box["y"] + box["height"] / 2
        if self.human:
            start_x, start_y = self.position
            bend = min(30, abs(end_x - start_x) / 4 + abs(end_y - start_y) / 4)
            control_x = (start_x + end_x) / 2 + random.uniform(-bend, bend)
            control_y = (start_y + end_y) / 2 + random.uniform(-bend, bend)
            for segment in range(1, 19):
                t = segment / 19
                remain = 1 - t
                jitter = random.uniform(-0.65, 0.65)
                self.page.mouse.move(
                    remain ** 2 * start_x + 2 * remain * t * control_x + t ** 2 * end_x + jitter,
                    remain ** 2 * start_y + 2 * remain * t * control_y + t ** 2 * end_y + jitter,
                )
                self.page.wait_for_timeout(random.randint(4, 11))
        self.page.mouse.click(end_x, end_y)
        self.position = end_x, end_y

    def type(self, target, value, secret):
        self.click(target)
        self.page.keyboard.press("ControlOrMeta+a")
        self.page.keyboard.press("Backspace")
        if not self.human:
            self.page.keyboard.insert_text(value)
            return
        for character in value:
            if not secret and character in string.ascii_letters and random.random() < 0.04:
                self.page.keyboard.type(random.choice(string.ascii_lowercase))
                self.page.wait_for_timeout(random.randint(45, 90))
                self.page.keyboard.press("Backspace")
            self.page.keyboard.type(character)
            self.page.wait_for_timeout(random.randint(27, 80))

    def scroll(self, pixels):
        if not self.human:
            self.page.mouse.wheel(0, pixels)
            return
        remaining = pixels
        for weight in range(8, 0, -1):
            delta = remaining if weight == 1 else round(pixels * weight / 36)
            self.page.mouse.wheel(0, delta)
            remaining -= delta
            self.page.wait_for_timeout(random.randint(17, 30))
