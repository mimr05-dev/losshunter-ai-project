# PyInstaller recipe for the desktop app: Python, the backend, PostgreSQL with pgvector, Node.js and the website.
# Run from the project folder after building the website (cd web && npm run build):
#   python -m PyInstaller --noconfirm --clean --distpath build/pyinstaller --workpath build/work installer/losshunter.spec
import os
import shutil
import sys

import pgserver
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

ROOT = os.path.dirname(SPECPATH)
WEB = os.path.join(ROOT, "web", ".output")
if not os.path.isfile(os.path.join(WEB, "server", "index.mjs")):
    raise SystemExit("Build the website first: cd web && npm ci && npm run build")
NODE = shutil.which("node")
if not NODE:
    raise SystemExit("Node.js 22 must be on PATH; its node executable is bundled into the app")

datas = [
    (WEB, "web"),
    (NODE, "node"),
    (os.path.join(ROOT, "config", "demo", "factory.yaml"), os.path.join("config", "demo")),
    (os.path.join(ROOT, "config", "disposable_domains.txt"), "config"),
]
binaries = []
hiddenimports = (
    collect_submodules("uvicorn")
    + collect_submodules("losshunter")
    + collect_submodules("langchain_openai")
    + collect_submodules("pgvector")
    + ["psycopg_binary", "tiktoken_ext", "tiktoken_ext.openai_public", "email_validator"]
)
datas.append((os.path.join(os.path.dirname(pgserver.__file__), "pginstall"), os.path.join("pgserver", "pginstall")))
datas += collect_data_files("tzdata")
for package in ("rapidocr_onnxruntime", "onnxruntime", "langfuse"):
    package_datas, package_binaries, package_hidden = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden
for package in ("fastapi", "starlette", "pydantic", "uvicorn", "langchain", "langchain-core", "langchain-openai",
                "langgraph", "langfuse", "openai", "psycopg", "pgserver", "email-validator"):
    datas += copy_metadata(package)

icon = os.path.join(SPECPATH, "assets", "icon.ico" if sys.platform == "win32" else "icon.png")

a = Analysis(
    [os.path.join(SPECPATH, "run_losshunter.py")],
    pathex=[os.path.join(ROOT, "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "locust", "tkinter", "matplotlib", "IPython", "notebook"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LossHunterAI",
    console=True,
    icon=icon,
)
coll = COLLECT(exe, a.binaries, a.datas, name="LossHunterAI")
