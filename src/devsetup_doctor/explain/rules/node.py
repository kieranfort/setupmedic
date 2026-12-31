from devsetup_doctor.core.models import Confidence
from devsetup_doctor.explain.models import Rule

PACKAGE = r"(?:@[A-Za-z0-9_.\-]+/)?[A-Za-z0-9_\-][A-Za-z0-9_.\-]*"

RULES = (
    Rule(
        id="node.local_module",
        title="Node.js can't find one of your own files",
        patterns=(
            r"Cannot find module ['\"](?:\.{1,2}|/|[A-Za-z]:\\)",
            r"Module not found: (?:Error: )?Can't resolve ['\"]\.{1,2}/",
        ),
        meaning="An import points to a file that isn't at that path.",
        likely_cause="The path or file name is wrong, or the file hasn't been built yet.",
        why="Paths are relative to the file doing the importing. macOS and Windows usually ignore upper and lower case in names, but Linux doesn't.",
        verify=(
            ("Compare the path in the error with the real file, including capital letters", None),
        ),
        next_steps=(
            ("Correct the path or the file name", None),
            ("If it points into dist or build, run the project's build first", None),
            ("Add the file extension if the project uses ES modules", None),
        ),
        supersedes=("node.module_not_found",),
    ),
    Rule(
        id="node.module_not_found",
        title="Node.js can't find the package “{package}”",
        patterns=(
            rf"Cannot find (?:module|package) ['\"](?P<package>{PACKAGE})",
            rf"Can't resolve ['\"](?P<package>{PACKAGE})",
            rf"Failed to resolve import ['\"](?P<package>{PACKAGE})",
        ),
        meaning="Your code uses `{package}`, but it isn't in the project's node_modules folder.",
        likely_cause="The project's packages haven't been installed, or this one isn't listed in package.json.",
        why="node_modules isn't stored in Git, so packages must be installed on each computer and after each change to package.json.",
        verify=(("Check whether it's installed", "npm ls {package}"),),
        next_steps=(
            ("Install everything the project lists", "npm install"),
            ("If it isn't in package.json, add it", "npm install {package}"),
            ("Restart the development server", None),
        ),
        confidence=Confidence.CONFIRMED,
        docs_url="https://nodejs.org/api/modules.html#all-together",
    ),
    Rule(
        id="node.eresolve",
        title="npm can't find versions that work together",
        patterns=(
            r"\bERESOLVE\b",
            r"unable to resolve dependency tree",
            r"Conflicting peer dependency",
        ),
        meaning="A package needs a different version of something your project already uses.",
        likely_cause="A framework was upgraded, and one of its plugins doesn't support the new version yet.",
        why="Plugins list the versions of their host they were tested with, as peer dependencies. npm stops when they disagree.",
        verify=(
            (
                "Read the lines starting “Found:” and “Could not resolve”. They name both sides",
                None,
            ),
        ),
        next_steps=(
            ("Look for a newer release of the plugin that supports your version", None),
            ("Otherwise, use the framework version that the plugin supports", None),
            ("Avoid --force and --legacy-peer-deps, which hide the problem", None),
        ),
        confidence=Confidence.CONFIRMED,
        docs_url="https://docs.npmjs.com/cli/configuring-npm/package-json#peerdependencies",
    ),
    Rule(
        id="node.engine",
        title="A package needs a different Node.js version",
        patterns=(
            r"\bEBADENGINE\b",
            r"Unsupported engine",
            r"The engine \"node\" is incompatible",
            r"requires? (?:a )?Node(?:\.js)? (?:version )?[v>=^~\d]",
            r"ERR_PNPM_UNSUPPORTED_ENGINE",
        ),
        meaning="The Node.js you're running is outside the range the package supports.",
        likely_cause="Your Node.js is older than the project or package needs.",
        why="Packages use newer Node.js features, and say so in the “engines” field of package.json.",
        verify=(
            ("Check your version", "node --version"),
            ("Compare it with “required” in the error", None),
        ),
        next_steps=(
            ("Switch to a version in the required range. With nvm, use", "nvm install --lts"),
            ("Install the packages again", "npm install"),
        ),
        confidence=Confidence.CONFIRMED,
    ),
    Rule(
        id="node.lock_out_of_sync",
        title="package.json and the lockfile don't match",
        patterns=(
            r"npm ci.{0,40}can only install packages when your package\.json and package-lock\.json",
            r"ERR_PNPM_OUTDATED_LOCKFILE",
            r"Your lockfile needs to be updated",
            r"The lockfile would have been modified by this install",
        ),
        meaning="The installer was told to follow the lockfile exactly, but it doesn't match package.json.",
        likely_cause="package.json was edited without updating the lockfile, or a merge kept only one of them.",
        why="Exact installs are used in CI to make sure everyone gets the same versions.",
        verify=(
            ("See what changed recently", "git log --oneline -5 -- package.json package-lock.json"),
        ),
        next_steps=(
            ("Update the lockfile", "npm install"),
            ("Commit both files together", None),
        ),
        confidence=Confidence.CONFIRMED,
        docs_url="https://docs.npmjs.com/cli/commands/npm-ci",
    ),
    Rule(
        id="node.missing_script",
        title="package.json has no script called “{script}”",
        patterns=(
            r"Missing script: ['\"]?(?P<script>[A-Za-z0-9_:.\-]+)",
            r"ERR_PNPM_NO_SCRIPT.*Missing script: (?P<script>[A-Za-z0-9_:.\-]+)",
        ),
        meaning="You asked for the script `{script}`, but the project doesn't define it.",
        likely_cause="The script has another name, or you're in the wrong folder.",
        why="Each project chooses its own script names. Common ones are dev, start, build and test.",
        verify=(("List the scripts that exist", "npm run"),),
        next_steps=(
            ("Run one of the scripts in that list", None),
            ("In a repository with several projects, go to the right folder first", None),
        ),
        confidence=Confidence.CONFIRMED,
    ),
    Rule(
        id="node.no_package_json",
        title="There's no package.json here",
        patterns=(
            r"ENOENT.*package\.json",
            r"Could not read package\.json",
            r"ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND",
        ),
        meaning="The package manager looked for package.json in this folder and didn't find it.",
        likely_cause="You're in the wrong folder.",
        why="npm works on the project in the current folder.",
        verify=(("Check where you are and what's there", "pwd && ls"),),
        next_steps=(("Go to the folder that contains package.json, then try again", None),),
        confidence=Confidence.CONFIRMED,
        supersedes=("general.no_such_file",),
    ),
    Rule(
        id="node.binary_missing",
        title="A tool from node_modules isn't installed",
        patterns=(
            r"(?:sh|bash|zsh)?:?\s*(?:line )?\d*:?\s*(?P<tool>vite|next|tsc|react-scripts|webpack|eslint|jest|vitest|nuxt|astro|ts-node|nodemon|vue-cli-service|svelte-kit): (?:command )?not found",
            r"'(?P<tool>vite|next|tsc|react-scripts|webpack|eslint|jest|vitest|nuxt|astro|ts-node|nodemon)' is not recognized",
        ),
        meaning="A project script tried to start `{tool}`, which is installed with the project's packages.",
        likely_cause="The project's packages haven't been installed.",
        why="Scripts look for tools in node_modules/.bin, which only exists after an install.",
        verify=(("Check whether it's installed", "npm ls --depth=0"),),
        next_steps=(
            ("Install the project's packages", "npm install"),
            ("Run the script again", None),
        ),
        confidence=Confidence.CONFIRMED,
        supersedes=("general.command_not_found",),
    ),
    Rule(
        id="node.esm",
        title="The file mixes two JavaScript module systems",
        patterns=(
            r"Cannot use import statement outside a module",
            r"\bERR_REQUIRE_ESM\b",
            r"require is not defined in ES module scope",
        ),
        meaning="Node.js treated a file as one kind of module, but it's written as the other.",
        likely_cause="The “type” field in package.json doesn't match how the file is written.",
        why="`import` belongs to ES modules and `require` to CommonJS. Node.js decides which to use from the file extension and package.json.",
        verify=(("Look for “type” in package.json", None),),
        next_steps=(
            ('To use import, add "type": "module" to package.json, or name the file .mjs', None),
            ("To use require, name the file .cjs", None),
        ),
        confidence=Confidence.CONFIRMED,
        docs_url="https://nodejs.org/api/packages.html#determining-module-system",
    ),
    Rule(
        id="node.openssl",
        title="An old build tool doesn't work with this Node.js",
        patterns=(r"ERR_OSSL_EVP_UNSUPPORTED", r"error:0308010C:digital envelope routines"),
        meaning="A build tool asked for an outdated encryption method that Node.js 17 and later turn off.",
        likely_cause="The project uses webpack 4 or an older version of Create React App.",
        why="Node.js 17 moved to OpenSSL 3, which removed older algorithms.",
        verify=(
            ("Check your version", "node --version"),
            ("Check the webpack version", "npm ls webpack"),
        ),
        next_steps=(
            ("Upgrade the build tool to a version that uses webpack 5 or Vite", None),
            ("Avoid the --openssl-legacy-provider option except as a short-term measure", None),
        ),
        confidence=Confidence.CONFIRMED,
    ),
)
