import runpy

from app.core.config import settings


def main() -> None:
    if settings.seed_demo_data:
        print("[BOOTSTRAP] SEED_DEMO_DATA=true — running app.seed...")
        runpy.run_module("app.seed", run_name="__main__")
    else:
        print("[BOOTSTRAP] SEED_DEMO_DATA=false — skipping demo seed.")


if __name__ == "__main__":
    main()