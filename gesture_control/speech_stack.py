"""Show the hearing pipeline. Mac and Windows use the same one."""

from gesture_control.pipelines import current, describe


def main(argv=None):
    del argv
    pipeline = current()
    print(describe())
    print(f"\nPlugged in: {pipeline.name} ({', '.join(pipeline.engines)}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
