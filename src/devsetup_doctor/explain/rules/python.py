from devsetup_doctor.core.models import Confidence
from devsetup_doctor.explain.models import Rule

NAME = r"[A-Za-z0-9_.\-]+"

RULES = (
    Rule(
        id="python.module_not_found",
        title="Python can't find the module “{module}”",
        patterns=(
            rf"ModuleNotFoundError: No module named ['\"](?P<module>{NAME})",
            rf"ImportError: No module named ['\"]?(?P<module>{NAME})",
        ),
        meaning="Your code tried to import `{module}`, but the Python that's running can't find it.",
        likely_cause="The package isn't installed in the environment you're using, or the wrong environment is active.",
        why="Each Python installation and virtual environment has its own packages. Installing into one doesn't make a package available in the others.",
        verify=(
            ("See which Python is running", '{python} -c "import sys; print(sys.executable)"'),
            ("Check whether that Python has the package", "{python} -m pip show {package}"),
        ),
        next_steps=(
            ("Activate the project's virtual environment", "{activate}"),
            ("If the package is still missing, install it", "python -m pip install {package}"),
            ("Add it to the project's requirements so others get it too", None),
        ),
        confidence=Confidence.CONFIRMED,
        docs_url="https://packaging.python.org/en/latest/tutorials/installing-packages/",
    ),
    Rule(
        id="python.circular_import",
        title="Two modules import each other",
        patterns=(
            rf"ImportError: cannot import name ['\"](?P<name>{NAME})['\"] from partially initialized module",
            r"most likely due to a circular import",
        ),
        meaning="Python started loading a module, and was asked for something from it before it had finished.",
        likely_cause="Two files import each other, or your file has the same name as the library it imports.",
        why="Python runs a file from top to bottom the first time it's imported. Names further down don't exist yet.",
        verify=(
            ("Read the traceback for a file that appears twice", None),
            (
                "Check for files in your project named after a library, such as random.py or flask.py",
                None,
            ),
        ),
        next_steps=(
            ("Rename your file if it shares a library's name", None),
            ("Otherwise, move the shared code into a third module", None),
            ("Or move one import inside the function that needs it", None),
        ),
        confidence=Confidence.CONFIRMED,
        supersedes=("python.cannot_import_name",),
    ),
    Rule(
        id="python.cannot_import_name",
        title="“{name}” isn't in the module being imported",
        patterns=(
            rf"ImportError: cannot import name ['\"](?P<name>{NAME})['\"](?: from ['\"](?P<module>{NAME})['\"])?",
        ),
        meaning="Python found the module, but it doesn't contain `{name}`.",
        likely_cause="The installed version of the package is newer or older than the code expects.",
        why="Libraries rename and remove things between major versions, so example code can go out of date.",
        verify=(("Check the installed version", "{python} -m pip show {package}"),),
        next_steps=(
            ("Look for `{name}` in the package's changelog", None),
            ("Install the version your project asks for, or update the import", None),
        ),
        defaults={"module": "the package", "package": "PACKAGE"},
    ),
    Rule(
        id="python.externally_managed",
        title="This Python is managed by your operating system",
        patterns=(r"error: externally-managed-environment",),
        meaning="pip refused to install into a Python that your system's package manager looks after.",
        likely_cause="You ran pip without a virtual environment.",
        why="Homebrew and most Linux distributions rely on this Python. Changing its packages could break other programs.",
        verify=(("See which Python pip belongs to", "{python} -m pip --version"),),
        next_steps=(
            ("Create a virtual environment in your project", "{python} -m venv .venv"),
            ("Activate it", "{activate}"),
            ("Install your packages there", None),
            ("For command-line tools, use pipx or `uv tool install` instead", None),
        ),
        confidence=Confidence.CONFIRMED,
        docs_url="https://packaging.python.org/en/latest/specifications/externally-managed-environments/",
    ),
    Rule(
        id="python.requires_python",
        title="The package doesn't support your Python version",
        patterns=(
            rf"(?:Package|ERROR: Package) ['\"]?(?P<package>{NAME})['\"]? requires a different Python: (?P<actual>[\d.]+) not in",
            r"requires a different Python",
            r"requires Python [<>=!~]",
            r"Ignored the following versions that require a different python version",
        ),
        meaning="The installer found the package, but it isn't made for the Python you're using.",
        likely_cause="Your Python is older than the package needs, or so new that it isn't supported yet.",
        why="Each release declares which Python versions it supports, and pip enforces that.",
        verify=(
            ("Check your Python version", "{python} --version"),
            ("Look at “Requires: Python” on the package's PyPI page", None),
        ),
        next_steps=(
            ("Create the virtual environment again with a compatible Python", None),
            ("Or choose an older release of the package that supports yours", None),
        ),
        confidence=Confidence.CONFIRMED,
        supersedes=("python.no_matching_distribution",),
    ),
    Rule(
        id="python.no_matching_distribution",
        title="pip can't find a version of “{package}” to install",
        patterns=(
            rf"No matching distribution found for (?P<package>{NAME})",
            rf"Could not find a version that satisfies the requirement (?P<package>{NAME})",
        ),
        meaning="No available release of `{package}` fits your Python, your computer and the version you asked for.",
        likely_cause="The name is misspelled, the version doesn't exist, or your Python version isn't supported.",
        why="pip hides releases that can't work for you, so an unsupported package looks the same as one that doesn't exist.",
        verify=(
            ("Check your Python version", "{python} --version"),
            ("List the versions pip can see", "{python} -m pip index versions {package}"),
        ),
        next_steps=(
            ("Check the spelling on https://pypi.org", None),
            ("Compare the package's supported Python versions with yours", None),
            ("If every package fails this way, check your network or proxy", None),
        ),
    ),
    Rule(
        id="python.resolution_conflict",
        title="Your packages need versions that can't be combined",
        patterns=(
            r"ResolutionImpossible",
            r"Cannot install .+ because these package versions have conflicting dependencies",
            r"pip's dependency resolver does not currently take into account",
            r"No solution found when resolving dependencies",
            r"SolverProblemError",
        ),
        meaning="Two packages need different versions of the same thing, and no single version suits both.",
        likely_cause="One of your packages is pinned to a version that's too old or too new for the others.",
        why="A Python environment can only hold one version of each package.",
        verify=(
            ("Read the lines above the error. They name both packages", None),
            ("Check what's installed now", "{python} -m pip check"),
        ),
        next_steps=(
            ("Loosen the exact version (==) of one of the packages named", None),
            ("Install everything in one command so pip can choose versions together", None),
            (
                "Start again in a new virtual environment if this one has been changed many times",
                None,
            ),
        ),
        confidence=Confidence.CONFIRMED,
        docs_url="https://pip.pypa.io/en/stable/topics/dependency-resolution/",
    ),
    Rule(
        id="python.build_failed",
        title="A package failed to build on your computer",
        patterns=(
            r"Failed building wheel for",
            r"error: subprocess-exited-with-error",
            r"Microsoft Visual C\+\+ [\d.]+ or greater is required",
            r"error: command '.*(?:gcc|clang|cc|cl\.exe)' failed",
        ),
        meaning="pip had to compile a package from source, and that failed.",
        likely_cause="There's no prebuilt version for your Python, and a compiler or system library is missing.",
        why="Popular packages include prebuilt files for common Python versions. A very new Python may not have them yet.",
        verify=(
            ("Check your Python version", "{python} --version"),
            ("Scroll up to the first error. It often names a missing file or program", None),
        ),
        next_steps=(
            (
                "Update pip, which helps it find prebuilt files",
                "python -m pip install --upgrade pip",
            ),
            ("Try a Python version that is one release older", None),
            ("If you do need to compile it, install your system's build tools", None),
        ),
    ),
    Rule(
        id="python.no_pip",
        title="This Python doesn't have pip",
        patterns=(
            r"No module named pip\b",
            r"No module named ensurepip",
            r"ensurepip is not available",
        ),
        meaning="The interpreter you used doesn't include pip, or can't set it up.",
        likely_cause="Your Linux distribution packages pip and venv separately, or the environment was created without pip.",
        why="Debian and Ubuntu split parts of Python into python3-pip and python3-venv.",
        verify=(
            ("Check which Python is running", '{python} -c "import sys; print(sys.executable)"'),
        ),
        next_steps=(
            (
                "On Debian or Ubuntu, install the missing parts",
                "sudo apt install python3-pip python3-venv",
            ),
            ("Elsewhere, restore pip from Python itself", "{python} -m ensurepip --upgrade"),
        ),
        confidence=Confidence.CONFIRMED,
        supersedes=("python.module_not_found",),
    ),
    Rule(
        id="python.bad_interpreter",
        title="The script points to a Python that no longer exists",
        patterns=(
            r"bad interpreter: No such file or directory",
            r"Fatal error in launcher: Unable to create process",
            r"dyld.*Library not loaded.*Python",
        ),
        meaning="A command inside an environment was created for a Python that has been moved or removed.",
        likely_cause="The virtual environment was moved or renamed, or Python was upgraded or uninstalled.",
        why="Virtual environments store full paths to Python, so they can't be moved.",
        verify=(("See which Python the environment expects", "cat .venv/pyvenv.cfg"),),
        next_steps=(
            ("Rename the old environment", "mv .venv .venv-old"),
            ("Create a new one", "{python} -m venv .venv"),
            ("Install the project's packages into it again", None),
        ),
        supersedes=("general.no_such_file",),
    ),
    Rule(
        id="python.syntax_version",
        title="Python doesn't understand this syntax",
        patterns=(
            r"^SyntaxError: (?:invalid syntax|expected ':')",
            r"SyntaxError: Missing parentheses in call to 'print'",
            r"TypeError: unsupported operand type\(s\) for \|: 'type'",
        ),
        meaning="Python reached code that isn't valid for the version that's running.",
        likely_cause="There's a typing mistake, or the code was written for a different Python version.",
        why="Features such as `match` (3.10) and `X | None` types (3.10) are errors in older versions.",
        verify=(
            ("Check your Python version", "{python} --version"),
            ("Look at the line shown, and the one before it", None),
        ),
        next_steps=(
            ("Fix the missing bracket, colon or quote if there is one", None),
            ("Otherwise, run the project with the Python version it requires", None),
        ),
        confidence=Confidence.POSSIBLE,
    ),
)
