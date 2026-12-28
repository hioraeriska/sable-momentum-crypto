"""Sandbox entrypoint: copy PREDICTED.json to /output/PREDICTED.json."""
import os
import shutil


def main() -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [os.path.join(here, "PREDICTED.json"), "/bot/PREDICTED.json",
                  os.path.join(os.getcwd(), "PREDICTED.json")]
    src = next(p for p in candidates if os.path.exists(p))
    os.makedirs("/output", exist_ok=True)
    shutil.copyfile(src, "/output/PREDICTED.json")


if __name__ == "__main__":
    main()
