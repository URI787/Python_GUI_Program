"""CMD에서 호출하는 실행 도우미. 서버와 클라이언트를 각각 실행합니다."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    folder = Path(__file__).resolve().parent
    for name in ("server.py", "client.py", "chat_app.py", "chat_network.py"):
        if not (folder / name).is_file():
            print(f"필요한 파일이 없습니다: {name}")
            print("CMD 파일을 프로그램 폴더 안에서 실행하세요.")
            return 1

    # Codex에 포함된 Python은 Tcl 경로 문제 때문에 스크립트의 로컬 복사본이
    # 필요합니다. 일반적으로 설치한 Python에는 이 처리를 적용하지 않습니다.
    python_folder = Path(sys.executable).resolve().parent
    if "windowsapps" in str(python_folder).lower():
        source = python_folder / "tcl"
        target = folder / "_runtime" / "tcl"
        if (source / "tcl8.6" / "init.tcl").is_file():
            if not (target / "tcl8.6" / "init.tcl").is_file() or not (
                target / "tk8.6" / "tk.tcl"
            ).is_file():
                print("첫 실행을 준비하고 있습니다...")
                shutil.copytree(source, target, dirs_exist_ok=True)
            os.environ["TCL_LIBRARY"] = str(target / "tcl8.6")
            os.environ["TK_LIBRARY"] = str(target / "tk8.6")

    # 실행 전 Tkinter를 확인하여 창이 뜨지 않는 오류를 CMD에 표시합니다.
    import tkinter as tk

    root = tk.Tk()
    root.withdraw()
    root.destroy()

    pythonw = python_folder / "pythonw.exe"
    executable = str(pythonw if pythonw.is_file() else sys.executable)
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    for name in ("server.py", "client.py"):
        subprocess.Popen(
            [executable, str(folder / name)],
            cwd=str(folder),
            env=os.environ.copy(),
            creationflags=flags,
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"실행 오류: {error}")
        print("Tkinter가 포함된 Python 3 설치와 프로그램 폴더의 쓰기 권한을 확인하세요.")
        sys.exit(1)
