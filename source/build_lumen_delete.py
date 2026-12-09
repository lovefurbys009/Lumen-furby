"""Build emulator-only deletion of one Lumen-owned file."""
import argparse
from pathlib import Path

import build_lumen_menu as menu

WORK = menu.ORIGIN + 0x1000
NAME = menu.ORIGIN + 0x1400
DATA = menu.ORIGIN + 0x1420
DISPLAYED = 0x0205
TEST_FILE = r"A:\LUMEN.TST"
CONFIRM, PENDING, DELETED, MISSING, FAILED = range(2, 7)
BASE_PROGRAM = menu.Program


class DeleteMenu(BASE_PROGRAM):
    def label(self, name):
        super().label(name)
        if name == "menu_input":
            self.emit(*menu.scratch_load(2, menu.PAGE), *menu.compare(2, CONFIRM))
            self.go("normal_input", unless=0x5E00)
            self.emit(*menu.read(1, menu.ANTENNA), 0xB309, menu.UP | menu.DOWN | menu.SELECT,
                      *menu.compare(1, menu.UP))
            self.go("normal_input", unless=0x5E00)
            self.emit(*menu.scratch_load(2, menu.HELD), *menu.compare(2, 0))
            self.go("normal_input", unless=0x5E00)
            self.emit(*menu.scratch_store(1, menu.HELD))
            self.go("back")
            super().label("normal_input")
        if name == "select":
            self.emit(*menu.scratch_load(1, menu.PAGE), *menu.compare(1, PENDING))
            self.go("markers", unless=0x4E00)
            self.emit(*menu.compare(1, CONFIRM))
            self.go("request_delete", unless=0x4E00)
            self.emit(*menu.compare(1, 0))
            self.go("stock_select", unless=0x5E00)
            self.emit(*menu.scratch_load(1, menu.SELECTION), *menu.compare(1, 1))
            self.go("confirm_delete", unless=0x4E00)
            self.go("stock_select")
            super().label("confirm_delete")
            self.set_page(CONFIRM)
            self.go("markers")
            super().label("request_delete")
            self.set_page(PENDING)
            self.go("markers")
            super().label("stock_select")
        if name == "menu_init":
            self.emit(*menu.load(1, 0), *menu.scratch_store(1, DISPLAYED))
        if name == "markers":
            self.emit(*menu.scratch_load(1, menu.PAGE), *menu.compare(1, CONFIRM))
            self.go("stock_markers", unless=0x1E00)
            self.emit(*menu.scratch_load(2, DISPLAYED), 0x4302)
            self.go("dark", unless=0x4E00)
            self.emit(*menu.scratch_store(1, DISPLAYED))
            self.clear_tiles("clear_delete_status")
            self.line(2, "REMOVE FILE")
            self.line(5, "LUMEN.TST")
            for page, message, hint in (
                (CONFIRM, "DELETE TEST FILE?", "3 YES   2 CANCEL"),
                (PENDING, "REMOVING...", ""),
                (DELETED, "FILE DELETED", "3 BACK"),
                (MISSING, "FILE NOT FOUND", "3 BACK"),
                (FAILED, "DELETE FAILED", "3 BACK"),
            ):
                self.emit(*menu.scratch_load(1, menu.PAGE), *menu.compare(1, page))
                self.go(f"status_{page}_end", unless=0x5E00)
                self.line(8, message)
                if hint:
                    self.line(12, hint)
                self.go("dark")
                super().label(f"status_{page}_end")
            self.go("dark")
            super().label("stock_markers")

    def set_page(self, page):
        self.emit(*menu.load(1, page), *menu.scratch_store(1, menu.PAGE))


class Worker(BASE_PROGRAM):
    def label(self, name):
        self.labels[name] = WORK + len(self.words)

    def path_call(self, address):
        self.emit(0x2042, *menu.load(2, NAME & 0xFFFF), *menu.load(3, NAME >> 16),
                  0x0908, 1, 0xD4D4, 0xD6C4, *menu.call(address), 0x0042)


def worker(seed):
    w = Worker()
    w.emit(*menu.call(0x08DB7E), 0xDCB0, 0xFE0C,
           *menu.scratch_load(1, menu.PAGE), *menu.compare(1, PENDING))
    w.go("return", unless=0x5E00)
    if seed:
        w.path_call(0x078730)
        w.emit(*menu.compare(1, 0xFFFF))
        w.go("lookup", unless=0x5E00)
        w.emit(*menu.compare(2, 0xFFFF))
        w.go("lookup", unless=0x5E00)
        # Exercise the real stock FAT write path with a two-byte test fixture.
        w.emit(0x2046, *menu.load(2, NAME & 0xFFFF), *menu.load(3, NAME >> 16),
               0x0908, 1, 0xD4D4, 0xD6D4,
               *menu.load(2, DATA & 0xFFFF), *menu.load(3, DATA >> 16), 0xD4D4, 0xD6D4,
               *menu.load(2, 2), *menu.load(3, 0), 0xD4D4, 0xD6C4,
               *menu.call(0x07868E), 0x0046)
    w.label("lookup")
    w.path_call(0x078730)
    w.emit(*menu.compare(1, 0xFFFF))
    w.go("unlink", unless=0x5E00)
    w.emit(*menu.compare(2, 0xFFFF))
    w.go("missing", unless=0x4E00)
    w.label("unlink")
    w.path_call(0x0786F4)
    w.emit(*menu.compare(1, 0))
    w.go("failed", unless=0x5E00)
    w.path_call(0x078730)
    w.emit(*menu.compare(1, 0xFFFF))
    w.go("failed", unless=0x5E00)
    w.emit(*menu.compare(2, 0xFFFF))
    w.go("failed", unless=0x5E00)
    w.emit(*menu.load(1, DELETED))
    w.go("result")
    w.label("missing")
    w.emit(*menu.load(1, MISSING))
    w.go("result")
    w.label("failed")
    w.emit(*menu.load(1, FAILED))
    w.label("result")
    w.emit(0xFE0C, *menu.scratch_store(1, menu.PAGE))
    w.label("return")
    w.emit(0x90B0, *menu.jump(0x08DB12))
    return w.finish()


def build(stock, seed=False):
    # Generate the LCD code separately from the stock FAT worker.
    image = bytearray(menu.build(stock, DeleteMenu))
    if menu.FRAME + len(menu.panel_code(DeleteMenu).words) > WORK:
        raise ValueError("The panel and FAT routines would overlap")
    menu.set_words(image, 0x08DB10, menu.jump(WORK), menu.call(0x08DB7E))
    menu.set_words(image, WORK, worker(seed))
    menu.set_words(image, NAME, tuple(map(ord, TEST_FILE + "\0")))
    menu.set_words(image, DATA, (0x4C44,) if seed else (0,))
    return bytes(image)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed-test-file", action="store_true")
    args = parser.parse_args()
    with args.output.open("xb") as output:
        output.write(build(args.stock.read_bytes(), args.seed_test_file))
