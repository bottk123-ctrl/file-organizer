import os


def expand_path(path):
    """Развернуть ~ и переменные окружения в пути, введённом руками."""
    return os.path.expandvars(os.path.expanduser(path))
