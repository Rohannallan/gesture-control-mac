"""His projects and his storage, as asked for at the electronics bench: kept, opened, put in spaces, and combined.

What was built in one project gets into another as a module (circuit_module.py), and there is one of each in storage:
make the blinker better, and it is better in every project that has one. The files are circuit_project.py's.
"""

import subprocess
from pathlib import Path

from gesture_control import circuit_project
from gesture_control.arduino import sketches
from gesture_control.circuit_library import MODULES, base_of, kind_of
from gesture_control.circuit_module import cut, modules_in
from gesture_control.circuit_parts import BOARD
from gesture_control.workshop_words import steps, understood

LAST = circuit_project.LAST
ASKED = ("save", "open project", "projects", "shelf", "export", "new project", "move project", "add project",
         "take from", "store", "edit module", "used in", "program", "programs", "edit program",
         "ready robot")
_READY = Path(__file__).parent / "builds"  # what comes with the bench
SHELF = 8  # projects shown at once
_NO_NAME = "Say its name too, such as: {}"


class Desk:
    """`folder`: where his projects are."""

    def __init__(self, folder):
        self.folder = folder
        self._edited = {}  # Arduino -> (the file its program is in while he works on it, when that was last changed)
        self.unread = []  # what is in storage and cannot be read
        self._learnt = set()  # the lessons he has done, as they are kept

    def begin(self, shop):
        """Gets out what is in storage and the lessons he has done, for a bench that has just been opened."""
        self.unread = circuit_project.open_storage(self.folder)
        try:
            self._learnt = circuit_project.learnt(self.folder)
        except (OSError, ValueError, KeyError, TypeError):
            self._learnt = set()
            self.unread.append("the lessons you have done")
        shop.learnt = set(self._learnt)
        shop.renewed()

    def note(self, shop):
        """Keeps the lessons he has done, when there is one more."""
        if self.folder is not None and shop.learnt != self._learnt:
            circuit_project.keep_learnt(self.folder, shop.learnt)
            self._learnt = set(shop.learnt)

    def asked(self, shop, command, what):
        """Does it. What to say, or None."""
        if self.folder is None:
            return "There is nowhere to keep projects"
        if shop.held_parts():
            return "Let go of it first"
        if command != "shelf":
            shop.shelf = None
        if "program" not in command:
            shop.program = None
        try:
            return getattr(self, command.replace(" ", "_"))(shop, what)
        except ValueError as error:  # in words for him
            return str(error)
        except OSError as error:
            return f"I could not write it: {error}"

    def _mine(self):
        return [name for name in circuit_project.saved(self.folder) if name != LAST]

    def _one(self, said):
        """The project that is meant. Raises ValueError, in words for him."""
        mine = self._mine()
        asked = said if said in mine else circuit_project.folder_name(said or "") or ""
        found = circuit_project.found([*mine, LAST], asked)
        if len(found) > 1:
            raise ValueError(f"There are several: {', '.join(name.replace('/', ' ') for name in found)}. Say which")
        if not found:
            raise ValueError(f"There is no project called {said}" + (f". There are: {_listed(mine)}" if mine else ""))
        return found[0]

    def _module_name(self, said):
        """A name that a module can have. Raises ValueError, in words for him."""
        name = circuit_project.folder_name(said or "")
        if name is None:
            raise ValueError(_NO_NAME.format("store this as blinker"))
        if name[-1].isdigit():
            raise ValueError("A name in storage cannot end with a number: those count the copies. Say another")
        if (name not in MODULES and kind_of(name) is not None or {"in", "of"} & set(name.split())
                or name not in MODULES and (steps(f"Ruby, {name}", (BOARD,), (), alone=False)
                                            or understood(f"give me a {name}", (BOARD,)))):
            raise ValueError(f"{name.capitalize()} means something else here already. Say another name")
        return name

    # Projects

    def projects(self, shop, what):
        mine = self._mine()
        if not mine:
            return "No project is saved yet. Say: save this as, and a name"
        self.shelf(shop, None)
        return f"Your projects: {_listed(mine)}"

    def shelf(self, shop, what):
        """Shows his projects to choose from, the newest first, or puts them away again."""
        if shop.shelf is not None:
            shop.shelf = None
            return None
        mine = self._mine()
        if not mine:
            return "No project is saved yet. Say: save this as, and a name"
        uses = circuit_project.uses(self.folder)
        shop.shelf = [(name, f"has {', '.join(sorted(uses[name]))}" if uses[name] else "") for name in mine[:SHELF]]
        return None

    def open_project(self, shop, what):
        name = self._one(what)
        layout = circuit_project.load(self.folder, name)
        self._lay_out(shop, layout, None if name == LAST else name)
        return f"Here is {_spoken(name)}. The power is off"

    def ready_robot(self, shop, what):
        self._lay_out(shop, circuit_project.load(_READY, "robot"), None)
        shop.go(True)
        return ("A robot with two wheels, wired and with a program that avoids walls. Say: switch it on. "
                "Say: back to the table, to see how it is made")

    def _lay_out(self, shop, layout, project):
        """Puts a build on the bench, and keeps the one that is there if it is a project."""
        self._keep(shop)
        self._edited.clear()
        shop.lesson = shop.editing = None
        shop.lay_out(layout)
        shop.project = project

    def _keep(self, shop):
        if shop.project is not None and shop.editing is None and shop.lesson is None:
            circuit_project.save(self.folder, shop.project, shop.layout())

    def new_project(self, shop, what):
        called, space = what
        name = circuit_project.folder_name(called or "")
        if name is None:
            return _NO_NAME.format("new project, robot arm")
        space = circuit_project.folder_name(space or "")
        if circuit_project.STORAGE in (space or name, name) or LAST in (space, name):
            return "That name is taken. Say another name"
        whole = f"{space}/{name}" if space else name
        if whole in self._mine():
            return f"There is a project called {_spoken(whole)} already. Say: open project {_spoken(whole)}"
        if space in self._mine():
            return f"{space.capitalize()} is a project, not a space. Say another name for the space"
        if any(other.startswith(f"{whole}/") for other in self._mine()):
            return f"{name.capitalize()} is a space. Say another name for the project"
        if shop.lesson is not None:
            shop.know()
        self._lay_out(shop, shop.empty_bench(), whole)
        circuit_project.save(self.folder, whole, shop.layout())
        return f"New project: {_spoken(whole)}. The bench is empty, and what you build is kept by itself"

    def save(self, shop, what):
        if not any(shop.placed(name) for name in shop.devices):
            return "Nothing is on the board yet"
        mine = self._mine()
        name = circuit_project.folder_name(what or "") or shop.project or next(
            f"build {i}" for i in range(1, 10_000) if f"build {i}" not in mine)
        if circuit_project.found(mine, name) and what and name != shop.project:
            return f"There is a project called {name} already. Say another name"
        if name in (circuit_project.STORAGE, LAST) or any(other.startswith(f"{name}/") for other in mine):
            return "That name is taken. Say another name"
        circuit_project.save(self.folder, name, shop.layout())
        shop.project, shop.editing = name, None
        return f"Saved: {_spoken(name)}"

    def export(self, shop, what):
        """Writes it out, if there is something. What to say; the picture is the Bench's to take."""
        said = self.save(shop, what)
        if not said.startswith("Saved"):
            return said
        circuit_project.export(shop, self.folder, shop.project)
        return (f"Written to projects, {_spoken(shop.project)}: a build guide, the parts list, the wiring, the circuit "
                "for KiCad and SPICE, and the bench in 3D")

    def move_project(self, shop, what):
        if shop.project is None:
            return "This is no project yet. Say: save this as, and a name"
        space = circuit_project.folder_name(what[0] or "")
        if space in (None, circuit_project.STORAGE, LAST):
            return "Say which space, such as: move this project to robots"
        self._keep(shop)
        shop.project = circuit_project.move(self.folder, shop.project, space)
        return f"It is in {space} now, with {_listed(one for one in self._mine() if one.startswith(f'{space}/'))}"

    # Programs

    def _programs(self, shop):
        """{name: source} of those that come with the bench, and of the files in his project."""
        mine = {} if shop.project is None else {
            circuit_project.folder_name(path.stem): path.read_text(encoding="utf-8")
            for path in (Path(self.folder) / shop.project).glob("*.ino")}
        return {**sketches(), **mine}

    def programs(self, shop, what):
        return f"There are: {', '.join(self._programs(shop))}. Say: load fade on the Arduino"

    def program(self, shop, what):
        """Puts a program on an Arduino: one by its name, or one that Ruby wrote, the third of `what`."""
        board, called, source = (*what, None)[:3]
        board = shop.asking.arduino(board)
        if source is None:
            there, name = self._programs(shop), circuit_project.folder_name(called or "")
            if name is None:
                return f"Say which program. There are: {', '.join(there)}"
            if name not in there:
                return f"There is no program {name}. There are: {', '.join(there)}"
            source = there[name]
        self._edited.pop(board, None)
        shop.load(board, source)
        return f"Making the program {called} for the {board}" if called else f"Making the program for the {board}"

    def edit_program(self, shop, what):
        board = shop.asking.arduino(what)
        path = circuit_project.save(self.folder, shop.project or LAST, shop.layout()) / f"{board}.ino"
        path.write_text(shop.programs()[board], encoding="utf-8")
        self._edited[board] = path, path.stat().st_mtime
        subprocess.run(["/usr/bin/open", "-t", str(path)], check=False)
        return f"It is open in your editor. Each time you save it, it goes on the {board}"

    def look(self, shop):
        """Puts a program that he has saved in his editor on its Arduino."""
        for board, (path, when) in list(self._edited.items()):
            if board not in shop.devices or not path.exists():
                del self._edited[board]
            elif (now := path.stat().st_mtime) != when:
                self._edited[board] = path, now
                shop.remember()
                shop.state.turned[board] = path.read_text(encoding="utf-8")

    # Storage

    def store(self, shop, what):
        """Makes a module of what is on the board, or of some parts, and puts it in storage."""
        things, called = what or ([], None)
        name = self._module_name(called or shop.editing)
        was = MODULES[name].inside if name in MODULES else None
        if was is not None and shop.editing != name:
            return (f"There is a {name} in storage already. Say: open the {name}, to change it, or store this under "
                    "another name")
        module = shop.asking.cut(things, was, shop.project)
        self._check(name, was, module)
        circuit_project.store(self.folder, name, module)
        shop.renewed()
        shop.editing = None if was is None else name
        if was is None:
            return f"In storage: {name}. Its pins are {', '.join(module.pins)}. Say: give me a {name}"
        others = self._with(name)
        return f"The {name} is changed" + (f", in {_listed(others)} too" if others else "")

    def _check(self, name, was, module):
        """Raises ValueError when a module would break what there is."""
        if name in modules_in(module.layout["devices"]):
            raise ValueError(f"There is a {name} in it. A thing cannot be inside itself")
        gone = [pin for pin in (was.pins if was else ()) if pin not in module.pins]
        if gone and (others := self._with(name)):
            raise ValueError(f"It has no {gone[0]} any more, and {_listed(others)} may need that. Put it back, or "
                             "store this under another name")

    def _with(self, name):
        """The projects that have a module, and the modules that do."""
        return [*(project for project, has in circuit_project.uses(self.folder).items() if name in has
                  and project != LAST),
                *(other for other, kind in MODULES.items() if name in modules_in(kind.inside.layout["devices"]))]

    def edit_module(self, shop, what):
        name = base_of(what)
        self._lay_out(shop, MODULES[name].inside.layout, None)
        shop.editing = name
        return f"This is the {name}, opened up. Change it, then say: store it"

    def used_in(self, shop, what):
        name, module = base_of(what), MODULES[base_of(what)].inside
        others = self._with(name)
        began = f"The {name} was first built in {_spoken(module.made_in)}. " if module.made_in else ""
        return began + (f"It is used in {_listed(others)}" if others else f"Nothing uses the {name} yet")

    def add_project(self, shop, what):
        """Puts the whole of another project into this one, as a module."""
        name = self._one(what[0])
        if name == shop.project:
            return "That is the one that is open"
        return self._bring(shop, name, None, name.split("/")[-1])

    def take_from(self, shop, what):
        """Takes a part, or several as they are joined there, out of another project and puts them on this bench."""
        things, said, called = what
        name = self._one(said)
        layout = circuit_project.load(self.folder, name)
        there = {thing: next((one for one in layout["devices"] if thing in (one, base_of(one))), None)
                 for thing in things}
        if None in there.values():
            return f"There is no {next(thing for thing, one in there.items() if one is None)} in {_spoken(name)}"
        if len(there) > 1:
            return self._bring(shop, name, set(there.values()), called or f"{name.split('/')[-1]} piece")
        one = next(iter(there.values()))
        shop.remember()
        made = shop.add(base_of(one))
        if made is None:
            return "There is no room on the mat for another"
        if one in layout["turned"]:
            shop.state.turned[made] = layout["turned"][one]
        shop.work_out()
        return f"On the mat: {made}, as in {_spoken(name)}"

    def _bring(self, shop, project, chosen, called):
        if shop.lesson is not None:
            shop.know()
        name = self._module_name(called)
        module = cut(circuit_project.load(self.folder, project), chosen, made_in=project)
        if name in MODULES:
            if chosen is not None or MODULES[name].inside.made_in != project:
                return f"There is another {name} in storage already. Say: store that project as, and another name"
        else:
            self._check(name, None, module)
            circuit_project.store(self.folder, name, module)
            shop.renewed()
        shop.remember()
        made = shop.add(name)
        shop.work_out()
        return f"On the mat: {made}, one piece with the pins {', '.join(MODULES[name].device.ends)}"


def _spoken(name):
    """ "robots/arm" as it is said."""
    space, _, last = name.rpartition("/")
    return f"{last} in {space}" if space else last


def _listed(names):
    return ", ".join(_spoken(name) for name in names)
