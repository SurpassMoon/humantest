import fnmatch
from time import monotonic
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import TimeoutError as BrowserTimeout
from playwright.sync_api import expect, sync_playwright

from .input import BrowserInput
from .model import Model, ModelError
from .report import Entry, Report
from .spec import SpecError, bind, from_inputs


def locator(page, target):
    if "role" in target:
        if "name" in target:
            return page.get_by_role(target["role"], name=target["name"], exact=True)
        return page.get_by_role(target["role"])
    if "label" in target:
        return page.get_by_label(target["label"], exact=True)
    return page.get_by_text(target["text"], exact=True)


def redact(text, secrets):
    for secret in sorted(set(secrets) - {""}, key=len, reverse=True):
        text = text.replace(secret, "[redacted]")
    return text


class Runner:
    def __init__(self, page, actions, url, human, timeout, report):
        self.page = page
        self.actions = actions
        self.url = url
        self.timeout = timeout
        self.report = report
        self.model = Model()
        self.input = BrowserInput(page, human)
        self.outputs = {}
        self.secrets = []

    def resolved_target(self, raw, inputs):
        return {key: from_inputs(value, inputs) for key, value in raw.items()}

    def actionable(self, target, operation):
        control = locator(self.page, target)
        control.click(trial=True, timeout=self.timeout)
        if operation == "type":
            expect(control).to_be_editable(timeout=self.timeout)
        return control

    def choose_target(self, target, operation, secret):
        try:
            return self.actionable(target, operation), ""
        except BrowserTimeout as original:
            if secret or not self.model.key:
                raise
            try:
                snapshot = self.page.locator("body").aria_snapshot(timeout=self.timeout)
                sanitized = {key: redact(value, self.secrets) for key, value in target.items()}
                suggestion = self.model.repair(sanitized, redact(snapshot, self.secrets)[:12000], operation)
                if suggestion is None or suggestion == target:
                    raise original
                control = self.actionable(suggestion, operation)
            except (BrowserError, ModelError) as error:
                if error is original:
                    raise
                raise SpecError(f"{original}\nSelector repair: {error}") from None
            return control, f"Selector repair: {target} → {suggestion}"

    def step(self, step, inputs, secret_names):
        op = step["op"]
        value = from_inputs(step.get("value", ""), inputs)
        if op == "goto":
            destination = urljoin(self.url, value)
            if urlsplit(destination).scheme not in {"http", "https"}:
                raise SpecError("goto requires an HTTP or HTTPS URL")
            self.page.goto(destination, wait_until="domcontentloaded")
        elif op == "press":
            self.page.keyboard.press(value)
        elif op == "scroll":
            self.input.scroll(step["pixels"])
        else:
            target = self.resolved_target(step["target"], inputs)
            secret = any(inputs[key] and inputs[key] in value for key in secret_names)
            control, note = self.choose_target(target, op, secret)
            if op == "click":
                self.input.click(control)
            else:
                self.input.type(control, value, secret)
            return note
        return ""

    def check(self, check, inputs):
        op = check["op"]
        value = from_inputs(check.get("value", ""), inputs)
        if op == "url":
            try:
                self.page.wait_for_url(lambda current: fnmatch.fnmatchcase(current, value),
                                       timeout=self.timeout, wait_until="domcontentloaded")
            except BrowserTimeout:
                raise SpecError(f"expected URL matching {value!r}, got {self.page.url!r}") from None
        else:
            target = locator(self.page, self.resolved_target(check["target"], inputs))
            if op == "visible":
                expect(target).to_be_visible(timeout=self.timeout)
            else:
                expect(target).to_contain_text(value, timeout=self.timeout)
        return ""

    def record(self, label, callback, screenshot):
        start = monotonic()
        error = note = image = ""
        try:
            note = callback()
        except (BrowserError, AssertionError, ValueError) as exception:
            error = redact(str(exception), self.secrets)
        elapsed = monotonic() - start
        if screenshot or error:
            filename = f"{len(self.report.entries) + 1:03d}.png"
            try:
                self.page.screenshot(path=self.report.path / filename, timeout=max(self.timeout, 5000),
                                     mask=[self.page.locator("input")])
                image = filename
            except BrowserError as exception:
                details = redact(str(exception), self.secrets)
                error = f"{error}\nScreenshot capture failed: {details}".strip()
        self.report.add(Entry(label, elapsed, error, image, redact(note, self.secrets)))
        return not error

    def run(self, case, tracing):
        for index, item in enumerate(case.steps, 1):
            name = item["use"]
            action = self.actions[name]
            prefix = f"case step {index} / {name}"
            secret_names = {key for key, rule in action.get("inputs", {}).items() if rule.get("secret")}
            evidence = action.get("evidence", {})
            screenshot = evidence.get("screenshot", True)
            try:
                inputs = bind(action, item.get("with", {}), self.outputs)
                self.secrets.extend(inputs[key] for key in secret_names)
            except SpecError as error:
                self.record(f"{prefix} inputs", lambda: raise_error(error), screenshot)
                return
            grouped = evidence.get("trace", True)
            if grouped:
                tracing.group(prefix)
            try:
                for number, step in enumerate(action["steps"], 1):
                    if not self.record(f"{prefix} step {number} ({step['op']})",
                                       lambda: self.step(step, inputs, secret_names), screenshot):
                        return
                    self.input.pause()
                for number, check in enumerate(action["success"], 1):
                    if not self.record(f"{prefix} success {number} ({check['op']})",
                                       lambda: self.check(check, inputs), screenshot):
                        return
                try:
                    self.outputs[name] = {key: from_inputs(value, inputs)
                                          for key, value in action.get("outputs", {}).items()}
                except SpecError as error:
                    self.record(f"{prefix} outputs", lambda: raise_error(error), screenshot)
                    return
            finally:
                if grouped:
                    tracing.group_end()


def raise_error(error):
    raise error


def run_case(case, actions, url, *, human, headed, timeout, reports):
    if urlsplit(url).scheme not in {"http", "https"} or not urlsplit(url).netloc:
        raise SpecError("--url requires an absolute HTTP or HTTPS URL")
    report = Report(reports, case.name)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=not headed)
            try:
                context = browser.new_context()
                context.set_default_timeout(timeout)
                context.tracing.start(screenshots=True, snapshots=True)
                try:
                    runner = Runner(context.new_page(), actions, url, human, timeout, report)
                    runner.run(case, context.tracing)
                finally:
                    context.tracing.stop(path=report.path / "trace.zip")
            finally:
                browser.close()
    except BrowserError as error:
        secrets = runner.secrets if "runner" in locals() else []
        report.add(Entry("browser or trace", 0, redact(str(error), secrets)))
    finally:
        print(f"Report: {report.write()}", flush=True)
    return 1 if any(entry.error for entry in report.entries) else 0
