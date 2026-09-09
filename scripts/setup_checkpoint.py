from app.config import Settings
from app.multi_agent.checkpoint import postgres_checkpointer


def main() -> None:
    settings = Settings.from_env()
    with postgres_checkpointer(settings, setup=True):
        pass


if __name__ == "__main__":
    main()
